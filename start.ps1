#Requires -Version 5.1
<#
.SYNOPSIS
    Campus Service Hub — one-command setup and launch (PowerShell)

.DESCRIPTION
    Installs Python 3.11 and Node.js 20+ if missing, checks that MySQL is
    available,
    creates the virtual environment, installs packages, writes .env,
    creates and migrates the MySQL database, seeds demo data, then
    starts both the API server and the web frontend.

.PARAMETER Reset
    Wipe and reload the demo data before starting.

.PARAMETER Fresh
    Drop the database entirely and rebuild it from scratch.

.PARAMETER SetupOnly
    Prepare everything but do not start the servers.

.PARAMETER Test
    Run the test suite and exit.

.PARAMETER ExistingDatabase
    Use the database configured in backend\.env. Skip database creation,
    destructive reset, migrations, and demo seeding.

.EXAMPLE
    .\start.ps1
    .\start.ps1 -Reset
    .\start.ps1 -Fresh
    .\start.ps1 -SetupOnly
    .\start.ps1 -Test
#>

[CmdletBinding()]
param(
    [switch]$Reset,
    [switch]$Fresh,
    [switch]$SetupOnly,
    [switch]$Test,
    [switch]$ExistingDatabase
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# ── Paths ─────────────────────────────────────────────────────────────────────
$ROOT     = $PSScriptRoot
$BACKEND  = Join-Path $ROOT  'backend'
$FRONTEND = Join-Path $ROOT  'frontend'
$VENV     = Join-Path $BACKEND 'myvenv'
$VPY      = Join-Path $VENV  'Scripts\python.exe'
$VBIN     = Join-Path $VENV  'Scripts'
$SCRIPTS  = Join-Path $ROOT  'scripts'
$ENV_FILE = Join-Path $BACKEND '.env'
$ENV_EX   = Join-Path $BACKEND '.env.example'

if (-not (Test-Path (Join-Path $BACKEND 'requirements.txt')) -or
    -not (Test-Path (Join-Path $BACKEND 'requirements-dev.txt')) -or
    -not (Test-Path (Join-Path $FRONTEND 'package.json'))) {
    throw "This folder is not a complete Campus Service Hub checkout. Run start.ps1 from the repository root."
}

# ── Helpers ───────────────────────────────────────────────────────────────────
function Write-Step  { param($msg) Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok    { param($msg) Write-Host "    + $msg" -ForegroundColor Green }
function Write-Warn  { param($msg) Write-Host "    ! $msg" -ForegroundColor Yellow }
function Write-Fail  { param($msg) Write-Host "`nERROR: $msg" -ForegroundColor Red }

function Exit-Fail {
    param($msg)
    Write-Fail $msg
    Write-Host "`nSetup did not complete. See the message above." -ForegroundColor Red
    if ($env:TERM_PROGRAM -ne 'vscode') { Read-Host "`nPress Enter to exit" }
    exit 1
}

function Refresh-Path {
    # Re-read PATH from registry so newly installed tools are visible immediately
    $machine = [System.Environment]::GetEnvironmentVariable('PATH','Machine')
    $user    = [System.Environment]::GetEnvironmentVariable('PATH','User')
    $env:PATH = "$machine;$user"
}

function Test-Command { param($name) return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

function Install-WithWinget {
    param($id, $label)
    Write-Host "    Downloading and installing $label via winget ..." -ForegroundColor Yellow
    Write-Host "    (This may take a few minutes — please wait)" -ForegroundColor DarkGray
    winget install --id $id --silent --accept-package-agreements --accept-source-agreements --scope machine 2>&1 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    if ($LASTEXITCODE -notin @(0,3010)) {   # 3010 = reboot suggested but not required
        return $false
    }
    return $true
}

# ── Banner ────────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "===============================================" -ForegroundColor Magenta
Write-Host "   Campus Service Hub" -ForegroundColor Magenta
Write-Host "===============================================" -ForegroundColor Magenta


# ════════════════════════════════════════════════════════════════════════════════
#  1. PREREQUISITES — install Python 3.11 and Node.js 20+ if missing
# ════════════════════════════════════════════════════════════════════════════════
Write-Step "Checking prerequisites"

# ── winget availability ───────────────────────────────────────────────────────
$hasWinget = Test-Command 'winget'
if (-not $hasWinget) {
    Write-Warn "winget not found. Auto-install of Python/Node.js requires winget."
    Write-Warn "Install the 'App Installer' from the Microsoft Store, then re-run."
}

# ── Python 3.11 ───────────────────────────────────────────────────────────────
$pythonOk = $false
$pythonExe = $null

# Look for any python that is 3.11+
foreach ($candidate in @('python', 'python3', 'py')) {
    if (Test-Command $candidate) {
        $ver = & $candidate --version 2>&1
        if ($ver -match '(\d+)\.(\d+)') {
            $maj = [int]$Matches[1]; $min = [int]$Matches[2]
            if ($maj -ge 3 -and $min -ge 11) {
                $pythonExe = $candidate
                $pythonOk  = $true
                Write-Ok "Found $ver"
                break
            }
        }
    }
}

# Also check Python Launcher py -3.11
if (-not $pythonOk -and (Test-Command 'py')) {
    try {
        $ver = & py -3.11 --version 2>&1
        if ($ver -match '3\.1[1-9]') {
            $pythonExe = 'py -3.11'
            $pythonOk  = $true
            Write-Ok "Found $ver (via Python Launcher)"
        }
    } catch {}
}

if (-not $pythonOk) {
    Write-Warn "Python 3.11+ not found."
    if ($hasWinget) {
        $ok = Install-WithWinget 'Python.Python.3.11' 'Python 3.11'
        Refresh-Path
        # Re-check after install
        foreach ($candidate in @('python', 'python3')) {
            if (Test-Command $candidate) {
                $ver = & $candidate --version 2>&1
                if ($ver -match '3\.1[1-9]') {
                    $pythonExe = $candidate
                    $pythonOk  = $true
                    Write-Ok "Python installed: $ver"
                    break
                }
            }
        }
        if (-not $pythonOk -and (Test-Command 'py')) {
            try {
                $ver = & py -3.11 --version 2>&1
                if ($ver -match '3\.1[1-9]') {
                    $pythonExe = 'py -3.11'
                    $pythonOk  = $true
                    Write-Ok "Python installed: $ver (via py launcher)"
                }
            } catch {}
        }
    }
    if (-not $pythonOk) {
        Exit-Fail ("Python 3.11+ could not be installed automatically.`n" +
                   "   Install it from https://www.python.org/downloads/`n" +
                   "   IMPORTANT: tick 'Add Python to PATH' during setup, then re-run.")
    }
}

# Resolve py -3.11 into a full path for use as a command
if ($pythonExe -eq 'py -3.11') {
    $pythonExe = (& py -3.11 -c "import sys; print(sys.executable)" 2>&1).Trim()
}
$PYTHON_CMD = $pythonExe   # save for creating venv

# ── Node.js 20+ ───────────────────────────────────────────────────────────────
$nodeOk = $false
if (Test-Command 'node') {
    $nodeVer = & node --version 2>&1     # e.g. v20.11.0
    if ($nodeVer -match 'v(\d+)') {
        $nodeMaj = [int]$Matches[1]
        if ($nodeMaj -ge 20) {
            $nodeOk = $true
            Write-Ok "Found Node.js $nodeVer"
        } else {
            Write-Warn "Node.js $nodeVer is too old (need v20+)."
        }
    }
}

if (-not $nodeOk) {
    if ($hasWinget) {
        $ok = Install-WithWinget 'OpenJS.NodeJS.LTS' 'Node.js LTS (v20+)'
        Refresh-Path
        if (Test-Command 'node') {
            $nodeVer = & node --version 2>&1
            Write-Ok "Node.js installed: $nodeVer"
            $nodeOk = $true
        }
    }
    if (-not $nodeOk) {
        Exit-Fail ("Node.js 20+ could not be installed automatically.`n" +
                   "   Install it from https://nodejs.org/ then re-run.")
    }
}

# ════════════════════════════════════════════════════════════════════════════════
#  2. PYTHON VIRTUAL ENVIRONMENT
# ════════════════════════════════════════════════════════════════════════════════
Write-Step "Preparing the Python environment"

if (-not (Test-Path (Join-Path $VENV 'Scripts\python.exe'))) {
    Write-Host "    Creating virtual environment ..."
    & $PYTHON_CMD -m venv $VENV
    if ($LASTEXITCODE -ne 0) { Exit-Fail "Could not create the virtual environment." }
    Write-Ok "Virtual environment created"
} else {
    Write-Ok "Virtual environment already exists"
}

# Requirements hash → stamp file avoids reinstalling on every run
$REQHASH = 'unknown'
try {
    $REQHASH = (& $VPY (Join-Path $SCRIPTS 'db_setup.py') --requirements-hash 2>$null).Trim()
} catch {}

$STAMP = Join-Path $VENV ".requirements-$REQHASH"
if (-not (Test-Path $STAMP)) {
    Write-Host "    Installing Python packages (takes a minute the first time) ..."
    & $VPY -m pip install --quiet --upgrade pip
    & $VPY -m pip install --quiet -r (Join-Path $BACKEND 'requirements-dev.txt')
    if ($LASTEXITCODE -ne 0) { Exit-Fail "Package installation failed. Scroll up for the reason." }
    Get-Item (Join-Path $VENV '.requirements-*') -ErrorAction SilentlyContinue | Remove-Item -Force
    New-Item $STAMP -ItemType File -Force | Out-Null
    Write-Ok "Packages installed"
} else {
    Write-Ok "Packages already up to date"
}

# ════════════════════════════════════════════════════════════════════════════════
#  3. CONFIGURATION — create backend/.env if missing
# ════════════════════════════════════════════════════════════════════════════════
if (-not $ExistingDatabase) {
Write-Step "Configuring the backend"

if (-not (Test-Path $ENV_FILE)) {
    Copy-Item $ENV_EX $ENV_FILE
    Write-Ok "Created backend\.env from .env.example"
} else {
    Write-Ok "backend\.env already exists"
}

# Generate a real SECRET_KEY (replaces CHANGE_ME placeholder)
& $VPY (Join-Path $SCRIPTS 'db_setup.py') --ensure-secret

# ── MySQL connection ──────────────────────────────────────────────────────────
Write-Host "    Checking the MySQL connection ..."
& $VPY (Join-Path $SCRIPTS 'db_setup.py') --check 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "    Cannot connect to MySQL with the current settings." -ForegroundColor Yellow
    Write-Host "    Common MySQL root passwords: 'root', '' (blank), or what you set during install." -ForegroundColor DarkGray
    Write-Host ""

    $attempts = 0
    $connected = $false
    while (-not $connected -and $attempts -lt 3) {
        $attempts++
        # Use [Console]::ReadLine() instead of Read-Host to avoid PowerShell
        # treating special characters (* $ ` etc.) in the password as operators.
        Write-Host "    Enter the MySQL root password (attempt $attempts/3): " -NoNewline -ForegroundColor White
        $plainPass = [Console]::ReadLine()
        # Pass the password as a single element array to prevent argument splitting
        $argList = @('--save-password', $plainPass)
        & $VPY (Join-Path $SCRIPTS 'db_setup.py') @argList
        if ($LASTEXITCODE -eq 0) {
            $connected = $true
        } else {
            Write-Host "    Could not connect. Try again." -ForegroundColor Yellow
        }
    }

    if (-not $connected) {
        Write-Host ""
        Exit-Fail ("Still cannot connect to MySQL after 3 attempts.`n`n" +
                   "   Check that:`n" +
                   "     1. MySQL is installed and running.`n" +
                   "        Press Win+R, type services.msc, find MySQL80, click Start.`n" +
                   "     2. The password you entered is correct.`n" +
                   "     3. This is MySQL — not SQL Server, they are different products.")
    }
}
Write-Ok "Connected to MySQL"

# ════════════════════════════════════════════════════════════════════════════════
#  4. DATABASE — create, migrate, seed
# ════════════════════════════════════════════════════════════════════════════════
Write-Step "Preparing the database"

if ($Fresh) {
    Write-Host "    Dropping the database and rebuilding from scratch ..."
    & $VPY (Join-Path $SCRIPTS 'db_setup.py') --drop
    $Reset = $true
}

& $VPY (Join-Path $SCRIPTS 'db_setup.py') --create
if ($LASTEXITCODE -ne 0) { Exit-Fail "Could not create the database." }

Write-Host "    Applying migrations ..."
Push-Location $BACKEND
try {
    $alembic = Join-Path $VBIN 'alembic.exe'
    if (Test-Path $alembic) {
        & $alembic upgrade head 2>&1 | Out-Null
    } else {
        & $VPY -m alembic upgrade head 2>&1 | Out-Null
    }
    if ($LASTEXITCODE -ne 0) {
        # Show output on failure
        & $VPY -m alembic upgrade head
        Pop-Location
        Exit-Fail "Migrations failed."
    }
} catch {
    Pop-Location
    Exit-Fail "Migrations failed: $_"
}
Pop-Location
Write-Ok "Schema up to date"

# ── Seed demo data ────────────────────────────────────────────────────────────
$needsSeed = $Reset

if (-not $needsSeed) {
    $userCount = '0'
    Push-Location $BACKEND
    try {
        $env:PYTHONPATH = '.'
        $userCount = (& $VPY (Join-Path $SCRIPTS 'db_setup.py') --user-count 2>$null).Trim()
    } catch {}
    Pop-Location
    if ([string]::IsNullOrEmpty($userCount) -or $userCount -eq '0') {
        $needsSeed = $true
    }
}

if ($needsSeed) {
    Write-Host "    Loading demo data ..."
    Push-Location $BACKEND
    $env:PYTHONPATH = '.'
    & $VPY scripts\seed_db.py --reset
    if ($LASTEXITCODE -ne 0) {
        Pop-Location
        Exit-Fail "Seeding failed."
    }
    Pop-Location
} else {
    Write-Ok "Demo data already present (use -Reset to reload)"
}
} else {
    Write-Step "Using the existing database"
    if (-not (Test-Path $ENV_FILE)) {
        Exit-Fail "backend\.env is required with -ExistingDatabase. Copy it from your deployment configuration."
    }
    Write-Ok "Skipping database creation, migrations, reset, and demo seed"
}

# ════════════════════════════════════════════════════════════════════════════════
#  5. FRONTEND — npm install
# ════════════════════════════════════════════════════════════════════════════════
Write-Step "Preparing the frontend"

if (-not (Test-Path (Join-Path $FRONTEND 'node_modules'))) {
    Write-Host "    Installing npm packages (takes a minute the first time) ..."
    Push-Location $FRONTEND
    npm install --no-audit --no-fund --loglevel=error
    if ($LASTEXITCODE -ne 0) {
        Pop-Location
        Exit-Fail "npm install failed."
    }
    Pop-Location
    Write-Ok "npm packages installed"
} else {
    Write-Ok "npm packages already installed"
}

# ════════════════════════════════════════════════════════════════════════════════
#  6. TESTS (optional)
# ════════════════════════════════════════════════════════════════════════════════
if ($Test) {
    Write-Step "Running the test suite"
    & $VPY -m pip install --quiet -r (Join-Path $BACKEND 'requirements-dev.txt')
    Push-Location $BACKEND
    $env:PYTHONPATH = '.'
    $pytest = Join-Path $VBIN 'pytest.exe'
    if (Test-Path $pytest) {
        & $pytest -v
    } else {
        & $VPY -m pytest -v
    }
    Pop-Location
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Push-Location $FRONTEND
    npm test
    $testExit = $LASTEXITCODE
    Pop-Location
    exit $testExit
}

# ════════════════════════════════════════════════════════════════════════════════
#  7. SETUP-ONLY
# ════════════════════════════════════════════════════════════════════════════════
if ($SetupOnly) {
    Write-Host ""
    Write-Ok "Setup complete. Run .\start.ps1 to launch."
    exit 0
}


# ════════════════════════════════════════════════════════════════════════════════
#  8. LAUNCH — both servers run inside this terminal (VS Code friendly)
# ════════════════════════════════════════════════════════════════════════════════
Write-Step "Starting servers"

# ── API server (background job) ───────────────────────────────────────────────
$apiJob = Start-Job -Name "CampusHub-API" -ScriptBlock {
    param($vpy, $backend)
    $env:PYTHONPATH = '.'
    Set-Location $backend
    & $vpy -m uvicorn app.main:app --reload --port 8000 2>&1
} -ArgumentList $VPY, $BACKEND

# ── Frontend (background job) ─────────────────────────────────────────────────
$webJob = Start-Job -Name "CampusHub-Web" -ScriptBlock {
    param($frontend)
    Set-Location $frontend
    npm run dev 2>&1
} -ArgumentList $FRONTEND

# Wait for the API readiness probe rather than guessing a fixed startup time.
# On a first run, migrations, MySQL and Vite can take longer than five seconds;
# opening the app before the API is ready makes pages such as Analytics look
# broken even though they will work seconds later.
Write-Host "    Waiting for the API to become ready ..."
$apiReady = $false
for ($attempt = 1; $attempt -le 60; $attempt++) {
    try {
        $ready = Invoke-WebRequest -Uri 'http://localhost:8000/health/ready' -UseBasicParsing -TimeoutSec 2
        if ($ready.StatusCode -eq 200) {
            $apiReady = $true
            break
        }
    } catch {}
    Start-Sleep -Seconds 1
}
if ($apiReady) {
    Write-Ok "API is ready"
} else {
    Write-Warn "API did not become ready within 60 seconds. Check the [API] output below."
}
Start-Process "http://localhost:5173"

Write-Host ""
Write-Host "===============================================" -ForegroundColor Magenta
Write-Host "   Campus Service Hub is running!" -ForegroundColor Magenta
Write-Host "===============================================" -ForegroundColor Magenta
Write-Host ""
Write-Host "   Open      http://localhost:5173" -ForegroundColor White
Write-Host "   API docs  http://localhost:8000/docs" -ForegroundColor White
Write-Host ""
Write-Host "   Demo accounts — password: Campus@123" -ForegroundColor Yellow
Write-Host "     Admin    admin@crimson.edu.np" -ForegroundColor DarkYellow
Write-Host "     Faculty  hod.bcsit@crimson.edu.np" -ForegroundColor DarkYellow
Write-Host "     (also: hod.bca, hod.bba, hod.bpharm, hod.mlt, hod.nursing)" -ForegroundColor DarkGray
Write-Host ""
Write-Host "   Output streaming below. Press Ctrl+C to stop both servers." -ForegroundColor DarkGray
Write-Host "   ────────────────────────────────────────────────────────────" -ForegroundColor DarkGray
Write-Host ""

# ── Stream output from both jobs into this terminal ───────────────────────────
try {
    while ($true) {
        # Drain API output
        $apiLines = Receive-Job $apiJob -ErrorAction SilentlyContinue
        foreach ($line in $apiLines) {
            if ($line) { Write-Host "[API] $line" -ForegroundColor DarkCyan }
        }

        # Drain Web output
        $webLines = Receive-Job $webJob -ErrorAction SilentlyContinue
        foreach ($line in $webLines) {
            if ($line) { Write-Host "[WEB] $line" -ForegroundColor DarkGreen }
        }

        # Detect crashes
        if ($apiJob.State -eq 'Failed') {
            Write-Host "" 
            Write-Host "[API] Server crashed!" -ForegroundColor Red
            Receive-Job $apiJob -ErrorAction SilentlyContinue |
                ForEach-Object { Write-Host "[API] $_" -ForegroundColor Red }
            break
        }
        if ($webJob.State -eq 'Failed') {
            Write-Host ""
            Write-Host "[WEB] Server crashed!" -ForegroundColor Red
            Receive-Job $webJob -ErrorAction SilentlyContinue |
                ForEach-Object { Write-Host "[WEB] $_" -ForegroundColor Red }
            break
        }

        Start-Sleep -Milliseconds 300
    }
} finally {
    # ── Graceful shutdown ──────────────────────────────────────────────────────
    Write-Host ""
    Write-Host "Stopping servers..." -ForegroundColor Yellow

    Stop-Job  $apiJob, $webJob -ErrorAction SilentlyContinue
    Remove-Job $apiJob, $webJob -Force -ErrorAction SilentlyContinue

    # Kill any process still listening on our ports
    foreach ($port in @(8000, 5173)) {
        $lines = & netstat -ano 2>$null | Select-String ":$port\s.*LISTENING"
        foreach ($match in $lines) {
            $pid = ($match.Line.Trim() -split '\s+')[-1]
            if ($pid -match '^\d+$') {
                taskkill /PID $pid /F 2>&1 | Out-Null
            }
        }
    }

    Write-Host "Stopped." -ForegroundColor Green
}
