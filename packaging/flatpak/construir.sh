#!/bin/sh
# Arma el Flatpak de Chac Mool TL en tu computadora y lo instala para probarlo.
#
#   ./construir.sh            arma e instala (solo para tu usuario)
#   ./construir.sh --paquete  además crea ChacMoolTL.flatpak, un archivo que
#                             puedes instalar en otra computadora con
#                             flatpak install --user ChacMoolTL.flatpak
#
# Para abrirlo:  flatpak run io.github.rdarkstar.ChacMoolTL
# (o búscalo en el menú de aplicaciones)
set -e
cd "$(dirname "$0")"
ID=io.github.rdarkstar.ChacMoolTL
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/chacmooltl-flatpak"

if ! command -v flatpak-builder >/dev/null; then
    echo "== Instalando flatpak y flatpak-builder (pide tu contraseña)"
    sudo apt install -y flatpak flatpak-builder
fi

echo "== Repositorio de Flathub (de ahí sale el entorno de KDE)"
flatpak remote-add --user --if-not-exists flathub \
    https://dl.flathub.org/repo/flathub.flatpakrepo

echo "== Armando Chac Mool TL (la primera vez descarga el entorno de KDE y arma ffmpeg; tarda)"
flatpak-builder --user --install-deps-from=flathub --install --force-clean \
    --state-dir="$CACHE/estado" --repo="$CACHE/repo" \
    "$CACHE/build" "$ID.yml"

if [ "$1" = "--paquete" ]; then
    flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
        "$CACHE/repo" ChacMoolTL.flatpak "$ID"
    echo "== Listo: $(pwd)/ChacMoolTL.flatpak"
fi

echo
echo "Instalado. Ábrelo con:  flatpak run $ID"
