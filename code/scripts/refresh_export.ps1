$ErrorActionPreference = "Stop"

$pythonExe = "C:\Users\shoer\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\python.exe"
$runDir = "code/runs/creative-20261213T110201Z"
$stagedPath = Join-Path $runDir "verdicts.json"
$approvedPath = "code/evaluation/approved_changes_20261213.txt"
$sampleRunId = "refresh-export-samples"

$staged = Get-Content -LiteralPath $stagedPath -Raw | ConvertFrom-Json
$entries = @(
    foreach ($caseProperty in $staged.verdicts.PSObject.Properties) {
        foreach ($entryProperty in $caseProperty.Value.PSObject.Properties) {
            [PSCustomObject]@{
                Method = $entryProperty.Value.method
                PromptVersion = $entryProperty.Value.prompt_version
            }
        }
    }
)
if ($entries.Count -ne 128) {
    throw "Expected 128 staged creative verdicts; found $($entries.Count)."
}
$invalidVersions = @(
    $entries | Where-Object {
        $_.Method -notlike "code:*" -and $_.PromptVersion -notin @("judge-v5", "label-v3")
    }
)
if ($invalidVersions.Count -gt 0) {
    throw "Found $($invalidVersions.Count) model verdicts without judge-v5/label-v3."
}

& $pythonExe code/main.py export-creatives --run-dir $runDir --expected-entries 128 --approved-changes $approvedPath
if ($LASTEXITCODE -ne 0) {
    throw "Creative verdict export failed with exit code $LASTEXITCODE."
}

& $pythonExe -m pytest code/tests -q
if ($LASTEXITCODE -ne 0) {
    throw "Pytest failed with exit code $LASTEXITCODE."
}

& $pythonExe code/main.py run --split sample --run-id $sampleRunId
if ($LASTEXITCODE -ne 0) {
    throw "The 37-sample run failed with exit code $LASTEXITCODE."
}

$sampleOutput = "code/runs/$sampleRunId/output.csv"
$wantedCases = @("case_192", "case_246", "case_86")
$selectedRows = @(Import-Csv -LiteralPath $sampleOutput | Where-Object { $_.case_id -in $wantedCases })
if ($selectedRows.Count -ne $wantedCases.Count) {
    throw "Expected three requested sample rows; found $($selectedRows.Count)."
}
$selectedRows | Sort-Object { [array]::IndexOf($wantedCases, $_.case_id) } | Format-List *
