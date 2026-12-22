# Runs the experiment batch unattended: each strategy in turn, several rounds, then builds the report.
# From loadgen/:
#   powershell -ExecutionPolicy Bypass -File .\run_batch.ps1
#   powershell -ExecutionPolicy Bypass -File .\run_batch.ps1 -Rounds 3 -Strategies ml,hpa
#   powershell -ExecutionPolicy Bypass -File .\run_batch.ps1 -FirstRound 6     # rounds r6-r10, next to earlier r1-r5
#   powershell -ExecutionPolicy Bypass -File .\run_batch.ps1 -TraceDay 2026-11-28 -Strategies ml,yesterday,current,hpa
# Runs whose CSV already exists are skipped, so you can stop it (Ctrl+C) and start it again the same day.
# Results go to ..\data\batch-<date>\: <strategy>-r<round>.csv, logs, batch-results.txt; report: ..\results\report.html

param(
    [int]$Rounds = 5,
    [int]$FirstRound = 1,                                       # e.g. 6 to add rounds r6-r10 to earlier ones
    [string[]]$Strategies = @("ml", "yesterday", "current"),   # any of: ml, yesterday, current, hpa
    [string]$TraceDay = "2026-11-23"                            # the Wikipedia day to replay
)

$server       = "192.168.2.251"                                  # change here for another server
$url          = "http://${server}:8080/work?iterations=100000"
$loadgenPy    = ".\.venv\Scripts\python.exe"
$scalerPy     = "..\scaler\.venv\Scripts\python.exe"
$forecastPy   = "..\forecasting\.venv\Scripts\python.exe"
$data         = "..\data"

# "-Strategies ml,hpa" arrives as one string when run with -File: split it
$Strategies = @($Strategies -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })

# ---- Pre-flight: stop now with a clear message, not 20 minutes into a run ----
function Fail($message) { Write-Host "PRE-FLIGHT FAILED: $message" -ForegroundColor Red; exit 1 }

$bad = $Strategies | Where-Object { $_ -notin @("ml", "yesterday", "current", "hpa") }
if ($bad) { Fail "unknown strategy '$($bad -join ', ')'; use ml, yesterday, current, hpa" }
if ((kubectl config current-context 2>$null) -ne "homelab") {
    Fail "kubectl is not on the homelab context: run  kubectl config use-context homelab" }
kubectl get nodes 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "cluster unreachable: is the server on (and Tailscale on, if remote)?" }
try { Invoke-WebRequest "http://${server}:8080/health" -TimeoutSec 5 -UseBasicParsing | Out-Null }
catch { Fail "the API doesn't answer at ${server}:8080 (kubectl get pods)" }
if (-not (Test-Path $loadgenPy)) { Fail "missing loadgen venv (README section 5)" }
if (($Strategies | Where-Object { $_ -ne "hpa" }) -and -not (Test-Path $scalerPy)) {
    Fail "missing scaler venv (README section 5)" }
if (-not (Test-Path "$data\wikipedia_hourly.csv")) { Fail "traffic data missing: $data\wikipedia_hourly.csv" }
$model = "..\forecasting\model-$TraceDay.joblib"
if (($Strategies -contains "ml") -and -not (Test-Path $model)) {
    Fail "model missing for $TraceDay : in forecasting\ run  python train_model.py --day $TraceDay" }

# The day's ruler (from its previous week) and warm-up rate
$settings = & $loadgenPy day_settings.py --day $TraceDay
if ($LASTEXITCODE -ne 0) { Fail "no usable data for $TraceDay ($settings)" }
$viewLow, $viewHigh, $warmup = $settings -split " "
Write-Host "Day $TraceDay : ruler $viewLow -> 1 req/s, $viewHigh -> 8 req/s, warm-up $warmup req/s"
if (-not (Test-Path $forecastPy)) { Write-Host "Note: no forecasting venv, so no report at the end" -ForegroundColor Yellow }
Write-Host "Pre-flight OK: day $TraceDay, rounds r$FirstRound-r$($FirstRound + $Rounds - 1) of $($Strategies -join ', ')" -ForegroundColor Green

# This batch's own folder; days other than 23 Nov get the day in the name, so results never mix
$out = "$data\batch-$(Get-Date -Format yyyy-MM-dd)"
if ($TraceDay -ne "2026-11-23") { $out += "-day$TraceDay" }
New-Item -ItemType Directory -Force $out | Out-Null
$batchLog   = "$out\batch.log"

function Note($text) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text"
    Write-Host $line
    Add-Content $batchLog $line
}

$scaler = $null; $pf = $null
try {
    for ($round = $FirstRound; $round -lt $FirstRound + $Rounds; $round++) {
        foreach ($s in $Strategies) {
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
                    -ArgumentList ("-u -X utf8 scaler.py --strategy $s --start-at $startText --trace-day $TraceDay " +
                                  "--view-low $viewLow --view-high $viewHigh --model $model") `
                    -RedirectStandardOutput "$out\$name-scaler.log" -RedirectStandardError "$out\$name-scaler.err"
            }

            Note "START $name (start-at $startText)"
            & $loadgenPy loadgen.py --url $url --base $warmup --warmup 180 `
                --trace ..\data\wikipedia_hourly.csv --trace-day $TraceDay `
                --min-rps 1 --max-rps 8 --view-low $viewLow --view-high $viewHigh `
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

# Build the report from all runs so far
if (Test-Path $forecastPy) {
    & $forecastPy ..\analysis\compare_runs.py --day $TraceDay
    Note "Report: results\report.html"
}