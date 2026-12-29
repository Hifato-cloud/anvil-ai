# Starts Anvil AI on this PC only (127.0.0.1) and opens its window.
param([switch]$NoWindow)
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { Start-Process (Join-Path $Root "Setup Anvil AI.cmd"); exit }
function Test-Anvil($port) {
    try { return (Invoke-RestMethod "http://127.0.0.1:$port/api/health" -TimeoutSec 2).app -eq "anvil-ai" } catch { return $false }
}
function Test-Free($port) {
    try { $l = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $port); $l.Start(); $l.Stop(); return $true } catch { return $false }
}
$port = 8785..8794 | Where-Object { -not (Test-Free $_) } | Where-Object { Test-Anvil $_ } | Select-Object -First 1
if (-not $port) {
    $port = 8785..8794 | Where-Object { Test-Free $_ } | Select-Object -First 1
    $env:ANVIL_PORT = "$port"
    Start-Process $Python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$port", "--no-access-log" -WorkingDirectory $Backend -WindowStyle Hidden
    for ($i = 0; $i -lt 60 -and -not (Test-Anvil $port); $i++) { Start-Sleep -Milliseconds 400 }
}
if ($NoWindow) { Write-Output $port; exit }
$browser = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe" | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($browser) { Start-Process $browser "--app=http://127.0.0.1:$port", "--window-size=1240,900" } else { Start-Process "http://127.0.0.1:$port" }
