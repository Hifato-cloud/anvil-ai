# Gets the newest Anvil AI from its GitHub page and puts it over this copy. Builds, notes, settings and keys stay.
# If the new version does not start, the old one is put back. start.ps1 runs this by itself when there is a new version.
param([switch]$NoStart, [string]$From = "", [string]$Sha = "")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
$Bad = Join-Path $Backend "data\anvil_bad_update.txt"
$Address = "https://github.com/anvil-ai-app/anvil-ai/archive/"
function Say($text, $color = "Gray") { Write-Host "  $text" -ForegroundColor $color }

Write-Host ""
Write-Host "  Anvil AI update" -ForegroundColor Yellow
Write-Host ""
if (Test-Path (Join-Path $Root ".git")) { Say "This is the maker's own copy, so it is not updated this way." Yellow; exit 1 }
if (-not (Test-Path $Python)) { Say "Run Setup Anvil AI first." Red; exit 1 }
if ($Sha -and $Sha -notmatch '^[0-9a-f]{40}$') { Say "That is not a version." Red; exit 1 }
$work = Join-Path ([IO.Path]::GetTempPath()) ("anvil-update-" + [guid]::NewGuid().ToString("N"))
$old = Join-Path $work "old"
New-Item -ItemType Directory $old -Force | Out-Null
$copied = $false
try {
    $zip = Join-Path $work "new.zip"
    Say "Downloading the newest version..."
    if ($From) { Copy-Item -LiteralPath $From $zip }
    else { (New-Object Net.WebClient).DownloadFile($Address + $(if ($Sha) { "$Sha.zip" } else { "refs/heads/main.zip" }), $zip) }
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $work "new")
    $new = Get-ChildItem (Join-Path $work "new") -Directory | Select-Object -First 1
    foreach ($must in "backend\app\anvil.py", "backend\app\main.py", "backend\requirements.txt", "ui\index.html", "ui\start.ps1", "ui\update.ps1") {
        if (-not $new -or -not (Test-Path (Join-Path $new.FullName $must))) { throw "The download is not complete." }
    }
    # Keep the version that works now, without the big folders the update never touches
    Get-ChildItem $Root -Force | Where-Object { $_.Name -ne "backend" } | Copy-Item -Destination $old -Recurse -Force
    New-Item -ItemType Directory (Join-Path $old "backend") -Force | Out-Null
    Get-ChildItem $Backend -Force | Where-Object { $_.Name -notin ".venv", "data", "__pycache__" } | Copy-Item -Destination (Join-Path $old "backend") -Recurse -Force
    Say "Closing Anvil AI..."
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
        Where-Object { $_.ExecutablePath -eq $Python -or $_.CommandLine -like "*$Backend\.venv*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep 1
    # The download holds no builds, notes, settings or keys, so yours are left as they are
    $copied = $true
    Get-ChildItem $new.FullName -Force | Copy-Item -Destination $Root -Recurse -Force
    Say "Checking that it works..."
    $ErrorActionPreference = "Continue"
    & $Python -m pip install --disable-pip-version-check --quiet -r (Join-Path $Backend "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "One of the app's parts did not download." }
    Push-Location $Backend
    try { & $Python -c "import app.main" 2>$null | Out-Null; $works = $LASTEXITCODE -eq 0 } finally { Pop-Location }
    if (-not $works) {
        if ($Sha) { Set-Content -LiteralPath $Bad -Value $Sha -Encoding ASCII }
        throw "The new version did not start."
    }
    # So that the next start knows it is up to date
    if ($Sha) { Set-Content -LiteralPath (Join-Path $Root "ui\version.txt") -Value $Sha -Encoding ASCII }
    Say "Done. You have the newest version." Green
    $code = 0
} catch {
    Say "The update did not work: $($_.Exception.Message)" Red
    if ($copied) { Get-ChildItem $old -Force | Copy-Item -Destination $Root -Recurse -Force; Say "The version you had is back." }
    Say "Your builds and notes are safe."
    $code = 1
} finally { Remove-Item -LiteralPath $work -Recurse -ErrorAction SilentlyContinue }
if (-not $NoStart) { Start-Process wscript.exe "`"$(Join-Path $Root 'ui\start.vbs')`"" }
exit $code
