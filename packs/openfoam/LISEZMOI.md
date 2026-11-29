# Pack OpenFOAM

L'étude « Fluide 3D (OpenFOAM) » de Konvergo écrit un cas OpenFOAM complet, puis le calcule
avec OpenFOAM installé dans WSL (Ubuntu). OpenFOAM (GPL-3) reste un logiciel séparé.

## Installation (une fois)
1. En administrateur : `wsl --install --no-distribution`, puis **redémarrer** le PC.
2. Lancer `tools\installer-openfoam.ps1`. Il installe Ubuntu 24.04 : crée ton compte Linux
   quand la fenêtre le demande.
3. Relancer `tools\installer-openfoam.ps1`. Il installe OpenFOAM.org ; ton mot de passe
   Ubuntu est demandé.

Konvergo détecte ensuite OpenFOAM tout seul (`/opt/openfoam*/etc/bashrc`).

## Sans WSL
Le cas écrit par Konvergo (dossier `cas-openfoam`, script `Allrun`) peut être copié et
calculé sur n'importe quel poste Linux ou serveur de calcul avec OpenFOAM.org 11 à 13.
