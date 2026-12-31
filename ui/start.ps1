# Starts Anvil AI on this PC only (127.0.0.1) and opens its window.
param([switch]$NoWindow)
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { Start-Process (Join-Path $Root "Setup Anvil AI.cmd"); exit }

# A newer version on GitHub is put in first. No answer in 4 seconds, or updates turned off: the version you have opens.
function Get-NewVersion {
    if ((Test-Path (Join-Path $Root ".git")) -or (Test-Path (Join-Path $Backend "data\anvil_updates_off"))) { return "" }
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $newest = "$(Invoke-RestMethod 'https://api.github.com/repos/anvil-ai-app/anvil-ai/commits/main' -Headers @{ Accept = 'application/vnd.github.sha' } -UserAgent 'anvil-ai' -TimeoutSec 4)".Trim()
        if ($newest -notmatch '^[0-9a-f]{40}$') { return "" }
        foreach ($file in "ui\version.txt", "backend\data\anvil_bad_update.txt") {
            $file = Join-Path $Root $file
            if ((Test-Path $file) -and "$(Get-Content -LiteralPath $file -TotalCount 1)".Trim() -eq $newest) { return "" }
        }
        return $newest
    } catch { return "" }
}
$newest = Get-NewVersion
if ($newest) {
    Start-Process powershell.exe -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$(Join-Path $PSScriptRoot 'update.ps1')`"", "-NoStart", "-Sha", $newest -Wait
}
function Test-Anvil($port) {
    try { return (Invoke-RestMethod "http://127.0.0.1:$port/api/health" -TimeoutSec 2).app -eq "anvil-ai" } catch { return $false }
}
function Test-Free($port) {
    try { $l = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $port); $l.Start(); $l.Stop(); return $true } catch { return $false }
}
$port = 8785..8794 | Where-Object { -not (Test-Free $_) } | Where-Object { Test-Anvil $_ } | Select-Object -First 1
# Still running from before the files changed: close it, so the new version opens
if ($port) {
    $owner = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    $running = if ($owner) { Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue }
    $changed = @(Get-ChildItem (Join-Path $Backend "app") -Recurse -Include *.py, *.lua) + @(Get-Item (Join-Path $Backend "data\leveling.json") -ErrorAction SilentlyContinue) | Sort-Object LastWriteTime | Select-Object -Last 1
    if ($running -and $changed -and $running.StartTime -lt $changed.LastWriteTime) {
        Stop-Process -Id $running.Id -Force
        for ($i = 0; $i -lt 25 -and -not (Test-Free $port); $i++) { Start-Sleep -Milliseconds 200 }
        $port = $null
    }
}
if (-not $port) {
    $port = 8785..8794 | Where-Object { Test-Free $_ } | Select-Object -First 1
    $env:ANVIL_PORT = "$port"
    Start-Process $Python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$port", "--no-access-log" -WorkingDirectory $Backend -WindowStyle Hidden
    for ($i = 0; $i -lt 60 -and -not (Test-Anvil $port); $i++) { Start-Sleep -Milliseconds 400 }
}
if ($NoWindow) { Write-Output $port; exit }
$browser = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe" | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($browser) { Start-Process $browser "--app=http://127.0.0.1:$port", "--window-size=1240,900" } else { Start-Process "http://127.0.0.1:$port" }
