#!/bin/sh
# Lanzador de Chac Mool TL dentro de Flatpak.
# vendor/ trae las bibliotecas de Python, incluido PySide6 con su propio Qt;
# que no se mezcle con los complementos de Qt del entorno de KDE.
APPDIR=/app/share/chacmooltl
unset QT_PLUGIN_PATH QML2_IMPORT_PATH
export PYTHONPATH="$APPDIR/vendor${PYTHONPATH:+:$PYTHONPATH}"
exec python3 "$APPDIR/chacmooltl.py" "$@"
