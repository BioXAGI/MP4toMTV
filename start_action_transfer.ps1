$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$running = $false
try { $state = Invoke-RestMethod 'http://127.0.0.1:8795/api/state' -TimeoutSec 3; $running = [bool]$state.token } catch {}
if (-not $running) {
    $python = (Get-Command python).Source
    Start-Process -FilePath $python -ArgumentList @('action_transfer.py') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'action-transfer.log') -RedirectStandardError (Join-Path $PSScriptRoot 'action-transfer-error.log')
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        try { $state = Invoke-RestMethod 'http://127.0.0.1:8795/api/state' -TimeoutSec 2; $running = [bool]$state.token; if ($running) { break } } catch {}
    }
}
if (-not $running) { throw 'Action transfer did not start. See action-transfer-error.log.' }
Start-Process 'http://127.0.0.1:8795'
