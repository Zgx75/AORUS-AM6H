param([string]$Question = "BYH 的顯示記憶體有多大？")
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
if (-not (Test-Path ".venv/Scripts/python.exe")) { throw "Run setup.ps1 first" }
.venv\Scripts\python.exe demo.py $Question
exit $LASTEXITCODE
