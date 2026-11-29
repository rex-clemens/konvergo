#!/bin/bash
# Installation d'OpenFOAM.org (paquets officiels Ubuntu) pour Konvergo.
# Source : https://openfoam.org/download/ (dépôt dl.openfoam.org)
set -e
sudo apt-get update
sudo apt-get install -y wget software-properties-common ca-certificates
sudo sh -c "wget -O - https://dl.openfoam.org/gpg.key > /etc/apt/trusted.gpg.d/openfoam.asc"
sudo add-apt-repository -y http://dl.openfoam.org/ubuntu
sudo apt-get update
# version la plus récente disponible dans le dépôt (13, sinon 12)
for v in 13 12 11; do
    if apt-cache show "openfoam$v" >/dev/null 2>&1; then
        sudo apt-get install -y "openfoam$v"
        echo "source /opt/openfoam$v/etc/bashrc" >> ~/.bashrc
        echo "OpenFOAM $v installé dans /opt/openfoam$v"
        exit 0
    fi
done
echo "Aucun paquet openfoam trouvé dans le dépôt : voir https://openfoam.org/download/" >&2
exit 1
