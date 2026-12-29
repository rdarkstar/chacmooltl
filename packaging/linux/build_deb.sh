#!/bin/bash
# Arma el paquete .deb de Chac Mool TL para la distribución donde se corre
# (Debian 12, 13, testing; Ubuntu 24.04, 26.04...). Hay que correrlo en esa
# misma distribución (en GitHub Actions, en su contenedor), porque lo que se
# mete al paquete se arma para su Python:
#
#   bash packaging/linux/build_deb.sh
#
# Deja dist/chacmooltl_<versión>~<distro>_<arquitectura>.deb, por ejemplo
# chacmooltl_0.12.0~ubuntu24.04_amd64.deb.
#
# Qué se usa del sistema y qué va dentro del paquete:
# - del sistema (dependencias del paquete): Python 3, requests, numpy,
#   ffmpeg, PulseAudio/PipeWire y, si la distribución lo trae (Debian 13 o
#   más nueva, Ubuntu 26.04), PySide6 (Qt 6);
# - dentro, en /usr/share/chacmooltl/vendor: lo que la distribución no trae
#   o trae demasiado viejo: PySide6 (si no está), Telethon, py-tgcalls y
#   NTgCalls (llamadas), slixmpp 1.8.5 y lo de OMEMO, segno (código QR).
#
# Necesita: python3, python3-venv, dpkg-dev, internet (pip). Opcional:
#   VENDOR_QT=1                meter PySide6 aunque el sistema lo traiga
#   TELEGRAM_API_ID/_HASH      las llaves de Telegram (packaging/write_apikeys.py)
#   SLIXMPP_SDIST=ruta         slixmpp-1.8.5.tar.gz ya descargado
#   PYTHON=ruta                el Python del sistema (/usr/bin/python3)

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
here="$ROOT/packaging/linux"
PY="${PYTHON:-/usr/bin/python3}"

APPVER="$(python3 -c 'import re,sys; print(re.search(r"EMESENE_VERSION\s*=\s*\"([^\"]+)\"", open(sys.argv[1]).read()).group(1))' "$ROOT/chacmooltl/Info.py")"
DEBVER="${APPVER//-/\~}"

# para qué distribución: debian12, debian13, debiantesting, ubuntu24.04...
. /etc/os-release
DISTRO="${ID}${VERSION_ID:-${VERSION_CODENAME:-testing}}"
case "$ID" in debian) DISTRO="deb${VERSION_ID:-${VERSION_CODENAME:-testing}}" ;; esac
ARCH="$(dpkg --print-architecture)"
PYVER="$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
PYNEXT="$("$PY" -c 'import sys; print("%d.%d" % (sys.version_info[0], sys.version_info[1] + 1))')"
VERSION="${DEBVER}~${DISTRO}"
NAME="chacmooltl_${VERSION}_${ARCH}"
echo "== Chac Mool TL $APPVER para $PRETTY_NAME ($ARCH, Python $PYVER)"

has_pkg() { apt-cache show "$1" >/dev/null 2>&1; }
# el primero que exista de varios nombres (p. ej. libglib2.0-0t64 en
# Ubuntu 24.04, libglib2.0-0 en Debian 12)
first_pkg() {
    for name in "$@"; do
        if has_pkg "$name"; then echo "$name"; return; fi
    done
    echo ""
}

SYSTEM_QT=0
if [ "${VENDOR_QT:-0}" != 1 ] && has_pkg python3-pyside6.qtwidgets && \
        has_pkg python3-pyside6.qtnetwork; then
    SYSTEM_QT=1
fi
echo "   PySide6: $([ $SYSTEM_QT = 1 ] && echo 'el del sistema' || echo 'dentro del paquete')"

WORK="$ROOT/dist/deb"
PKG="$WORK/$NAME"
OUT="$ROOT/dist/$NAME.deb"
rm -rf "$WORK"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/doc/chacmooltl"
app="$PKG/usr/share/chacmooltl"

echo "== programa"
mkdir -p "$app"
cp -a "$ROOT/chacmooltl/." "$app/"
find "$app/po" \( -name '*.po' -o -name '*.pot' \) -delete
rm -rf "$app/test" "$app/e3/telegram/_build_apikeys.py"
find "$app" \( -name __pycache__ -o -name '*.pyc' -o -name '*.pyo' \
               -o -name '*.orig' -o -name '*.rej' -o -name '*~' \) -prune \
     -exec rm -rf {} +
sha="${GITHUB_SHA:-$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo desconocido)}"
echo "${sha:0:8} $(date -u '+%Y-%m-%d %H:%M UTC') $DISTRO" > "$app/BUILD"
python3 "$ROOT/packaging/write_apikeys.py" "$app"

echo "== bibliotecas que van dentro (pip, para Python $PYVER)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
"$PY" -m venv "$tmp/venv"
"$tmp/venv/bin/python" -m pip install --quiet --upgrade pip
qt=""
[ $SYSTEM_QT = 0 ] && qt="--qt"
"$tmp/venv/bin/python" "$ROOT/packaging/vendor_libs.py" "$app/vendor" $qt

echo "== lanzador, menú e íconos"
install -m 755 "$here/chacmooltl" "$PKG/usr/bin/chacmooltl"
install -m 644 "$here/chacmooltl.desktop" "$PKG/usr/share/applications/chacmooltl.desktop"
icons="$ROOT/chacmooltl/data/icons/hicolor"
for dir in "$icons"/*/; do
    size="$(basename "$dir")"
    for f in "$dir"apps/chacmooltl.png "$dir"apps/chacmooltl.svg; do
        [ -f "$f" ] || continue
        dest="$PKG/usr/share/icons/hicolor/$size/apps"
        mkdir -p "$dest"
        install -m 644 "$f" "$dest/chacmooltl.${f##*.}"
    done
done

echo "== documentación"
install -m 644 "$here/copyright" "$PKG/usr/share/doc/chacmooltl/copyright"
mkdir -p "$PKG/usr/share/man/man1"
gzip -9n < "$here/chacmooltl.1" > "$PKG/usr/share/man/man1/chacmooltl.1.gz"
for f in README.markdown PRIVACY.md CONTRIBUTORS; do
    [ -f "$ROOT/$f" ] && install -m 644 "$ROOT/$f" "$PKG/usr/share/doc/chacmooltl/$f"
done
{
    echo "chacmooltl ($VERSION) unstable; urgency=medium"
    echo
    echo "  * Chac Mool TL $APPVER para $PRETTY_NAME."
    echo "    https://github.com/rdarkstar/chacmooltl/releases"
    echo
    echo " -- Ramón (rdarkstar) <49957222+rdarkstar@users.noreply.github.com>  $(date -R -u)"
} | gzip -9n > "$PKG/usr/share/doc/chacmooltl/changelog.gz"

echo "== dependencias"
depends=("python3 (>= $PYVER)" "python3 (<< $PYNEXT)" python3-requests
         python3-numpy ffmpeg)
add_dep() {
    local found
    found="$(first_pkg "$@")"
    if [ -n "$found" ]; then
        depends+=("$found")
    else
        echo "   (no hay ninguno de: $*)"
    fi
}
add_dep libpulse0
if [ $SYSTEM_QT = 1 ]; then
    for module in qtcore qtgui qtwidgets qtnetwork; do
        depends+=("python3-pyside6.$module")
    done
    # en Debian, lo que dibuja las ventanas (X11, Wayland) va aparte
    add_dep qt6-qpa-plugins
else
    # PySide6 de pip trae Qt; necesita del sistema lo de X11/Wayland
    for lib in libegl1 libgl1 libfontconfig1 libfreetype6 libxkbcommon0 \
               libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 \
               libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
               libxcb-render-util0 libxcb-shape0 libxcb-xfixes0 \
               libxcb-xkb1 libwayland-client0 libwayland-cursor0 \
               libwayland-egl1; do
        add_dep "$lib"
    done
    add_dep libdbus-1-3
    add_dep libglib2.0-0t64 libglib2.0-0
fi
recommends=(python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good
            python3-dbus)
join() { local IFS=','; echo "$*" | sed 's/,/, /g'; }

install -m 755 "$here/postinst" "$PKG/DEBIAN/postinst"
install -m 755 "$here/prerm" "$PKG/DEBIAN/prerm"
size="$(du -sk --exclude=DEBIAN "$PKG" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$size/" -e "s/@ARCH@/$ARCH/" \
    -e "s/@DEPENDS@/$(join "${depends[@]}")/" \
    -e "s/@RECOMMENDS@/$(join "${recommends[@]}")/" \
    "$here/control.in" > "$PKG/DEBIAN/control"
cat "$PKG/DEBIAN/control"

# permisos normales: carpetas 755, archivos 644, ejecutables y bibliotecas
# compiladas como venían
find "$PKG" -type d -exec chmod 755 {} +
find "$PKG/usr/share" -type f ! -name '*.so*' -exec chmod 644 {} +
find "$PKG/usr/share" -type f -name '*.so*' -exec chmod 755 {} +
chmod 755 "$PKG/usr/bin/chacmooltl" "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"

dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT"
rm -rf "$WORK"
echo "== listo: $OUT ($(du -h "$OUT" | cut -f1))"
