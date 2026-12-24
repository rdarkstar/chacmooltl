#!/bin/sh
# Lanzador de Chac Mool TL dentro de Flatpak.
# vendor/ trae la versión de slixmpp con la que se probó.
APPDIR=/app/share/chacmooltl
export PYTHONPATH="$APPDIR/vendor${PYTHONPATH:+:$PYTHONPATH}"
exec python3 "$APPDIR/chacmooltl.py" "$@"
