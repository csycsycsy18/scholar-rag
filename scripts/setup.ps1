param([switch]$Install, [switch]$Full)
$ErrorActionPreference='Stop'
if(!$Install) {Write-Output 'Use -Install to create or sync the repository .venv from uv.lock. Add -Full for optional model, PDF and database libraries.'; exit 0}
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $extra=if($Full){@('--all-extras')}else{@()}
    uv sync --locked --python 3.12 --no-python-downloads @extra
    if($LASTEXITCODE -ne 0){throw "uv sync failed. Provide Python 3.12 and uv."}
    & .\.venv\Scripts\python.exe -B scripts/verify_installation.py
    if($LASTEXITCODE -ne 0){throw "Smoke test failed"}
}finally{Pop-Location}
