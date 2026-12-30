# Traducciones de Chac Mool

Chac Mool está escrito en inglés por dentro y se traduce con *gettext*.
Si una frase no está traducida a tu idioma, se muestra en inglés.

## Idiomas

Chac Mool TL mantiene estos idiomas (código entre paréntesis):

alemán (`de`), árabe (`ar`), catalán (`ca`), chino simplificado (`zh_CN`),
chino tradicional (`zh_TW`), coreano (`ko`), español (`es`), francés (`fr`),
griego (`el`), hebreo (`he`), hindi (`hi`), inglés (el original, sin
archivo), italiano (`it`), japonés (`ja`), neerlandés (`nl`), persa (`fa`),
polaco (`pl`), portugués de Brasil (`pt_BR`), rumano (`ro`), ruso (`ru`),
turco (`tr`) y ucraniano (`uk`).

Las variantes sin archivo propio usan la más cercana: el portugués de
Portugal usa `pt_BR`; el chino de Hong Kong y Macao, `zh_TW`; el de Singapur,
`zh_CN` (ver `LANGUAGE_ALIASES` en `chacmooltl/Language.py`). Cualquier otro
idioma muestra el programa en inglés.

Para agregar un idioma nuevo: crea su carpeta en `chacmooltl/po/` con un
`chacmooltl.po` hecho a partir de la plantilla, agrégalo a `LANGUAGES_DICT`
en `chacmooltl/Language.py` (con su nombre en ese idioma) y a esta lista.

## Complementos

El nombre y la descripción de cada complemento están en su
`chacmooltl/plugins/<complemento>/meta.json` (campos `title` y
`description`, en inglés). `./traducciones.sh` los copia a
`chacmooltl/e3/common/plugin_meta_strings.py` para que entren a la
plantilla y se traducen como cualquier otra frase; ese archivo se genera
solo y no se edita a mano.

## Archivos

| Archivo | Qué es |
|---|---|
| `chacmooltl/po/chacmooltl.pot` | Plantilla: todas las frases del programa, en inglés |
| `chacmooltl/po/<idioma>/LC_MESSAGES/chacmooltl.po` | La traducción de un idioma (este es el que se edita) |
| `chacmooltl/po/<idioma>/LC_MESSAGES/chacmooltl.mo` | La misma traducción compilada; es la que usa el programa |

Los `.po` y la plantilla no entran en el `.deb` ni en el portable de Windows:
solo hacen falta los `.mo`.

## Traducir desde el navegador (Weblate)

La forma más fácil de ayudar es en Weblate: eliges tu idioma y traduces frase
por frase, sin instalar nada. Los cambios llegan al repositorio como
*pull request*.

## Para quien programa

Las frases de la interfaz se escriben **en inglés** y dentro de `_()`:

```python
label = QLabel(_('Show a Send button'))
```

Con datos variables, usa `%s` y deja la frase completa dentro de `_()`:

```python
_('Searching rooms on %s...') % server
```

Después de agregar o cambiar frases, en la carpeta del repositorio:

```bash
sudo apt install gettext        # solo la primera vez
./traducciones.sh               # agrega las frases nuevas a todos los idiomas y compila
```

Luego traduce las frases nuevas en `chacmooltl/po/es/LC_MESSAGES/chacmooltl.po`
(cualquier editor de texto sirve, o Poedit) y compila:

```bash
./traducciones.sh --compilar
./traducciones.sh --estado      # cuántas frases tiene cada idioma
```

Haz *commit* de los `.po`, los `.mo` y la plantilla.
