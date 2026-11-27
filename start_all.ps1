[CmdletBinding()]
param([switch]$NoBuild)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$WebUi = Join-Path $Root 'web-ui'
$Ports = Get-Content -LiteralPath (Join-Path $Root 'ports.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$LogDir = Join-Path $Root 'work\service-logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Test-Health([string]$Url) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 3
        return $response.StatusCode -ge 200 -and $response.StatusCode -lt 500
    } catch { return $false }
}

function Wait-Health([string]$Name, [string]$Url, [int]$Seconds = 35) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    do {
        if (Test-Health $Url) { Write-Host "[OK] $Name  $Url" -ForegroundColor Green; return }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "$Name did not become healthy at $Url. Check $LogDir."
}

function Assert-PortAvailable([string]$Name, [int]$Port, [string]$Health) {
    if (Test-Health $Health) { Write-Host "[REUSE] $Name is already healthy on port $Port." -ForegroundColor Cyan; return $false }
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) { throw "Port $Port is occupied by PID $($listener.OwningProcess), but $Name health check failed." }
    return $true
}

$bridgePort = [int]$Ports.bridge.port
if (Assert-PortAvailable 'Bridge' $bridgePort $Ports.bridge.health) {
    $bridgeCommand = "`$env:MP4MTV_BRIDGE_PORT='$bridgePort'; python web_bridge.py"
    Start-Process -FilePath 'powershell.exe' -ArgumentList '-NoProfile','-Command',$bridgeCommand -WorkingDirectory $Root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir 'bridge.out.log') -RedirectStandardError (Join-Path $LogDir 'bridge.err.log') | Out-Null
    Wait-Health 'Bridge' $Ports.bridge.health
}

$webPort = [int]$Ports.web_ui.port
if (Assert-PortAvailable 'Web UI' $webPort $Ports.web_ui.health) {
    if (-not $NoBuild) {
        Write-Host '[BUILD] Web UI production bundle…' -ForegroundColor Yellow
        & npm.cmd run build --prefix $WebUi
        if ($LASTEXITCODE -ne 0) { throw 'Web UI build failed.' }
    }
    Start-Process -FilePath 'cmd.exe' -ArgumentList '/d','/c',"npm run start -- --port $webPort" -WorkingDirectory $WebUi -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir 'web-ui.out.log') -RedirectStandardError (Join-Path $LogDir 'web-ui.err.log') | Out-Null
    Wait-Health 'Web UI' $Ports.web_ui.health
}

Write-Host ''
Write-Host "MP4MTV ready: $($Ports.web_ui.url)" -ForegroundColor Green
Write-Host "Bridge ready: $($Ports.bridge.url)" -ForegroundColor Green
