# Construit l'exécutable Windows de Konvergo, puis l'installateur si Inno Setup est présent.
# Usage (depuis la racine du dépôt, environnement virtuel prêt) :
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Étapes : tests -> PyInstaller -> test de fumée de l'exécutable -> Inno Setup.

# Les étapes natives (pytest, PyInstaller…) sont vérifiées via $LASTEXITCODE ; "Continue" évite que
# Windows PowerShell 5.1 traite leurs messages d'information sur stderr comme des erreurs fatales.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Environnement virtuel introuvable : lance d'abord l'installation (README)." }

Write-Host "1/4 Tests automatiques" -ForegroundColor Cyan
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Les tests échouent : pas de construction." }

Write-Host "2/4 PyInstaller" -ForegroundColor Cyan
# L'antivirus (analyse en temps réel) verrouille parfois les fichiers fraîchement écrits : on nettoie avec plusieurs essais.
foreach ($dir in @("dist\Konvergo", "build")) {
    for ($i = 0; $i -lt 10 -and (Test-Path $dir); $i++) {
        try { Remove-Item -Recurse -Force $dir -ErrorAction Stop } catch { Start-Sleep -Seconds 3 }
    }
    if (Test-Path $dir) { throw "Impossible de supprimer $dir (fichier ouvert ou verrouillé par l'antivirus)." }
}
& $py -m PyInstaller packaging\konvergo.spec --noconfirm --distpath dist --workpath build
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué." }

Write-Host "3/4 Test de fumée de l'exécutable" -ForegroundColor Cyan
$cli = Join-Path $root "dist\Konvergo\konvergo-cli.exe"
$tmp = Join-Path $env:TEMP ("konvergo-smoke-" + [guid]::NewGuid())
$env:KONVERGO_HOME = Join-Path $tmp "home"
& $cli new (Join-Path $tmp "projet")
& $cli build (Join-Path $tmp "projet")
if ($LASTEXITCODE -ne 0) { throw "L'exécutable ne calcule pas correctement le projet d'exemple." }
foreach ($ex in @("axe-filete", "platine")) {
    & $cli new (Join-Path $tmp $ex) --example $ex
    & $cli build (Join-Path $tmp $ex)
    if ($LASTEXITCODE -ne 0) { throw "L'exécutable échoue sur l'exemple $ex." }
}
& $cli sim (Join-Path $tmp "platine")
if ($LASTEXITCODE -ne 0) { throw "La simulation (maillage Gmsh + solveur) échoue dans l'exécutable." }
& $cli formulas check
if ($LASTEXITCODE -ne 0) { throw "Les formules ne passent pas leurs tests dans l'exécutable." }
Remove-Item Env:\KONVERGO_HOME
Remove-Item -Recurse -Force $tmp

Write-Host "4/4 Installateur" -ForegroundColor Cyan
$iscc = @(
    (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source,
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if ($iscc) {
    $version = (& $py -c "import konvergo; print(konvergo.__version__)").Trim()
    # l'antivirus bloque parfois l'écriture des ressources de l'installateur (erreur 110) : on réessaie
    for ($i = 1; $i -le 4; $i++) {
        & $iscc "/DAppVersion=$version" packaging\installer.iss
        if ($LASTEXITCODE -eq 0) { break }
        Write-Host "Inno Setup : nouvel essai ($i/4)…" -ForegroundColor Yellow
        Start-Sleep -Seconds 15
    }
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué." }
    Write-Host "Installateur : packaging\output\Konvergo-Setup-$version.exe" -ForegroundColor Green
} else {
    Write-Host "Inno Setup 6 non trouvé : seul dist\Konvergo\ a été produit." -ForegroundColor Yellow
    Write-Host "Installe-le (winget install JRSoftware.InnoSetup) puis relance ce script."
}
