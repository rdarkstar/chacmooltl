# Chac Mool TL

*[English below](#english)*

Chac Mool TL es un cliente de **Telegram** para escritorio (Linux y Windows)
al estilo de los mensajeros clásicos de los 2000: lista de contactos con
estados, avatares, mensajes personales y emoticonos.

Está basado en [Chac Mool Messenger](https://github.com/rdarkstar/ChacMool),
el cliente para Escargot (MSN) y XMPP, que a su vez continúa el desarrollo de
[emesene](https://github.com/emesene/emesene) (2008–2014), portado a
**Python 3** y **GTK3**. Se conserva todo su historial y el reconocimiento a
sus autores (ver [Créditos](#créditos--credits)); el código sigue bajo la
misma licencia GPL.

> **Estado:** en desarrollo, todavía no hay versión para usar. Por ahora el
> código es el de Chac Mool Messenger con nombre e identidades propias; la
> conexión con Telegram es el siguiente paso.

Chac Mool TL se instala aparte de Chac Mool Messenger y no comparte con él
cuentas ni configuración: se pueden usar los dos al mismo tiempo.

## Desde el código: requisitos (Ubuntu / Debian)

```bash
sudo apt install python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 \
    python3-requests python3-pyasn1 python3-pyasn1-modules python3-pycryptodome
```

## Desde el código: descargar y abrir

```bash
git clone https://github.com/rdarkstar/chacmooltl.git
cd chacmooltl/emesene
./emesene
```

La configuración se guarda en `~/.config/chacmooltl` (en Windows,
`%APPDATA%\chacmooltl`).

## English

Chac Mool TL is a desktop **Telegram** client (Linux and Windows) in the style
of the classic messengers of the 2000s: contact list with statuses, avatars,
personal messages and emoticons.

It is based on [Chac Mool Messenger](https://github.com/rdarkstar/ChacMool),
the Escargot (MSN) and XMPP client, which in turn continues the development
of [emesene](https://github.com/emesene/emesene) (2008–2014), ported to
**Python 3** and **GTK3**. Its full history and credit to its authors are
kept; the code remains under the same GPL license.

> **Status:** in development, there is no usable release yet. For now the
> code is Chac Mool Messenger's with its own name and identities; connecting
> to Telegram is the next step.

Chac Mool TL installs separately from Chac Mool Messenger and shares no
accounts or settings with it: both can be used at the same time.

To run it from source, install the packages listed above, then
`git clone https://github.com/rdarkstar/chacmooltl.git`,
`cd chacmooltl/emesene` and `./emesene`. Settings live in
`~/.config/chacmooltl` (on Windows, `%APPDATA%\chacmooltl`).

## Créditos / Credits

c10ud, pepeleproso, sbte, marianoguerra & rdarkstar, y todos los
colaboradores de emesene (ver `emesene/CONTRIBUTORS`).

Licencia / License: GNU GPL v3 o posterior / or later.

[Política de privacidad / Privacy policy](PRIVACY.md)

## Bibliotecas incluidas / Embedded libraries

* [papyon](https://github.com/emesene/papyon) (MSN, portada a Python 3 / ported to Python 3)
* [pygtkcompat](https://gitlab.gnome.org/GNOME/pygobject) (copia local / local copy, LGPL)
* [slixmpp](https://codeberg.org/poezio/slixmpp) 1.8.5 (solo en los paquetes .deb, Flatpak y de Windows / only in the .deb, Flatpak and Windows packages, MIT)
