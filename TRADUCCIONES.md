# Traducciones de Chac Mool

Chac Mool está escrito en inglés por dentro y se traduce con *gettext*.
Si una frase no está traducida a tu idioma, se muestra en inglés.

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
label = Gtk.Label(label=_('Show a Send button'))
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
