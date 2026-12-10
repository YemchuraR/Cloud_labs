$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path $root "..\build\processor"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Path $out | Out-Null
python -m pip install -r (Join-Path $root "requirements.txt") -t $out --upgrade --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
Copy-Item (Join-Path $root "handler.py") $out
Write-Host "Збірку завершено: $((Resolve-Path $out).Path)"