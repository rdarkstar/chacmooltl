#!/usr/bin/env bash
# Arma la versión portable de Chac Mool TL para Windows.
#
# Se corre dentro de MSYS2 UCRT64 (en GitHub Actions, ver
# .github/workflows/windows-portable.yml), desde la raíz del repositorio,
# con los paquetes ya instalados. Deja la carpeta en dist/<nombre>/ y el
# .zip en dist/<nombre>.zip.
#
# Estructura de la carpeta:
#   Chac Mool TL.exe                 lanzador (sin consola)
#   Chac Mool TL (consola).bat       igual, con consola y registro (-v)
#   LEEME.txt
#   bin/                          Python, DLL de GTK y demás
#   lib/python3.X/                biblioteca de Python y paquetes
#   lib/girepository-1.0/         typelibs de GObject (Gtk, Gdk, Pango...)
#   lib/gdk-pixbuf-2.0/           cargadores de imágenes
#   share/                        íconos, esquemas de GSettings, traducciones
#   etc/                          certificados, fontconfig, ajustes de GTK
#   emesene/                      el programa

set -euo pipefail

PREFIX="${MINGW_PREFIX:-/ucrt64}"
ROOT="$(pwd)"
PYVER="$(python -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
APPVER="$(python -c 'import re; print(re.search(r"EMESENE_VERSION\s*=\s*\"([^\"]+)\"", open("emesene/Info.py").read()).group(1))')"
NAME="ChacMoolTL-${APPVER}-windows"
OUT="$ROOT/dist/$NAME"

echo "== Python $PYVER, Chac Mool TL $APPVER -> $OUT"
rm -rf "$ROOT/dist"
mkdir -p "$OUT"/{bin,lib,share,etc}

# ---------------------------------------------------------------------------
# Python: ejecutables, biblioteca estándar y paquetes instalados

cp "$PREFIX/bin/python.exe" "$PREFIX/bin/pythonw.exe" "$OUT/bin/"
cp "$PREFIX/bin/python${PYVER}.exe" "$OUT/bin/" 2>/dev/null || true

echo "== biblioteca de Python"
mkdir -p "$OUT/lib/python$PYVER"
# se dejan fuera pruebas, IDLE, tkinter, pip y similares
tar -C "$PREFIX/lib/python$PYVER" \
    --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='./test' --exclude='./idlelib' --exclude='./tkinter' \
    --exclude='./turtledemo' --exclude='./ensurepip' --exclude='./lib2to3' \
    --exclude='./site-packages/pip' --exclude='./site-packages/pip-*' \
    --exclude='./site-packages/setuptools' --exclude='./site-packages/setuptools-*' \
    --exclude='./site-packages/wheel' --exclude='./site-packages/wheel-*' \
    --exclude='*/tests' \
    -cf - . | tar -C "$OUT/lib/python$PYVER" -xf -

# ---------------------------------------------------------------------------
# GTK y GObject: typelibs, cargadores de imágenes, íconos, esquemas

echo "== GTK"
cp -r "$PREFIX/lib/girepository-1.0" "$OUT/lib/"
cp -r "$PREFIX/lib/gdk-pixbuf-2.0" "$OUT/lib/"

mkdir -p "$OUT/share/glib-2.0/schemas"
cp "$PREFIX"/share/glib-2.0/schemas/*.xml "$OUT/share/glib-2.0/schemas/" 2>/dev/null || true
glib-compile-schemas "$OUT/share/glib-2.0/schemas"

mkdir -p "$OUT/share/icons"
cp -r "$PREFIX/share/icons/Adwaita" "$OUT/share/icons/"
cp -r "$PREFIX/share/icons/hicolor" "$OUT/share/icons/"
# los íconos de tamaño gigante no se usan en un mensajero
rm -rf "$OUT"/share/icons/Adwaita/{256x256,512x512,cursors}
gtk-update-icon-cache -q -f "$OUT/share/icons/Adwaita" || true
gtk-update-icon-cache -q -f "$OUT/share/icons/hicolor" || true

# traducciones de GTK y GLib (diálogos estándar en español, etc.)
for mo in "$PREFIX"/share/locale/*/LC_MESSAGES/{gtk30,gtk30-properties,glib20}.mo; do
    [ -f "$mo" ] || continue
    rel="${mo#$PREFIX/}"
    mkdir -p "$OUT/$(dirname "$rel")"
    cp "$mo" "$OUT/$rel"
done

# certificados (conexiones TLS de XMPP y Escargot) y fontconfig
mkdir -p "$OUT/etc/ssl/certs"
cert=""
certifi="$(python -c 'import certifi; print(certifi.where())' 2>/dev/null || true)"
[ -n "$certifi" ] && certifi="$(cygpath -u "$certifi")"
for candidate in "$PREFIX/etc/ssl/certs/ca-bundle.crt" "$PREFIX/etc/ssl/cert.pem" \
                 "/usr/ssl/certs/ca-bundle.crt" "$certifi"; do
    if [ -n "$candidate" ] && [ -f "$candidate" ]; then
        cert="$candidate"
        break
    fi
done
if [ -z "$cert" ]; then
    echo "ERROR: no se encontró ningún archivo de certificados" >&2
    exit 1
fi
echo "   certificados: $cert"
cp "$cert" "$OUT/etc/ssl/certs/ca-bundle.crt"
[ -d "$PREFIX/etc/fonts" ] && cp -r "$PREFIX/etc/fonts" "$OUT/etc/"

mkdir -p "$OUT/etc/gtk-3.0"
cat > "$OUT/etc/gtk-3.0/settings.ini" <<'EOF'
[Settings]
gtk-theme-name=Adwaita
gtk-icon-theme-name=Adwaita
gtk-font-name=Segoe UI 9
EOF

# ---------------------------------------------------------------------------
# DLL: se parte de Python, de todos los módulos compilados (.pyd), de los
# cargadores de imágenes y de las bibliotecas que nombran las typelibs, y
# ntldd -R agrega recursivamente sus dependencias (solo las de MSYS2).

echo "== DLL"
seeds=("$PREFIX/bin/python.exe" "$PREFIX/bin/pythonw.exe")
while IFS= read -r -d '' f; do seeds+=("$f"); done < <(
    find "$OUT/lib" \( -name '*.pyd' -o -name '*.dll' \) -print0)
for typelib in "$OUT"/lib/girepository-1.0/*.typelib; do
    for dll in $(grep -aoiE '[A-Za-z0-9_.+-]+\.dll' "$typelib" | sort -u || true); do
        [ -f "$PREFIX/bin/$dll" ] && seeds+=("$PREFIX/bin/$dll")
    done
done
# GLib necesita sus ayudantes para lanzar procesos
for helper in gspawn-win64-helper.exe gspawn-win64-helper-console.exe; do
    [ -f "$PREFIX/bin/$helper" ] && cp "$PREFIX/bin/$helper" "$OUT/bin/" && \
        seeds+=("$PREFIX/bin/$helper")
done

prefix_win="$(cygpath -w "$PREFIX/bin" | tr '[:upper:]' '[:lower:]')"
ntldd -R "${seeds[@]}" 2>/dev/null \
    | tr -d '\r' \
    | grep -oiE '=> [^(]+' | sed -e 's/^=> //' -e 's/[[:space:]]*$//' \
    | while IFS= read -r path; do
        lower="$(echo "$path" | tr '[:upper:]' '[:lower:]')"
        case "$lower" in
            "$prefix_win"\\*) cp -n "$(cygpath -u "$path")" "$OUT/bin/" ;;
        esac
      done || true
# las DLL que se pidieron directamente también
for s in "${seeds[@]}"; do
    case "$s" in "$PREFIX/bin/"*.dll) cp -n "$s" "$OUT/bin/" ;; esac
done
echo "   $(ls "$OUT"/bin/*.dll | wc -l) DLL"

# cargadores de imágenes: la caché debe apuntar a la copia portable
loaders_dir="$(ls -d "$OUT"/lib/gdk-pixbuf-2.0/*/loaders 2>/dev/null | head -n1 || true)"
if [ -n "$loaders_dir" ] && ls "$loaders_dir"/*.dll >/dev/null 2>&1; then
    cache="$(dirname "$loaders_dir")/loaders.cache"
    (cd "$OUT" && PATH="$OUT/bin:$PATH" \
        gdk-pixbuf-query-loaders "${loaders_dir#$OUT/}"/*.dll > "$cache.tmp")
    # rutas relativas a la carpeta portable (gdk-pixbuf las resuelve solo)
    sed -e "s|$(cygpath -m "$OUT")/||g" -e "s|$OUT/||g" "$cache.tmp" > "$cache"
    rm -f "$cache.tmp"
fi

# ---------------------------------------------------------------------------
# el programa

echo "== Chac Mool TL"
tar -C "$ROOT" --exclude='__pycache__' --exclude='*.pyc' --exclude='./emesene/test' \
    --exclude='*.po' --exclude='*.pot' -cf - ./emesene | tar -C "$OUT" -xf -
# de qué commit sale este paquete (lo muestra el registro al iniciar)
sha="${GITHUB_SHA:-$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo desconocido)}"
echo "${sha:0:8} $(date -u '+%Y-%m-%d %H:%M UTC')" > "$OUT/emesene/BUILD"
cp "$ROOT"/{COPYING,LICENSE,CONTRIBUTORS,README.markdown,PRIVACY.md} "$OUT/"

# precompilar Python: arranque más rápido (sin escribir en la carpeta)
# (checked-hash: válidos aunque cambie la fecha de los archivos, p. ej. al
# instalar el paquete MSIX de la Tienda, donde la carpeta es de solo lectura)
"$PREFIX/bin/python.exe" -m compileall -q -j 0 --invalidation-mode checked-hash "$OUT/emesene" \
    "$OUT/lib/python$PYVER" >/dev/null 2>&1 || true

# ---------------------------------------------------------------------------
# lanzadores

echo "== lanzador"
here="$ROOT/packaging/windows"
# la versión del .exe (Propiedades > Detalles) sale de emesene/Info.py
vercomma="$(echo "$APPVER" | sed 's/[^0-9.].*//; s/\./,/g'),0,0,0"
vercomma="$(echo "$vercomma" | cut -d, -f1-4)"
sed -e "s/@VERSION@/$APPVER/g" -e "s/@VERSION_COMMA@/$vercomma/g" \
    "$here/launcher.rc" > "$ROOT/dist/launcher.rc"
windres "$ROOT/dist/launcher.rc" -O coff -o "$ROOT/dist/launcher.res" \
    --include-dir "$here"
gcc -O2 -municode -mwindows "$here/launcher.c" "$ROOT/dist/launcher.res" \
    -o "$OUT/Chac Mool TL.exe"
rm -f "$ROOT/dist/launcher.res" "$ROOT/dist/launcher.rc"

cp "$here/consola.bat" "$OUT/Chac Mool TL (consola).bat"
cp "$here/LEEME.txt" "$OUT/LEEME.txt"
# saltos de línea de Windows para el .bat y el LEEME
sed -i 's/\r*$/\r/' "$OUT/Chac Mool TL (consola).bat" "$OUT/LEEME.txt"

# ---------------------------------------------------------------------------
# prueba rápida: Python de la carpeta portable importa GTK y el programa

echo "== prueba"
(
    cd "$OUT/emesene"
    PATH="$OUT/bin:/usr/bin" PYTHONHOME="$(cygpath -w "$OUT")" \
    GI_TYPELIB_PATH="$(cygpath -w "$OUT/lib/girepository-1.0")" \
    SSL_CERT_FILE="$(cygpath -w "$OUT/etc/ssl/certs/ca-bundle.crt")" \
    MSYS2_ENV_CONV_EXCL='*' \
    "$OUT/bin/python.exe" -c '
import sys
print("python", sys.version.split()[0], sys.prefix)
assert "msys64" not in sys.prefix.lower() or "dist" in sys.prefix.lower(), "usa el Python del sistema"
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, Pango
print("GTK", Gtk.get_major_version(), Gtk.get_minor_version())
import cairo, ssl, sqlite3, slixmpp, Crypto, requests
print("slixmpp", slixmpp.__version__, "| ssl", ssl.OPENSSL_VERSION)
'
)

# ---------------------------------------------------------------------------
echo "== zip"
(cd "$ROOT/dist" && zip -qr9 "$NAME.zip" "$NAME")
du -sh "$OUT" "$ROOT/dist/$NAME.zip"
