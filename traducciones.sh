#!/bin/sh
# Actualiza las traducciones de Chac Mool.
#
#   ./traducciones.sh            busca las frases nuevas del código, las agrega
#                                a todos los idiomas y compila los .mo
#   ./traducciones.sh --compilar solo compila los .mo (después de traducir)
#   ./traducciones.sh --estado   cuántas frases tiene traducidas cada idioma
#
# Requiere gettext:  sudo apt install gettext
#
# Archivos:
#   chacmooltl/po/chacmooltl.pot                    plantilla (frases en inglés)
#   chacmooltl/po/<idioma>/LC_MESSAGES/chacmooltl.po   traducción que se edita
#   chacmooltl/po/<idioma>/LC_MESSAGES/chacmooltl.mo   compilada, la que usa el programa
set -e
cd "$(dirname "$0")/chacmooltl"

for prog in xgettext msgmerge msgfmt; do
    command -v "$prog" >/dev/null || {
        echo "Falta $prog. Instálalo con: sudo apt install gettext"; exit 1; }
done

compilar() {
    for po in po/*/LC_MESSAGES/chacmooltl.po; do
        msgfmt --check-format -o "${po%.po}.mo" "$po"
    done
    echo "Archivos .mo compilados."
}

estado() {
    for po in po/*/LC_MESSAGES/chacmooltl.po; do
        idioma=$(echo "$po" | cut -d/ -f2)
        printf '%-6s ' "$idioma"
        msgfmt --statistics -o /dev/null "$po" 2>&1
    done
}

case "$1" in
    --compilar) compilar; exit 0 ;;
    --estado) estado; exit 0 ;;
esac

# 0. el nombre y la descripción de los complementos (en su meta.json, no en
#    el código) se copian a e3/common/plugin_meta_strings.py para xgettext
python3 ../herramientas/plugin_meta_strings.py

# 1. plantilla con todas las frases marcadas con _() en el código
find . -name '*.py' -not -path './po/*' -not -path './test/*' | LC_ALL=C sort > /tmp/chacmool-archivos.txt
xgettext --language=Python --keyword=_ --from-code=UTF-8 \
    --add-comments=TRANSLATORS: --add-location=file --sort-by-file \
    --package-name="Chac Mool TL" \
    --msgid-bugs-address="https://github.com/rdarkstar/chacmooltl/issues" \
    -f /tmp/chacmool-archivos.txt -o po/chacmooltl.pot
rm -f /tmp/chacmool-archivos.txt
echo "Plantilla: $(( $(grep -c "^msgid " po/chacmooltl.pot) - 1 )) frases."

# 2. agregar las frases nuevas a cada idioma (las que ya no existen se quitan)
for po in po/*/LC_MESSAGES/chacmooltl.po; do
    msgmerge --quiet --update --backup=none --no-fuzzy-matching \
        --add-location=file --sort-by-file "$po" po/chacmooltl.pot
    msgattrib --no-obsolete --add-location=file --sort-by-file -o "$po" "$po"
done

# 3. compilar
compilar
