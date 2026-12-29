# Gets the newest Anvil AI from its GitHub page and puts it over this copy. Builds, notes, settings and keys stay.
param([switch]$NoStart, [string]$From = "")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Address = "https://github.com/anvil-ai-app/anvil-ai/archive/refs/heads/main.zip"
function Say($text, $color = "Gray") { Write-Host "  $text" -ForegroundColor $color }

Write-Host ""
Write-Host "  Anvil AI update" -ForegroundColor Yellow
Write-Host ""
if (Test-Path (Join-Path $Root ".git")) { Say "This is the maker's own copy, so it is not updated this way." Yellow; exit 1 }
if (-not (Test-Path $Python)) { Say "Run Setup Anvil AI first." Red; exit 1 }
$work = Join-Path ([IO.Path]::GetTempPath()) ("anvil-update-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $work | Out-Null
try {
    $zip = Join-Path $work "new.zip"
    Say "Downloading the newest version..."
    if ($From) { Copy-Item -LiteralPath $From $zip } else { (New-Object Net.WebClient).DownloadFile($Address, $zip) }
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $work "new")
    $new = Get-ChildItem (Join-Path $work "new") -Directory | Select-Object -First 1
    foreach ($must in "backend\app\anvil.py", "backend\requirements.txt", "ui\index.html", "ui\start.ps1") {
        if (-not $new -or -not (Test-Path (Join-Path $new.FullName $must))) { throw "The download is not complete." }
    }
    Say "Closing Anvil AI..."
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
        Where-Object { $_.ExecutablePath -eq $Python -or $_.CommandLine -like "*$Root\backend\.venv*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep 1
    # The download holds no builds, notes, settings or keys, so yours are left as they are
    Get-ChildItem $new.FullName -Force | Copy-Item -Destination $Root -Recurse -Force
    $ErrorActionPreference = "Continue"
    & $Python -m pip install --disable-pip-version-check --quiet -r (Join-Path $Root "backend\requirements.txt")
    if ($LASTEXITCODE -ne 0) { Say "One of the app's parts did not download. Check your internet and run this again." Red; exit 1 }
    Say "Done. You have the newest version." Green
    if (-not $NoStart) { Start-Process wscript.exe "`"$(Join-Path $Root 'ui\start.vbs')`"" }
} catch { Say "The update did not work: $($_.Exception.Message)" Red; Say "Your builds and notes are safe. Run this again in a minute."; exit 1 }
finally { Remove-Item -LiteralPath $work -Recurse -ErrorAction SilentlyContinue }
