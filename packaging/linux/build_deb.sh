#!/bin/bash
# Arma el paquete .deb de Chac Mool Messenger (Debian, Ubuntu, Mint,
# Raspberry Pi OS...). Es "all": el mismo archivo sirve en cualquier
# arquitectura, porque el programa es Python y usa GTK del sistema.
#
#   bash packaging/linux/build_deb.sh
#
# Deja dist/chacmool_<versión>_all.deb. Necesita python3, pip (para bajar
# slixmpp) y dpkg-deb. Para armarlo sin internet: SLIXMPP_SDIST=ruta al
# slixmpp-1.8.5.tar.gz ya descargado.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
here="$ROOT/packaging/linux"
SLIXMPP_VERSION=1.8.5

APPVER="$(python3 -c 'import re,sys; print(re.search(r"EMESENE_VERSION\s*=\s*\"([^\"]+)\"", open(sys.argv[1]).read()).group(1))' "$ROOT/emesene/Info.py")"
# 3.0.5-beta1 -> 3.0.5~beta1 (así dpkg la ordena antes que la 3.0.5)
DEBVER="${APPVER//-/\~}"
echo "== Chac Mool $APPVER (paquete $DEBVER)"

WORK="$ROOT/dist/deb"
PKG="$WORK/chacmool_${DEBVER}_all"
OUT="$ROOT/dist/chacmool_${DEBVER}_all.deb"
rm -rf "$WORK"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/share/chacmool/vendor" \
         "$PKG/usr/share/applications" "$PKG/usr/share/doc/chacmool"

echo "== programa"
cp -a "$ROOT/emesene/." "$PKG/usr/share/chacmool/"
# las traducciones editables (.po/.pot) no hacen falta: el programa usa los .mo
find "$PKG/usr/share/chacmool/po" \( -name '*.po' -o -name '*.pot' \) -delete
# de qué commit sale este paquete (lo muestra el registro al iniciar)
sha="${GITHUB_SHA:-$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo desconocido)}"
echo "${sha:0:8} $(date -u '+%Y-%m-%d %H:%M UTC')" > "$PKG/usr/share/chacmool/BUILD"
app="$PKG/usr/share/chacmool"
rm -rf "$app/test" "$app/lintreport.sh" "$app/documentation.epydoc"
find "$app" \( -name __pycache__ -o -name '*.pyc' -o -name '*.pyo' \
               -o -name '*.orig' -o -name '*.rej' -o -name '*~' \) -prune \
     -exec rm -rf {} +

echo "== slixmpp $SLIXMPP_VERSION (copia propia; ver el lanzador)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
if [ -n "${SLIXMPP_SDIST:-}" ]; then
    cp "$SLIXMPP_SDIST" "$tmp/"
else
    python3 -m pip download --quiet --no-deps --no-binary :all: \
        "slixmpp==$SLIXMPP_VERSION" -d "$tmp"
fi
tar -xzf "$tmp"/slixmpp-*.tar.gz -C "$tmp"
src="$(find "$tmp" -maxdepth 1 -type d -name "slixmpp-$SLIXMPP_VERSION")"
cp -a "$src/slixmpp" "$app/vendor/slixmpp"
cp "$src/LICENSE" "$app/vendor/slixmpp/LICENSE"
# solo Python: la parte en C es opcional (más rápida) y dependería de la
# arquitectura
find "$app/vendor" \( -name '*.c' -o -name '*.pyx' -o -name '*.so' \
                      -o -name __pycache__ \) -prune -exec rm -rf {} +

echo "== lanzador, menú e íconos"
install -m 755 "$here/chacmool" "$PKG/usr/bin/chacmool"
install -m 644 "$here/chacmool.desktop" "$PKG/usr/share/applications/chacmool.desktop"
icons="$ROOT/emesene/data/icons/hicolor"
for dir in "$icons"/*/; do
    size="$(basename "$dir")"
    for f in "$dir"apps/emesene.png "$dir"apps/emesene.svg; do
        [ -f "$f" ] || continue
        dest="$PKG/usr/share/icons/hicolor/$size/apps"
        mkdir -p "$dest"
        install -m 644 "$f" "$dest/chacmool.${f##*.}"
    done
done

echo "== documentación"
install -m 644 "$here/copyright" "$PKG/usr/share/doc/chacmool/copyright"
for f in README.markdown PRIVACY.md CONTRIBUTORS; do
    install -m 644 "$ROOT/$f" "$PKG/usr/share/doc/chacmool/$f"
done
{
    echo "chacmool ($DEBVER) unstable; urgency=medium"
    echo
    echo "  * Chac Mool Messenger $APPVER."
    echo "    https://github.com/rdarkstar/ChacMool/releases"
    echo
    echo " -- Ramón (rdarkstar) <49957222+rdarkstar@users.noreply.github.com>  $(date -R -u)"
} | gzip -9n > "$PKG/usr/share/doc/chacmool/changelog.gz"
chmod 644 "$PKG/usr/share/doc/chacmool/changelog.gz"

echo "== control"
install -m 755 "$here/postinst" "$PKG/DEBIAN/postinst"
install -m 755 "$here/prerm" "$PKG/DEBIAN/prerm"
size="$(du -sk --exclude=DEBIAN "$PKG" | cut -f1)"
sed -e "s/@DEBVER@/$DEBVER/" -e "s/@SIZE@/$size/" "$here/control.in" \
    > "$PKG/DEBIAN/control"

# permisos normales: carpetas 755, archivos 644, ejecutables 755
find "$PKG" -type d -exec chmod 755 {} +
find "$PKG/usr/share" -type f -exec chmod 644 {} +
chmod 755 "$PKG/usr/bin/chacmool" "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"

dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT"
rm -rf "$WORK"
echo "== listo: $OUT ($(du -h "$OUT" | cut -f1))"
