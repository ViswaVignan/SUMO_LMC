$ErrorActionPreference = "Continue"
$repo = "C:\Users\Viswa Vignan\Documents\RideSharing"
$masterLog = Join-Path $repo "paper\experiments\logs\phase1f_validation_master.log"
Set-Location $repo
$env:PYTHONUNBUFFERED = "1"

function Run-Step([string]$label, [string[]]$pyArgs) {
    $ts = Get-Date -Format "yyyy-MM-ddTHH:mm:ssK"
    "[$ts] === START $label ===" | Out-File -FilePath $masterLog -Append -Encoding utf8
    python @pyArgs *>> $masterLog
    $rc = $LASTEXITCODE
    $ts2 = Get-Date -Format "yyyy-MM-ddTHH:mm:ssK"
    "[$ts2] === END $label (rc=$rc) ===" | Out-File -FilePath $masterLog -Append -Encoding utf8
    if ($rc -ne 0) {
        "[$ts2] ABORTING PIPELINE DUE TO NON-ZERO EXIT ($rc) AT $label" | Out-File -FilePath $masterLog -Append -Encoding utf8
        exit $rc
    }
}

"=== PHASE 1F VALIDATION PIPELINE STARTED $(Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK') ===" | Out-File -FilePath $masterLog -Encoding utf8
Run-Step "STAGE1" @("paper/lab_runner/stage1_train_and_ablations.py", "--force", "--ram-ceiling-gb", "9.0")
Run-Step "STAGE2" @("paper/lab_runner/stage2_offline_baselines.py", "--force", "--ram-ceiling-gb", "9.0")
Run-Step "STAGE3_VALIDATION" @("paper/lab_runner/stage3_sumo_benchmarks.py", "--dates", "tuesday:2016-02-09", "--seeds", "42", "--methods", "no_corridor,gct_lm_1hop,gct_lm_transfer", "--max-workers", "3", "--ram-ceiling-gb", "9.0", "--force")
Run-Step "STAGE4_DWELL" @("paper/lab_runner/stage4_sensitivity_and_scale.py", "--suite", "dwell_time", "--day", "tuesday:2016-02-09", "--seeds", "42", "--max-workers", "4", "--ram-ceiling-gb", "9.0", "--force")
"=== PHASE 1F VALIDATION PIPELINE COMPLETED SUCCESSFULLY $(Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK') ===" | Out-File -FilePath $masterLog -Append -Encoding utf8