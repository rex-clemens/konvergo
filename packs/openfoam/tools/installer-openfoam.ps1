# Installe Ubuntu (WSL) puis OpenFOAM.org, pour l'étude « Fluide 3D (OpenFOAM) » de Konvergo.
# Prérequis : WSL installé (wsl --install --no-distribution, en administrateur) ET PC redémarré.
# Usage : powershell -ExecutionPolicy Bypass -File installer-openfoam.ps1
# Étapes interactives : création de ton compte Ubuntu (nom + mot de passe), puis mot de passe « sudo ».

$ErrorActionPreference = "Stop"
$distro = "Ubuntu-24.04"

$present = (wsl.exe -l -q 2>$null | Out-String).Replace("`0", "")
if ($present -notmatch [regex]::Escape($distro)) {
    Write-Host "1/2 Installation de $distro (une fenêtre te demandera de créer ton compte Linux)…" -ForegroundColor Cyan
    wsl.exe --install -d $distro
    Write-Host "Quand ton compte Ubuntu est créé, ferme la fenêtre Ubuntu et relance ce script." -ForegroundColor Yellow
    exit 0
}

Write-Host "2/2 Installation d'OpenFOAM dans $distro (ton mot de passe Ubuntu sera demandé)…" -ForegroundColor Cyan
$script = Join-Path $PSScriptRoot "install-openfoam.sh"
$drive = $script.Substring(0, 1).ToLower()
$wslScript = "/mnt/$drive" + $script.Substring(2).Replace("\", "/")
wsl.exe -d $distro -- bash "$wslScript"
if ($LASTEXITCODE -ne 0) { throw "L'installation d'OpenFOAM a échoué (voir les messages ci-dessus)." }
Write-Host "OpenFOAM est installé. Dans Konvergo : Simulation > Étude fluide 3D (OpenFOAM) > Calculer." -ForegroundColor Green
