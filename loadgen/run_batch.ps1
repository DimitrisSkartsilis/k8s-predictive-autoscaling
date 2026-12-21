# Runs the experiment batch unattended: each strategy in turn, several rounds.
# From loadgen/:   powershell -ExecutionPolicy Bypass -File .\run_batch.ps1
# Runs whose CSV already exists are skipped, so you can stop it (Ctrl+C) and start it again later.
# Results go to ..\data\batch-<date>\: <strategy>-r<round>.csv, logs, and batch-results.txt (one summary per run)

$rounds     = 5
$strategies = @("ml", "yesterday", "current")   # interleaved; add "hpa" to include HPA runs
$url        = "http://192.168.2.251:8080/work?iterations=100000"
$loadgenPy  = ".\.venv\Scripts\python.exe"
$scalerPy   = "..\scaler\.venv\Scripts\python.exe"
$data       = "..\data"
$out        = "$data\batch-$(Get-Date -Format yyyy-MM-dd)"          # this batch's own folder
New-Item -ItemType Directory -Force $out | Out-Null
$batchLog   = "$out\batch.log"

function Note($text) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text"
    Write-Host $line
    Add-Content $batchLog $line
}

$scaler = $null; $pf = $null
try {
    for ($round = 1; $round -le $rounds; $round++) {
        foreach ($s in $strategies) {
            $name = "$s-r$round"
            $csv  = "$out\$name.csv"
            if (Test-Path $csv) { Note "skip $name (already done)"; continue }

            # A fresh Prometheus port-forward for every run (the scaler and the export need it)
            $pf = Start-Process kubectl -PassThru -WindowStyle Hidden -ArgumentList `
                "port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090"
            Start-Sleep 5

            # Who scales: the HPA, or our scaler (never both). Every run starts from 3 ready pods.
            if ($s -eq "hpa") { kubectl apply -f ..\k8s\hpa.yaml }
            else { kubectl delete hpa flagship-api --ignore-not-found }
            kubectl scale deployment flagship-api --replicas=3
            kubectl rollout status deployment/flagship-api

            # Shared start time, 40 s from now, whole seconds
            $startAt = (Get-Date).AddSeconds(40)
            $startAt = $startAt.AddMilliseconds(-$startAt.Millisecond)
            $startText = $startAt.ToString("HH:mm:ss")

            $scaler = $null
            if ($s -ne "hpa") {
                $scaler = Start-Process $scalerPy -PassThru -WindowStyle Hidden -WorkingDirectory ..\scaler `
                    -ArgumentList "-u -X utf8 scaler.py --strategy $s --start-at $startText" `
                    -RedirectStandardOutput "$out\$name-scaler.log" -RedirectStandardError "$out\$name-scaler.err"
            }

            Note "START $name (start-at $startText)"
            & $loadgenPy loadgen.py --url $url --base 4.95 --warmup 180 `
                --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23 `
                --min-rps 1 --max-rps 8 --view-low 5230927 --view-high 10243932 `
                --start-at $startText *>&1 | Tee-Object "$out\$name-loadgen.log"

            # Export window: replay start rounded up to the minute, +14 min (same rule as by hand)
            $replay = $startAt.AddSeconds(180)
            $from = Get-Date $replay -Second 0 -Millisecond 0
            if ($replay -gt $from) { $from = $from.AddMinutes(1) }
            $to = $from.AddMinutes(14)
            $wait = ($to - (Get-Date)).TotalSeconds + 20                 # let the window fully pass
            if ($wait -gt 0) { Start-Sleep -Seconds $wait }

            if ($scaler) { Stop-Process -Id $scaler.Id -ErrorAction SilentlyContinue }

            & $loadgenPy export_run.py --start $from.ToString("yyyy-MM-dd HH:mm") `
                --end $to.ToString("yyyy-MM-dd HH:mm") --out $csv
            if (Test-Path $csv) {
                Add-Content -Encoding utf8 "$out\batch-results.txt" "$name  ($($from.ToString('yyyy-MM-dd HH:mm'))-$($to.ToString('HH:mm')))"
                & $loadgenPy summarize_runs.py $csv --threshold 0.5 | Tee-Object -Variable summary
                $summary | Out-File -Append -Encoding utf8 "$out\batch-results.txt"
                Note "END $name"
            } else {
                Note "EXPORT FAILED $name (will be retried next time)"
            }

            Stop-Process -Id $pf.Id -ErrorAction SilentlyContinue
        }
    }
}
finally {
    # Also runs on Ctrl+C: never leave a hidden scaler or port-forward behind
    if ($scaler) { Stop-Process -Id $scaler.Id -ErrorAction SilentlyContinue }
    if ($pf)     { Stop-Process -Id $pf.Id -ErrorAction SilentlyContinue }
}

kubectl apply -f ..\k8s\hpa.yaml      # leave the cluster with the HPA on
Note "BATCH DONE"