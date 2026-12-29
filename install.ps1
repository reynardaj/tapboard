$ErrorActionPreference = "Stop"

$InstallDir = Join-Path $env:LOCALAPPDATA "tapboard"
$RepoRaw = "https://raw.githubusercontent.com/reynardaj/tapboard/main"
$Ch57xApi = "https://api.github.com/repos/kriomant/ch57x-keyboard-tool/releases/latest"

Write-Host "==> Installing tapboard to $InstallDir" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

# 1. Detect Python 3
$PyCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    try {
        & py -3 --version | Out-Null
        $PyCmd = "py -3"
    } catch {}
}
if (-not $PyCmd -and (Get-Command python -ErrorAction SilentlyContinue)) {
    try {
        $ver = & python -c "import sys; print(sys.version_info[0])"
        if ($ver -eq "3") { $PyCmd = "python" }
    } catch {}
}
if (-not $PyCmd) {
    Write-Host "Python 3 not found. Install it first with:" -ForegroundColor Yellow
    Write-Host "  winget install Python.Python.3.12" -ForegroundColor White
    exit 1
}

# 2. Download tapboard.py and starter YAML
Write-Host "==> Downloading tapboard.py..." -ForegroundColor Cyan
Invoke-WebRequest -UseBasicParsing "$RepoRaw/tapboard.py" -OutFile (Join-Path $InstallDir "tapboard.py")
Invoke-WebRequest -UseBasicParsing "$RepoRaw/macropad.example.yaml" -OutFile (Join-Path $InstallDir "macropad.example.yaml")

# 3. Download prebuilt ch57x-keyboard-tool.exe (optional for flashing)
$ToolPath = Join-Path $InstallDir "ch57x-keyboard-tool.exe"
try {
    Write-Host "==> Fetching latest ch57x-keyboard-tool for Windows..." -ForegroundColor Cyan
    $rel = Invoke-RestMethod -Uri $Ch57xApi -Headers @{ "User-Agent" = "tapboard-installer" }
    $asset = $rel.assets | Where-Object { $_.name -like "*windows-msvc*.zip" } | Select-Object -First 1
    if ($asset) {
        $zipPath = Join-Path $env:TEMP "ch57x-keyboard-tool.zip"
        $extractDir = Join-Path $env:TEMP "ch57x-keyboard-tool-extract"
        Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile $zipPath
        if (Test-Path $extractDir) { Remove-Item -Recurse -Force $extractDir }
        Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
        $exe = Get-ChildItem -Path $extractDir -Recurse -Filter "ch57x-keyboard-tool.exe" | Select-Object -First 1
        if ($exe) {
            Copy-Item -Path $exe.FullName -Destination $ToolPath -Force
            Write-Host "    Installed ch57x-keyboard-tool.exe ($($rel.tag_name))" -ForegroundColor Green
        }
        Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
        Remove-Item -Recurse -Force $extractDir -ErrorAction SilentlyContinue
    } else {
        Write-Host "    No Windows zip found in release; visualizer still works." -ForegroundColor Yellow
    }
} catch {
    Write-Host "    Skipped ch57x-keyboard-tool download ($($_.Exception.Message))." -ForegroundColor Yellow
}

# 4. Create tapboard.cmd launcher shim
$ShimPath = Join-Path $InstallDir "tapboard.cmd"
"@echo off`r`n$PyCmd `"%~dp0tapboard.py`" %*`r`n" | Set-Content -Path $ShimPath -Encoding ASCII

# 5. Add InstallDir to User PATH (idempotent)
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
$Parts = @()
if ($UserPath) { $Parts = $UserPath -split ";" | Where-Object { $_ -ne "" } }
if ($Parts -notcontains $InstallDir) {
    $NewPath = (@($Parts) + $InstallDir) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
    $env:PATH = "$InstallDir;$env:PATH"
    Write-Host "==> Added $InstallDir to User PATH." -ForegroundColor Green
}

# 6. Check UsbDk (only needed for flashing onboard memory)
$HasUsbDk = (Test-Path "HKLM:\SOFTWARE\UsbDk") -or
            (Test-Path "C:\Program Files\UsbDk Runtime Library") -or
            (Test-Path "C:\Program Files (x86)\UsbDk Runtime Library")
if (-not $HasUsbDk) {
    Write-Host ""
    Write-Host "Note: Live visualizer works immediately (no driver needed)." -ForegroundColor Cyan
    Write-Host "To FLASH keymaps to the macropad on Windows, install UsbDk once:" -ForegroundColor Yellow
    Write-Host "  https://github.com/daynix/UsbDk/releases" -ForegroundColor White
}

Write-Host ""
Write-Host "Done! Run 'tapboard' in PowerShell or Windows Terminal." -ForegroundColor Green
