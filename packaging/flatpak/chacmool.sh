#!/bin/sh
# Lanzador de Chac Mool Messenger dentro de Flatpak.
# vendor/ trae la versión de slixmpp con la que se probó.
APPDIR=/app/share/chacmool
export PYTHONPATH="$APPDIR/vendor${PYTHONPATH:+:$PYTHONPATH}"
exec python3 "$APPDIR/emesene.py" "$@"
