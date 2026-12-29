#!/usr/bin/env bash
# Arma la versión portable de Chac Mool TL para Windows (todo incluido:
# Python, Qt/PySide6, las bibliotecas de Telegram, llamadas y OMEMO, y
# ffmpeg). No hay que instalar nada: se descomprime y se abre.
#
# Se corre en Windows desde la raíz del repositorio, en el shell de MSYS2
# (de ahí salen gcc, windres y zip; en GitHub Actions, ver
# .github/workflows/windows-portable.yml), con:
#   PYTHON     el python.exe oficial (python.org / actions/setup-python) de
#              la misma versión que el «embeddable» que se descarga
#   PY_EMBED   python-3.X.Y-embed-amd64.zip ya descargado
#   FFMPEG_ZIP un .zip de ffmpeg para Windows (con bin/ffmpeg.exe)
#
# Deja la carpeta en dist/<nombre>/ y el .zip en dist/<nombre>.zip.
#
# Estructura de la carpeta:
#   Chac Mool TL.exe              lanzador (sin consola)
#   Chac Mool TL (consola).bat    igual, con consola y registro (-v)
#   LEEME.txt
#   bin/                          Python (embeddable) y ffmpeg.exe
#   lib/site-packages/            PySide6 y demás bibliotecas
#   chacmooltl/                   el programa

set -euo pipefail

ROOT="$(pwd)"
# rutas para el Python de Windows (C:\...), que no entiende las de MSYS2
win() { cygpath -w "$1"; }
: "${PYTHON:?falta PYTHON}" "${PY_EMBED:?falta PY_EMBED}" "${FFMPEG_ZIP:?falta FFMPEG_ZIP}"
PYTAG="$("$PYTHON" -c 'import sys; print("%d%d" % sys.version_info[:2])')"
APPVER="$("$PYTHON" -c 'import re; print(re.search(r"EMESENE_VERSION\s*=\s*\"([^\"]+)\"", open("chacmooltl/Info.py").read()).group(1))')"
NAME="ChacMoolTL-${APPVER}-windows"
OUT="$ROOT/dist/$NAME"

echo "== Python $PYTAG, Chac Mool TL $APPVER -> $OUT"
rm -rf "$ROOT/dist"
mkdir -p "$OUT/bin" "$OUT/lib/site-packages"

# ---------------------------------------------------------------------------
echo "== Python (embeddable)"
unzip -q "$PY_EMBED" -d "$OUT/bin"
# dónde busca Python sus módulos (rutas relativas a bin\). Con este archivo
# Python no hace caso de PYTHONPATH ni de lo instalado en el sistema.
cat > "$OUT/bin/python${PYTAG}._pth" <<EOF
python${PYTAG}.zip
.
..\\lib\\site-packages
..\\chacmooltl
EOF

echo "== bibliotecas (pip, para Windows)"
"$PYTHON" "$(win "$ROOT/packaging/vendor_libs.py")" "$(win "$OUT/lib/site-packages")" --qt --todo

echo "== ffmpeg"
tmp="$(mktemp -d)"
unzip -q "$FFMPEG_ZIP" -d "$tmp"
ffmpeg="$(find "$tmp" -iname ffmpeg.exe | head -n1)"
[ -n "$ffmpeg" ] || { echo "ERROR: no hay ffmpeg.exe en $FFMPEG_ZIP" >&2; exit 1; }
cp "$ffmpeg" "$OUT/bin/ffmpeg.exe"
lic="$(find "$tmp" -iname 'LICENSE*' | head -n1 || true)"
[ -n "$lic" ] && cp "$lic" "$OUT/bin/ffmpeg-LICENSE.txt"
rm -rf "$tmp"

# ---------------------------------------------------------------------------
echo "== Chac Mool TL"
tar -C "$ROOT" --exclude='__pycache__' --exclude='*.pyc' --exclude='./chacmooltl/test' \
    --exclude='*.po' --exclude='*.pot' -cf - ./chacmooltl | tar -C "$OUT" -xf -
# de qué commit sale este paquete (lo muestra el registro al iniciar)
sha="${GITHUB_SHA:-$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo desconocido)}"
echo "${sha:0:8} $(date -u '+%Y-%m-%d %H:%M UTC') windows" > "$OUT/chacmooltl/BUILD"
"$PYTHON" "$(win "$ROOT/packaging/write_apikeys.py")" "$(win "$OUT/chacmooltl")"
cp "$ROOT"/{COPYING,LICENSE,CONTRIBUTORS,README.markdown,PRIVACY.md} "$OUT/" 2>/dev/null || true

# precompilar: arranque más rápido sin escribir en la carpeta (checked-hash:
# válidos aunque cambie la fecha de los archivos, p. ej. en el paquete MSIX
# de la Tienda, donde la carpeta es de solo lectura)
"$PYTHON" -m compileall -q -j 0 --invalidation-mode checked-hash \
    "$(win "$OUT/chacmooltl")" "$(win "$OUT/lib/site-packages")" >/dev/null 2>&1 || true

# ---------------------------------------------------------------------------
echo "== lanzador"
here="$ROOT/packaging/windows"
# la versión del .exe (Propiedades > Detalles) sale de chacmooltl/Info.py
vercomma="$(echo "$APPVER" | sed 's/[^0-9.].*//; s/\./,/g'),0,0,0"
vercomma="$(echo "$vercomma" | cut -d, -f1-4)"
sed -e "s/@VERSION@/$APPVER/g" -e "s/@VERSION_COMMA@/$vercomma/g" \
    "$here/launcher.rc" > "$ROOT/dist/launcher.rc"
windres "$ROOT/dist/launcher.rc" -O coff -o "$ROOT/dist/launcher.res" \
    --include-dir "$here"
gcc -O2 -municode -mwindows -static "$here/launcher.c" "$ROOT/dist/launcher.res" \
    -o "$OUT/Chac Mool TL.exe"
rm -f "$ROOT/dist/launcher.res" "$ROOT/dist/launcher.rc"

cp "$here/consola.bat" "$OUT/Chac Mool TL (consola).bat"
cp "$here/LEEME.txt" "$OUT/LEEME.txt"
# saltos de línea de Windows para el .bat y el LEEME
sed -i 's/\r*$/\r/' "$OUT/Chac Mool TL (consola).bat" "$OUT/LEEME.txt"

# ---------------------------------------------------------------------------
# prueba: el Python de la carpeta (no el del sistema) carga Qt, las
# bibliotecas y el programa, y abre una ventana sin mostrarla
echo "== prueba"
(
    cd "$OUT/chacmooltl"
    PATH="$OUT/bin:/usr/bin" QT_QPA_PLATFORM=offscreen MSYS2_ENV_CONV_EXCL='*' \
    "$OUT/bin/python.exe" -c '
import sys
print("python", sys.version.split()[0], sys.prefix)
assert sys.path[0].lower().endswith("python'"$PYTAG"'.zip"), sys.path
import ntgcalls, pytgcalls, telethon, slixmpp, slixmpp_omemo, segno, numpy, requests
from PySide6.QtWidgets import QApplication, QLabel
from PySide6 import __version__ as qt
app = QApplication([])
QLabel("Chac Mool TL").show()
import shutil
assert shutil.which("ffmpeg"), "falta ffmpeg"
import Info
print("Qt", qt, "| slixmpp", slixmpp.__version__, "| Chac Mool TL", Info.EMESENE_VERSION)
'
)

# ---------------------------------------------------------------------------
echo "== zip"
(cd "$ROOT/dist" && zip -qr9 "$NAME.zip" "$NAME")
du -sh "$OUT" "$ROOT/dist/$NAME.zip"
