# Chac Mool TL

*[English below](#english)*

Chac Mool TL es un cliente de **Telegram** para escritorio (Linux y Windows)
al estilo de los mensajeros clásicos de los 2000: lista de contactos con
estados, avatares, mensajes personales y emoticonos.

Está basado en [Chac Mool Messenger](https://github.com/rdarkstar/ChacMool),
el cliente para Escargot (MSN) y XMPP, que a su vez continúa el desarrollo de
[emesene](https://github.com/emesene/emesene) (2008–2014), portado a
**Python 3** y ahora con interfaz en **Qt 6**. Se conserva todo su historial y el reconocimiento a
sus autores (ver [Créditos](#créditos--credits)); el código sigue bajo la
misma licencia GPL.

> **Estado:** en desarrollo, todavía no hay versión para usar. Ya no incluye
> el protocolo de MSN (Escargot). Se conecta a XMPP y, en pruebas, a
> Telegram.

Chac Mool TL se instala aparte de Chac Mool Messenger y no comparte con él
cuentas ni configuración: se pueden usar los dos al mismo tiempo.

## Desde el código: requisitos (Ubuntu / Debian)

```bash
sudo apt install python3 python3-requests python3-pyasn1 \
    python3-pyasn1-modules python3-slixmpp libxcb-cursor0
pip install --user --break-system-packages PySide6-Essentials
```

Opcional, para sonidos con GStreamer: `python3-gi gir1.2-gstreamer-1.0`.

Opcional, para ver animados los GIF y stickers de video de Telegram
(Telegram los manda como video): `ffmpeg`.

Opcional, para entrar a Telegram con código QR (cuando Telegram no le manda
el código a Chac Mool): `python3-qrcode` (o `pip install qrcode`).

Opcional, para cifrar las conversaciones de XMPP con OMEMO (el mismo que
usan Conversations, Gajim, Dino y Monal):

```bash
pip install --user --break-system-packages slixmpp-omemo
```

Para Telegram (en pruebas: por ahora solo conversaciones uno a uno con
texto), la biblioteca Telethon:

```bash
pip install --user --break-system-packages telethon
```

Telegram también pide que cada programa tenga su identificación
(`api_id` y `api_hash`). Se sacan en <https://my.telegram.org>, en
«API development tools», y se guardan en `~/.config/chacmooltl/telegram.ini`
(con `chmod 600`):

```ini
[api]
api_id = 1234567
api_hash = 0123456789abcdef0123456789abcdef
```

## Desde el código: descargar y abrir

```bash
git clone https://github.com/rdarkstar/chacmooltl.git
cd chacmooltl/chacmooltl
./chacmooltl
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
**Python 3** and now with a **Qt 6** interface. Its full history and credit to its authors are
kept; the code remains under the same GPL license.

> **Status:** in development, there is no usable release yet. The MSN
> (Escargot) protocol has been removed; for now it only connects to XMPP, to
> test the interface while the Telegram connection is built.

Chac Mool TL installs separately from Chac Mool Messenger and shares no
accounts or settings with it: both can be used at the same time.

To run it from source, install the packages listed above, then
`git clone https://github.com/rdarkstar/chacmooltl.git`,
`cd chacmooltl/chacmooltl` and `./chacmooltl`. Settings live in
`~/.config/chacmooltl` (on Windows, `%APPDATA%\chacmooltl`).

## Créditos / Credits

c10ud, pepeleproso, sbte, marianoguerra & rdarkstar, y todos los
colaboradores de emesene (ver `chacmooltl/CONTRIBUTORS`).

Licencia / License: GNU GPL v3 o posterior / or later.

[Política de privacidad / Privacy policy](PRIVACY.md)

## Bibliotecas incluidas / Embedded libraries

* [slixmpp](https://codeberg.org/poezio/slixmpp) 1.8.5 (solo en los paquetes .deb, Flatpak y de Windows / only in the .deb, Flatpak and Windows packages, MIT)

## Emojis

Los emojis son de [Noto Emoji](https://github.com/googlefonts/noto-emoji)
(Google, licencia Apache 2.0); las banderas de país, de
[region-flags](https://github.com/behdad/region-flags) (dominio público), y
las categorías y nombres (`:heart:`, `:thumbs-up:`...), de
[emoji-metadata](https://github.com/googlefonts/emoji-metadata) (Apache
2.0). Están en `chacmooltl/themes/emotes/default.AdiumEmoticonset` con su
licencia; se arman con `herramientas/emojis_noto.py`.

Emoji artwork: Noto Emoji by Google (Apache License 2.0); country flags from
region-flags (public domain); emoji names and categories from Google's
emoji-metadata (Apache License 2.0).
