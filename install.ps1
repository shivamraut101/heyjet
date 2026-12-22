# heyjet installer. Run in PowerShell:
#   irm https://raw.githubusercontent.com/shivamraut101/heyjet/main/install.ps1 | iex
# Running it again updates heyjet. Nothing needs admin rights; everything goes to %LOCALAPPDATA%\heyjet.
# Test overrides: HEYJET_INSTALL_DIR, HEYJET_SOURCE (a local folder instead of GitHub),
# HEYJET_NO_SHORTCUTS, HEYJET_NO_LAUNCH.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # Invoke-WebRequest is 10x slower with the progress bar

$Repo = 'shivamraut101/heyjet'
$Root = if ($env:HEYJET_INSTALL_DIR) { $env:HEYJET_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA 'heyjet' }
$App = Join-Path $Root 'app'
$Venv = Join-Path $Root 'venv'

function Say($text) { Write-Host "  $text" }
function Step($text) { Write-Host ""; Write-Host "> $text" -ForegroundColor Cyan }

function Find-Python {
    # a real Python 3.11-3.13 (not the Microsoft Store placeholder)
    foreach ($v in '3.13', '3.12', '3.11') {
        try { $exe = & py "-$v" -c 'import sys; print(sys.executable)' 2>$null; if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() } } catch {}
    }
    foreach ($name in 'python', 'python3') {
        try {
            $out = & $name -c 'import sys; print(sys.version_info[:2] >= (3, 11) and sys.version_info[:2] <= (3, 13), sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match '^True (.+)$') { return $Matches[1].Trim() }
        } catch {}
    }
    return $null
}

Write-Host ""
Write-Host "heyjet installer" -ForegroundColor White
Say "Installing to $Root"

# 1. Python ------------------------------------------------------------------------------
Step "Looking for Python 3.11 to 3.13"
$Python = Find-Python
if (-not $Python) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "Python 3.12 is needed. Install it from https://www.python.org/downloads/ and run this again."
    }
    Say "Not found. Installing Python 3.12 for your user account with winget..."
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $Python = Find-Python
    if (-not $Python) { throw "Python was installed but can't be found yet. Open a new PowerShell window and run this again." }
}
Say "Using $Python"

# 2. Stop a running heyjet so its files can be replaced --------------------------------
$running = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" |
    Where-Object { $_.CommandLine -match '-m heyjet' -and $_.CommandLine -match [regex]::Escape($Venv) }
if ($running) {
    Step "Closing the running heyjet"
    $running | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Start-Sleep -Seconds 1
}

# 3. Code -------------------------------------------------------------------------------
Step "Getting heyjet"
New-Item -ItemType Directory -Force $Root | Out-Null
$staging = Join-Path $Root 'app.new'
if (Test-Path $staging) { Remove-Item -Recurse -Force $staging }
if ($env:HEYJET_SOURCE) {
    Say "From $env:HEYJET_SOURCE"
    New-Item -ItemType Directory -Force $staging | Out-Null
    foreach ($item in 'heyjet', 'requirements.txt', 'LICENSE', 'README.md') {
        Copy-Item -Recurse (Join-Path $env:HEYJET_SOURCE $item) $staging
    }
} else {
    $zip = Join-Path $env:TEMP 'heyjet-main.zip'
    Invoke-WebRequest "https://github.com/$Repo/archive/refs/heads/main.zip" -OutFile $zip -UseBasicParsing
    $unzip = Join-Path $env:TEMP 'heyjet-unzip'
    if (Test-Path $unzip) { Remove-Item -Recurse -Force $unzip }
    Expand-Archive $zip $unzip
    Move-Item (Get-ChildItem $unzip | Select-Object -First 1).FullName $staging
    Remove-Item -Recurse -Force $unzip, $zip
}
if (Test-Path $App) { Remove-Item -Recurse -Force $App }
Move-Item $staging $App
Say "Done"

# 4. Python packages --------------------------------------------------------------------
Step "Installing Python packages (first time: a few minutes)"
if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) { & $Python -m venv $Venv }
$VPy = Join-Path $Venv 'Scripts\python.exe'
$VPyw = Join-Path $Venv 'Scripts\pythonw.exe'
& $VPy -m pip install --quiet --disable-pip-version-check --upgrade pip
& $VPy -m pip install --quiet --disable-pip-version-check -r (Join-Path $App 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw "Installing packages failed (see above)." }
& $VPy -c "import heyjet, faster_whisper, kokoro_onnx, webview, soundcard" 2>$null
if ($LASTEXITCODE -ne 0) { throw "heyjet's packages didn't install correctly (see above)." }
Say "Done"

# 5. Start menu shortcut ----------------------------------------------------------------
if (-not $env:HEYJET_NO_SHORTCUTS) {
    Step "Adding heyjet to the Start menu"
    $lnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'heyjet.lnk'
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk)
    $s.TargetPath = $VPyw
    $s.Arguments = '-m heyjet --open'
    $s.WorkingDirectory = $App
    $s.IconLocation = (Join-Path $App 'heyjet\ui\heyjet.ico')
    $s.Description = 'Hold a key and talk'
    $s.Save()
    Say "Search for heyjet in Start. To start it with Windows, turn that on in heyjet's Settings."
}

# 6. Claude Code ------------------------------------------------------------------------
Step "Checking for Claude Code"
if (Get-Command claude -ErrorAction SilentlyContinue) {
    Say "Found claude. heyjet uses it as you, with your Claude plan."
} else {
    Write-Host "  heyjet needs Claude Code (the 'claude' command) to clean up text and answer questions." -ForegroundColor Yellow
    Write-Host "  Install it with:  irm https://claude.ai/install.ps1 | iex" -ForegroundColor Yellow
    Write-Host "  then run 'claude' once to sign in. Dictation works without it, as raw text." -ForegroundColor Yellow
}

# 7. Go -----------------------------------------------------------------------------------
Write-Host ""
Write-Host "heyjet is installed." -ForegroundColor Green
if (-not $env:HEYJET_NO_LAUNCH) {
    Start-Process -FilePath $VPyw -ArgumentList '-m', 'heyjet', '--open' -WorkingDirectory $App
    Say "It's starting now. First start downloads the speech models (about 450 MB)."
}
Say "Hold F9 anywhere and talk."
Write-Host ""
