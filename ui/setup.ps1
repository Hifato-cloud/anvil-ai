# Anvil AI setup. It lists what is missing, asks once, then installs it. It needs no admin rights.
# -Pretend shows what would happen on a PC with nothing installed, and changes nothing.
param([switch]$NoQuestions, [switch]$NoShortcut, [switch]$Pretend, [double]$PretendCard = -1)
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root "backend\.venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"
$ModelFile = Join-Path $Root "backend\data\anvil_model.txt"
$Models = @{ "gemma4:e4b" = "6.6 GB"; "gemma4:12b" = "7.7 GB" }

function Say($text, $color = "Gray") { Write-Host "  $text" -ForegroundColor $color }
function Ask($question) {
    if ($NoQuestions) { return $false }
    if ($Pretend) { Say "$question (y/n) y"; return $true }
    return ((Read-Host "  $question (y/n)") -match '^\s*[yY]')
}
function Find-Python {
    if ($Pretend) { return $null }
    $tries = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in "-3.12", "-3.13", "-3.11") {
            $found = & py $v -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $found) { $tries += "$found".Trim() }
        }
    }
    foreach ($v in "312", "313", "311") { $tries += Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe" }
    return $tries | Where-Object { Test-Path $_ } | Select-Object -First 1
}
function Find-Ollama {
    if ($Pretend) { return $null }
    $found = (Get-Command ollama -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $found) { $found = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe" }
    if (Test-Path $found) { return $found }
}
function Find-Pob {
    if ($Pretend) { return $null }
    "$env:APPDATA\Path of Building Community (PoE2)", "$env:ProgramFiles\Path of Building Community (PoE2)", "${env:ProgramFiles(x86)}\Path of Building Community (PoE2)", "$env:LOCALAPPDATA\Path of Building Community (PoE2)" |
        Where-Object { Test-Path $_ } | Select-Object -First 1
}
# The graphics card's memory in GB, as Windows' display driver reports it.
function Get-CardMemory {
    if ($PretendCard -ge 0) { return $PretendCard }
    $sizes = Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*" -Name "HardwareInformation.qwMemorySize" -ErrorAction SilentlyContinue |
        ForEach-Object { [double]$_."HardwareInformation.qwMemorySize" / 1GB }
    return [math]::Round((@($sizes) + 0 | Measure-Object -Maximum).Maximum)
}
# Gets an official installer. It only runs if its fingerprint, or its signature, is the maker's own.
function Install-From($name, $url, $signer, $sha256, $arguments) {
    if ($Pretend) { Say "Would download $url, check that it is genuine, and run it."; return }
    $folder = Join-Path ([IO.Path]::GetTempPath()) ("anvil-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory $folder | Out-Null
    $file = Join-Path $folder "$name.exe"
    try {
        Say "Downloading $name..."
        (New-Object Net.WebClient).DownloadFile($url, $file)
        if ($sha256) { $good = (Get-FileHash $file -Algorithm SHA256).Hash -eq $sha256 }
        else { $sign = Get-AuthenticodeSignature $file; $good = $sign.Status -eq "Valid" -and $sign.SignerCertificate.Subject -like "*$signer*" }
        if (-not $good) { Say "The $name download is not the original file, so it was not run." Red; return }
        # Wait for the installer only: -Wait would also wait for any program it opens at the end
        if ($arguments) { $run = Start-Process $file -ArgumentList $arguments -PassThru } else { $run = Start-Process $file -PassThru }
        $run.WaitForExit()
    } catch { Say "$name could not be downloaded: $($_.Exception.Message)" Red }
    finally { Remove-Item $file -ErrorAction SilentlyContinue; Remove-Item $folder -ErrorAction SilentlyContinue }
}

Write-Host ""
Write-Host "  Anvil AI setup" -ForegroundColor Yellow
Write-Host ""
$card = Get-CardMemory
# A 16 GB card runs the smarter model and still leaves room for the game
$Model = if ($card -ge 15) { "gemma4:12b" } else { "gemma4:e4b" }
$python = Find-Python; $ollama = Find-Ollama; $pob = Find-Pob
$haveModel = $ollama -and ((& $ollama list 2>$null) -match [regex]::Escape($Model))
$need = @()
if (-not $pob) { $need += "Path of Building for PoE 2, does all the maths (about 445 MB)" }
if (-not $python) { $need += "Python 3.12, runs the app (about 26 MB)" }
if (-not (Test-Path $VenvPython) -or $Pretend) { $need += "Anvil AI's own parts, kept in this folder (about 150 MB)" }
$ai = @()
if (-not $ollama) { $ai += "Ollama, the free program that runs the AI on this PC (about 2 GB)" }
if (-not $haveModel) { $ai += "Gemma, the free AI model picked for your $(if ($card) { "$card GB " })graphics card (about $($Models[$Model]))" }

$wantApp = $true; $wantAi = $false
# Someone who already uses their own AI key is not asked about the big download again
$ownAi = $false
try { $ownAi = (Get-Content (Join-Path $Root "backend\data\anvil_ai.json") -Raw -ErrorAction Stop | ConvertFrom-Json).engine -in "claude", "other" } catch { }
if ($ownAi) { $ai = @() }
if ($need -or $ai) {
    Say "This PC still needs:"
    foreach ($x in $need + $ai) { Say "  - $x" White }
    Write-Host ""
    Say "They come from their makers' own pages. Saying yes also accepts their licences."
    if ($ai) {
        Say "The AI is free, but it is the big part. You can skip it and use your own key later,"
        Say "for Claude, OpenAI, Gemini or another AI. Type it in the app, never here."
    }
    if (Ask "Install all of it?") { $wantAi = -not $ownAi }
    elseif ($ai -and $need -and (Ask "Install it without the free AI? Build checks and prices still work")) { }
    elseif (-not $NoQuestions) { $wantApp = -not $need }
    if (-not $wantApp) { Say "Nothing was installed."; exit 0 }
}
$drive = (Get-Item $Root).PSDrive
$space = if ($wantAi -and $ai) { 14GB } else { 3GB }
if ($drive.Free -and $drive.Free -lt $space) { Say "This drive is low on space: $([math]::Round($drive.Free / 1GB)) GB free, about $([math]::Round($space / 1GB)) GB needed." Yellow }
Write-Host ""

# 1. Path of Building for PoE 2. Windows' own app list only has the one for the first game.
if (-not $pob -and -not $NoQuestions) {
    try {
        $release = Invoke-RestMethod "https://api.github.com/repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest" -Headers @{ "User-Agent" = "anvil-ai" }
        $asset = $release.assets | Where-Object { $_.name -like "*PoE2-Setup.exe" } | Select-Object -First 1
        $sha = "$($asset.digest)" -replace "^sha256:", ""
        if ($asset -and $sha.Length -eq 64) {
            Say "Its installer opens in its own window: press Next until it is done."
            Install-From "Path of Building" $asset.browser_download_url $null $sha
        }
    } catch { }
    $pob = Find-Pob
    if (-not $pob -and -not $Pretend) {
        Say "1/4 Path of Building was not installed. You need it: its page opens now. Install it, then run this again." Yellow
        Start-Process "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest"
    }
}
if ($pob) { Say "1/4 Path of Building for PoE 2: ready" Green }

# 2. Python
if (-not $python -and -not $NoQuestions) {
    Install-From "Python" "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" "Python Software Foundation" $null "/passive InstallAllUsers=0 Include_launcher=1 InstallLauncherAllUsers=0 Include_test=0"
    $python = Find-Python
}
if (-not $python -and -not $Pretend) { Say "Python 3.11, 3.12 or 3.13 is needed. Get it from python.org, then run this again." Red; exit 1 }
Say "2/4 Python: ready" Green

# 3. The app's own parts, kept inside this folder
if ($Pretend) { Say "Would get the app's parts into $Venv" }
else {
    if (-not (Test-Path $VenvPython)) { & $python -m venv $Venv }
    if (-not (Test-Path $VenvPython)) { Say "The app's folder could not be prepared. Move it out of Downloads or OneDrive and run this again." Red; exit 1 }
    Say "Getting the app's parts. This can take two minutes..."
    & $VenvPython -m pip install --disable-pip-version-check --quiet -r (Join-Path $Root "backend\requirements.txt")
    if ($LASTEXITCODE -ne 0) { Say "The download did not finish. Check your internet and run this again." Red; exit 1 }
    $broken = & $VenvPython -c "import fastapi, uvicorn, pydantic, httpx, numpy, PIL, tkinter" 2>&1
    if ($LASTEXITCODE -ne 0) { Say "Windows did not let one of the app's parts run, so Anvil AI can't start on this PC:" Red; Say "$($broken | Select-Object -Last 1)" Red; exit 1 }
}
Say "3/4 App parts: ready" Green

# 4. The AI. Checks and prices work without it.
if ($wantAi) {
    if (-not $ollama) {
        Install-From "Ollama" "https://ollama.com/download/OllamaSetup.exe" "Ollama" $null "/VERYSILENT /NORESTART"
        $ollama = Find-Ollama
    }
    if ($Pretend) { Say "Would download the AI model with: ollama pull $Model" }
    elseif ($ollama -and -not $haveModel) {
        Say "Downloading the AI model. This is the long one: $($Models[$Model])."
        for ($i = 0; $i -lt 20; $i++) { & $ollama list *> $null; if ($LASTEXITCODE -eq 0) { break }; Start-Sleep 1 }
        & $ollama pull $Model
        $haveModel = $LASTEXITCODE -eq 0
    }
}
if ($haveModel) {
    Set-Content -Path $ModelFile -Value $Model -Encoding ASCII
    Say "4/4 Local AI: ready ($Model)" Green
}
elseif ($ownAi) { Say "4/4 You use your own AI key, so the free AI was skipped." Green }
elseif (-not $Pretend) {
    Say "4/4 The free AI is not installed. Everything else works. Run this again to add it,"
    Say "or use your own AI key: in the app, open Ask a question, then Which AI answers."
}

if (-not $NoShortcut -and -not $Pretend) {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Anvil AI.lnk"))
    $link.TargetPath = "wscript.exe"
    $link.Arguments = "`"$(Join-Path $Root 'ui\start.vbs')`""
    $link.WorkingDirectory = $Root
    $link.IconLocation = Join-Path $Root "ui\anvil.ico"
    $link.Save()
}
Write-Host ""
if ($Pretend) { Say "Nothing was changed."; exit 0 }
if (-not $pob) { Say "Almost done. Install Path of Building, then open Anvil AI from your desktop." Yellow; exit 0 }
Say "Done. Anvil AI is on your desktop." Green
if (-not $NoQuestions) { Start-Process wscript.exe "`"$(Join-Path $Root 'ui\start.vbs')`"" }
exit 0
