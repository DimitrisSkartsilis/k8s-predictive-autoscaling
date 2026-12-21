# Re-check the limits: one pod alone, then the whole machine (3 pods).
# Run from loadgen/ with the venv active:  .\calibrate.ps1
# Times are written to ..\data\calibrate-<date>.log for the exports.

$url = "http://192.168.2.251:8080/work?iterations=100000"
$log = "..\data\calibrate-$(Get-Date -Format yyyy-MM-dd).log"

function Note($text) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text"
    Write-Host $line
    Add-Content $log $line
}

function Test-Pods($pods, $rates) {
    kubectl scale deployment flagship-api --replicas=$pods
    kubectl rollout status deployment/flagship-api
    python loadgen.py --url $url --base 2 --duration 60          # warm the pods up (not measured)
    Note "START $pods pod(s), rates $($rates -join ', ')"
    foreach ($rate in $rates) {
        Note "  rate $rate"
        python loadgen.py --url $url --base $rate --duration 120
    }
    Note "END $pods pod(s)"
    Start-Sleep 60                                               # let the next test start clean
}

kubectl delete hpa flagship-api --ignore-not-found               # fixed pod counts, no autoscaler

Test-Pods 1 @(2, 3, 4, 5, 6)      # one pod alone
Test-Pods 3 @(4, 5, 6, 7, 8)      # whole machine, at the pod count the peak uses

kubectl apply -f ..\k8s\hpa.yaml                                  # put the HPA back
Note "DONE, HPA restored"
