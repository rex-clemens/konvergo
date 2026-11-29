﻿# Installe Ubuntu (WSL) puis OpenFOAM.org, sans aucune saisie, pour la CFD 3D de Konvergo.
# Prérequis : WSL activé (wsl --install --no-distribution, en administrateur) et PC redémarré.
# Usage : powershell -ExecutionPolicy Bypass -File installer-openfoam.ps1
# L'installation se fait avec le compte « root » de cette distribution dédiée à OpenFOAM :
# pas de compte ni de mot de passe à créer pendant l'installation.

$ErrorActionPreference = "Stop"
$distro = "Ubuntu-24.04"

function Get-Distros { (wsl.exe -l -q 2>$null | Out-String).Replace("`0", "") }

if ((Get-Distros) -notmatch [regex]::Escape($distro)) {
    Write-Host "1/2 Installation de $distro (sans fenêtre)…" -ForegroundColor Cyan
    wsl.exe --install -d $distro --no-launch
    if ((Get-Distros) -notmatch [regex]::Escape($distro)) {
        Write-Host "Windows demande un redémarrage pour terminer l'activation de WSL. Redémarre, puis relance ce script." -ForegroundColor Yellow
        exit 0
    }
}

Write-Host "2/2 Installation d'OpenFOAM dans $distro (plusieurs minutes)…" -ForegroundColor Cyan
$script = Join-Path $PSScriptRoot "install-openfoam.sh"
$drive = $script.Substring(0, 1).ToLower()
$wslScript = "/mnt/$drive" + $script.Substring(2).Replace("\", "/")
wsl.exe -d $distro -u root -- bash "$wslScript"
if ($LASTEXITCODE -ne 0) { throw "L'installation d'OpenFOAM a échoué (voir les messages ci-dessus)." }
Write-Host "OpenFOAM est installé. Dans Konvergo : Simulation > Étude fluide 3D (OpenFOAM) > Calculer." -ForegroundColor Green
