# Builds heyjet.exe and zips it for a GitHub release:  powershell -File packaging\build_exe.ps1
# Output: dist\heyjet-windows-x64.zip (unzip anywhere, run heyjet.exe)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$work = Join-Path $repo 'build'
$venv = Join-Path $work 'venv'
if (-not (Test-Path "$venv\Scripts\python.exe")) { python -m venv $venv }
& "$venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$repo\requirements.txt" pyinstaller
Push-Location $PSScriptRoot
try {
    & "$venv\Scripts\pyinstaller.exe" --noconfirm --log-level ERROR --distpath "$repo\dist" --workpath "$work\pyinstaller" heyjet.spec
} finally { Pop-Location }
& "$repo\dist\heyjet\heyjet.exe" --selftest
if ($LASTEXITCODE -ne 0) { throw "The built heyjet.exe failed its self-test (see above)." }
$zip = Join-Path $repo 'dist\heyjet-windows-x64.zip'
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "$repo\dist\heyjet" -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Built $zip ($([math]::Round((Get-Item $zip).Length / 1MB)) MB)"
