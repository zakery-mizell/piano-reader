# Windows launcher for piano-reader, invoked by "Launch Piano Reader.bat".
# Mirrors "Launch Piano Reader.command" + run.sh: idempotent setup (Python 3.11
# venv, dependencies, one-time SoundFont + model-weight downloads), then serves
# the app on localhost:8000 and opens it in the default browser.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RootDir = $PSScriptRoot
Set-Location $RootDir

$Url = "http://127.0.0.1:8000"
$VenvDir = Join-Path $RootDir "backend\.venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$Soundfont = Join-Path $RootDir "tests\fixtures\GeneralUser_GS_v1.471.sf2"

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "error: 'uv' is required but was not found on PATH."
    Write-Host "       install it with:  winget install astral-sh.uv"
    Write-Host "       (or see https://docs.astral.sh/uv/) and relaunch."
    exit 1
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "warning: 'ffmpeg' was not found on PATH. The app will start, but"
    Write-Host "         analyzing audio will fail until it is installed:"
    Write-Host "         winget install Gyan.FFmpeg   (then relaunch)"
    Write-Host
}

# If a previous Piano Reader server is still running, stop it so this launch
# always serves the current code. Only processes whose command line contains
# this project's server (backend.app:app) are ever touched.
$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($conn in $listeners) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($conn.OwningProcess)" -ErrorAction SilentlyContinue
    if ($proc -and $proc.CommandLine -like "*backend.app:app*") {
        Write-Host "Stopping previous Piano Reader server (pid $($proc.ProcessId))..."
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
    }
}
# Give the port a moment to free up before binding again.
for ($i = 0; $i -lt 10; $i++) {
    if (-not (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 500
}

# Open the browser once the server responds, without blocking startup.
Start-Job -ScriptBlock {
    param($Url)
    for ($i = 0; $i -lt 120; $i++) {
        try {
            Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 | Out-Null
            Start-Process $Url
            break
        } catch {
            Start-Sleep -Seconds 1
        }
    }
} -ArgumentList $Url | Out-Null

Write-Host "Starting Piano Reader... this window will show setup/progress output."
Write-Host "First run may take a few minutes (one-time downloads)."
Write-Host "Leave this window open while you use the app. Close it to stop the server."
Write-Host

# 1. Python 3.11 venv (created only if missing; uv downloads 3.11 if needed).
if (-not (Test-Path $VenvPython)) {
    Write-Host "[setup] creating Python 3.11 venv at backend\.venv ..."
    uv venv --python 3.11 $VenvDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# 2. Dependencies (idempotent; installs the project in editable mode).
Write-Host "[setup] installing dependencies ..."
uv pip install --python $VenvPython -e .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 3. SoundFont for test-fixture rendering (one-time network download if missing).
$MinSoundfontBytes = 20000000
$needsSoundfont = $true
if (Test-Path $Soundfont) {
    if ((Get-Item $Soundfont).Length -ge $MinSoundfontBytes) {
        $needsSoundfont = $false
    } else {
        Write-Host "Existing soundfont is too small; replacing: $Soundfont"
    }
}
if ($needsSoundfont) {
    Write-Host "[setup] one-time download: GeneralUser GS SoundFont (network) ..."
    $tmp = "$Soundfont.tmp"
    Invoke-WebRequest -Uri "https://raw.githubusercontent.com/ROCKNIX/generaluser-gs/main/GeneralUser%20GS%20v1.471.sf2" -OutFile $tmp -UseBasicParsing
    if ((Get-Item $tmp).Length -lt $MinSoundfontBytes) {
        Remove-Item $tmp
        Write-Host "error: downloaded soundfont is too small"
        exit 1
    }
    Move-Item -Force $tmp $Soundfont
}

# 4. Transcription model weights (one-time network download if missing). The
#    piano baseline downloads automatically; the Mirelo/MuScriptor default
#    requires a one-time gated download, so its absence must not block launch.
Write-Host "[setup] ensuring transcription model weights are cached (one-time network if missing) ..."
& $VenvPython -m backend.pipeline.transcribe piano_transcription_inference
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $VenvPython -m backend.pipeline.transcribe muscriptor-large
if ($LASTEXITCODE -ne 0) {
    Write-Host "[setup] Mirelo/MuScriptor Large weights are not downloaded yet. To get them, run:"
    Write-Host "        `"$VenvPython`" -m backend.pipeline.muscriptor_setup large"
    Write-Host "        The app still runs; the piano baseline engine remains selectable."
}

# 5. Serve the FastAPI app + static UI.
Write-Host "[run] piano-reader is starting on $Url"
& $VenvPython -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
exit $LASTEXITCODE
