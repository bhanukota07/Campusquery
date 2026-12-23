# CampusQuery -- Windows LAN server startup
# Usage:  .\start-server.ps1
# Starts the FastAPI backend on 0.0.0.0 (default port 8000) which also
# serves the built React frontend, so clients open one URL.

$ErrorActionPreference = "Stop"
$ProjectRoot  = $PSScriptRoot
$BackendDir   = Join-Path $ProjectRoot "backend"
$FrontendDir  = Join-Path $ProjectRoot "frontend"
$DistDir      = Join-Path $FrontendDir "dist"

Write-Host ""
Write-Host "=========================================================="
Write-Host "  CampusQuery -- Windows LAN server startup"
Write-Host "=========================================================="

# ----------------------------------------------------------------------
# 1. Check prerequisites
# ----------------------------------------------------------------------
Write-Host "`n[1/5] Checking prerequisites..."

$pythonCmd = Get-Command "python" -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Host "ERROR: Python is not installed or not on PATH."
    Write-Host "       Install Python 3.10+ from https://www.python.org/"
    Write-Host "       and check 'Add Python to PATH' during install."
    exit 1
}
Write-Host "  Python found: $($pythonCmd.Source)"

$nodeCmd = Get-Command "node" -ErrorAction SilentlyContinue
if (-not $nodeCmd) {
    Write-Host "WARNING: Node.js not found. Cannot build frontend."
    Write-Host "         If frontend/dist already exists, we will use it."
} else {
    Write-Host "  Node found: $($nodeCmd.Source)"
}

# ----------------------------------------------------------------------
# 2. Build frontend if needed
# ----------------------------------------------------------------------
Write-Host "`n[2/5] Building frontend (if needed)..."

$needBuild = -not (Test-Path (Join-Path $DistDir "index.html"))
if ($nodeCmd -and $needBuild) {
    Write-Host "  frontend/dist missing -- running 'npm run build'..."
    Push-Location $FrontendDir
    try {
        if (-not (Test-Path "node_modules")) {
            Write-Host "  Installing dependencies (npm install)..."
            & npm install
            if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
        }
        & npm run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
    } finally {
        Pop-Location
    }
    Write-Host "  Frontend build complete."
} elseif ($nodeCmd -and -not $needBuild) {
    Write-Host "  frontend/dist already exists -- skipping build."
    Write-Host "  (Delete dist or run 'npm run build' to rebuild.)"
} elseif (-not $nodeCmd -and -not $needBuild) {
    Write-Host "  Using existing frontend/dist."
} else {
    Write-Host "ERROR: No frontend build and no Node.js to build one."
    Write-Host "       Install Node.js and run 'npm run build', or place a"
    Write-Host "       pre-built dist/ folder. Cannot start in production mode."
    exit 1
}

# ----------------------------------------------------------------------
# 3. Load backend .env and set production frontend base URL
# ----------------------------------------------------------------------
Write-Host "`n[3/5] Configuring environment..."

# Default .env values for LAN deployments.
$HostAddr = "0.0.0.0"
$Port     = "8000"

$envFile = Join-Path $BackendDir ".env"
if (Test-Path $envFile) {
    Write-Host "  Loading $envFile"
    Get-Content $envFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $key, $val = $line.Split("=", 2)
            $key = $key.Trim(); $val = $val.Trim()
            # Strip optional single/double quotes
            if ($val.StartsWith('"') -and $val.EndsWith('"')) { $val = $val.Substring(1, $val.Length - 2) }
            elseif ($val.StartsWith("'") -and $val.EndsWith("'")) { $val = $val.Substring(1, $val.Length - 2) }
            if ($key -eq "HOST") { $HostAddr = $val }
            if ($key -eq "PORT") { $Port = $val }
        }
    }
} else {
    Write-Host "  No backend/.env found -- using defaults."
    Write-Host "  (Create one from backend/.env.example to customize.)"
}

$env:HOST = $HostAddr
$env:PORT = $Port

# Point production frontend API calls at this backend on the server's LAN IP
# so the browser on another device can reach it. (Dist was already built with
# the VITE_API_BASE_URL at build time; this ensures the running server is the
# canonical base URL.)
$env:VITE_API_BASE_URL = ""   # Inlined at build; see frontend/.env.example
$env:FRONTEND_DIST_DIR = $DistDir

# ----------------------------------------------------------------------
# 4. Find server laptop's private IPv4 address
# ----------------------------------------------------------------------
Write-Host "`n[4/5] Detecting LAN IPv4 address..."

$lanIPv4 = $null
try {
    $lanIPv4 = (Get-NetIPAddress -AddressFamily IPv4 -PrefixOrigin Dhcp |
        Where-Object { $_.IPAddress -notlike "169.254.*" -and $_.IPAddress -ne "127.0.0.1" } |
        Select-Object -First 1).IPAddress
} catch {
    $lanIPv4 = $null
}

if (-not $lanIPv4) {
    try {
        $ipConfig = cmd /c "ipconfig | findstr /R /C:'IPv4'"
        $firstIPv4 = ($ipConfig | ForEach-Object {
            ($_ -split ':')[-1].Trim()
        } | Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' -and $_ -notlike '169.254.*' -and $_ -ne '127.0.0.1' } | Select-Object -First 1)
        $lanIPv4 = $firstIPv4
    } catch {
        $lanIPv4 = $null
    }
}

if ($lanIPv4) {
    $clientUrl = "http://${lanIPv4}:${Port}"
} else {
    $clientUrl = "http://<SERVER-LAN-IP>:${Port}"
    Write-Host "  Could not auto-detect IPv4. Find it in a browser with:"
    Write-Host "      http://ip or ask your network admin."
}

# ----------------------------------------------------------------------
# 5. Start FastAPI (single worker) -- AI + FAISS init happens once here
# ----------------------------------------------------------------------
Write-Host "`n[5/5] Starting FastAPI backend..."
Write-Host ""
Write-Host "  Server will listen on:  http://${HostAddr}:${Port}"
Write-Host "  Clients open:           ${clientUrl}"
Write-Host "  (Open this URL from any laptop or phone on the same Wi-Fi.)"
Write-Host ""
Write-Host "  Press Ctrl+C in this window to stop the server safely."
Write-Host "=========================================================="
Write-Host ""

# Push-Location so 'python -m app.main' resolves the package correctly.
Push-Location $BackendDir
try {
    # Single uvicorn worker: the in-process FAISS index + embedding model
    # are shared by every request; multiple workers would each load their
    # own copy and diverge. One worker keeps state consistent.
    & python -m uvicorn app.main:app --host $HostAddr --port $Port --workers 1
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "ERROR: FastAPI exited with code $LASTEXITCODE."
        Write-Host "       Check the logs above. Common causes:"
        Write-Host "         - port $Port already in use (use a different PORT in backend/.env)"
        Write-Host "         - missing Python deps:  pip install -r backend\requirements.txt"
        Write-Host "         - firewall blocking: see backend\LAN_DEPLOYMENT.md"
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}