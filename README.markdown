# Chac Mool TL

*[English below](#english)*

Chac Mool TL es un cliente de **Telegram** para escritorio (Linux y Windows)
al estilo de los mensajeros clásicos de los 2000: lista de contactos con
estados, avatares y mensajes personales, y conversaciones en ventanas con
pestañas. También se conecta a **XMPP** (Jabber).

Está basado en [Chac Mool Messenger](https://github.com/rdarkstar/ChacMool),
el cliente para Escargot (MSN) y XMPP, que a su vez continúa el desarrollo de
[emesene](https://github.com/emesene/emesene) (2008–2014), portado a
**Python 3** y con interfaz en **Qt 6**. Se conserva todo su historial y el
reconocimiento a sus autores (ver [Créditos](#créditos--credits)); el código
sigue bajo la misma licencia GPL.

> **Estado:** en desarrollo (versión 0.16.1). Ya hay paquetes para Windows,
> Flatpak y Debian/Ubuntu (ver [Instalar](#instalar)), todavía en pruebas.
> Ya no incluye el protocolo de MSN (Escargot).

Chac Mool TL se instala aparte de Chac Mool Messenger y no comparte con él
cuentas ni configuración: se pueden usar los dos al mismo tiempo.

## Qué hace

**Telegram**

* Inicio de sesión con número de teléfono y código, verificación en dos
  pasos, o código QR desde la app del celular.
* Lista de contactos con estado (en línea o «últ. vez…»), foto, nombre y
  biografía como mensaje personal; agregar contactos (por teléfono o
  @usuario) y quitarlos.
* Estados Disponible e Invisible (los únicos que entiende Telegram); el
  nombre y la biografía propios se cambian desde Chac Mool.
* Conversaciones uno a uno con historial, «escribiendo…» y palomitas de
  enviado y leído.
* Grupos, supergrupos y canales con su lista de participantes, mensajes
  anteriores y **temas** (los grupos con subtemas).
* Los mensajes que llegan se ven con su formato: **negrita**, *cursiva*,
  subrayado, tachado, `monoespaciado`, citas, enlaces con texto y spoilers
  (tapados hasta darles clic).
* **Mandar con formato:** el botón **B** de la conversación (o Ctrl+B,
  Ctrl+I, Ctrl+U, Ctrl+Shift+X tachado, Ctrl+Shift+M monoespaciado,
  Ctrl+Shift+P spoiler, Ctrl+Shift+. cita, Ctrl+Shift+N quitar) da formato
  al texto elegido en el cuadro de escribir.
* **Nuevo grupo** (Acciones → Nuevo grupo…): nombre, foto y miembros, como
  en la app de Telegram.
* Fotos, stickers, GIF animados y archivos: verlos, bajarlos y mandarlos.
* Responder, reenviar y **eliminar** mensajes (para mí o para todos), uno o
  varios.
* **Reacciones** con emojis: verlas y ponerlas.
* «Mensajes guardados».
* Información del contacto con teléfono (si lo comparte) y última vez que
  se conectó.
* **Llamadas de voz y videollamadas** uno a uno: llamar, contestar o
  rechazar (con timbre), silenciar el micrófono, colgar y ver el video del
  otro, con tu cámara en pequeño. Necesita py-tgcalls (ver «Opcionales»).
* **Videochats de grupo:** unirse (o iniciarlo, si eres administrador),
  ver a los participantes con su video, silenciarse, prender la cámara,
  salir o terminarlo para todos. Los grupos avisan cuando hay uno en curso.

**XMPP**

* Conversaciones y salas (MUC), con cifrado **OMEMO** (el mismo de
  Conversations, Gajim, Dino y Monal), también en salas y en archivos.
* Envío de archivos por subida HTTP, con barra de avance.

**Para todos**

* Conversaciones con burbujas redondeadas, como en Telegram.
* **Emojis** (Noto Emoji) por categorías, con recientes y búsqueda. Las
  caritas de siempre (`:)`, `;)`, `:D`, `<3`…) y los nombres como
  `:heart:` se mandan como emoji.
* Búsqueda de GIF (GIPHY o KLIPY) y vistas previas de enlaces.
* Editor visual de cómo se ve la lista de contactos (Preferencias → Ventana
  principal): qué dato va en cada renglón, con qué estilo y color, y una
  vista previa.
* Apariencia **Luna** (Preferencias → Tema y apariencia): ventanas beige,
  selección azul y botones redondeados, como los mensajeros clásicos;
  **Luna M**, igual pero con el azul claro del Messenger original en tu
  foto y nombre y en la ventana de conversación, mensajes sobre blanco y
  burbujas azul marino (las tuyas) y beige (las del otro); o la del
  sistema.
  Ahí mismo se puede elegir el color de **tus burbujas** y de **las que
  recibes**.
* Temas de imagen y de sonido, notificaciones, estado automático cuando no
  usas el equipo (Ausente o Inactivo en XMPP; Inactivo en Telegram, que
  muestra «últ. vez»), historial guardado en el equipo y complementos.

## Versiones

El número de versión sube así: un cambio importante (algo nuevo que se
nota) aumenta el número después del primer punto (0.**11**.0); un arreglo o
cambio pequeño, el que va después del segundo punto (0.11.**1**).

* **0.16.1** — Los nombres de los estados (Disponible, Ocupado, Ausente…)
  salían en el idioma del sistema y no en el elegido en Preferencias.
* **0.16.0** — Árabe, hebreo y persa: las ventanas van de derecha a
  izquierda (menús, Preferencias, lista de contactos con la foto a la
  derecha, conversación con tus mensajes a la izquierda). Cada mensaje
  y cada nombre se muestran en la dirección de su propio texto, en
  cualquier idioma: uno en hebreo se lee bien aunque el programa esté en
  español, y al revés.
* **0.15.0** — Preferencias: página nueva «Voz y videollamadas» para elegir
  micrófono, altavoces y cámara («Primero disponible» o uno de los
  conectados). Se aplica en la siguiente llamada; si el elegido no está
  conectado, se usa el primero disponible.
* **0.14.2** — Conversación: arriba, el nombre del contacto va dos puntos
  más grande y en negrita; su estado (en línea, últ. vez…) junto, en
  letra normal.
* **0.14.1** — Conversación: los botones de llamada, videollamada y
  enviar archivo usan los emojis a color (📞 📹 📎) en lugar de los
  íconos «simbólicos» del sistema, que se veían grises como si
  estuvieran desactivados.
* **0.14.0** — Telegram: los mensajes de voz (y audios) se oyen en la
  misma conversación con el botón «▶ Reproducir» (y «■ Detener»), sin
  abrir otro programa. En Linux suenan con ffmpeg por PulseAudio/PipeWire
  (o pw-play/paplay); en Windows, con ffmpeg y el sonido de Windows.
* **0.13.8** — Preferencias: íconos más grandes (los del tema del sistema
  cuando los hay) con el nombre debajo, como en KeePassXC; los nombres
  largos de otros idiomas pasan a dos renglones. «General» corregido en
  alemán, hebreo y portugués.
* **0.13.7** — Se quita el complemento «Historial de estados»: con
  Telegram los cambios de estado son tan frecuentes que solo llenaba la
  lista; el historial de cada contacto sigue en Ver información.
* **0.13.6** — Se quita la página «Extensiones» de Preferencias: volvía a
  aparecer al activar el complemento «Historial de estados», y ese
  complemento ya se activa o desactiva desde «Complementos».
* **0.13.5** — El nombre y la descripción de los complementos (Opciones >
  Complementos) también se traducen, en los 21 idiomas.
* **0.13.4** — Los 21 idiomas, completos: italiano, neerlandés, chino
  simplificado y tradicional, catalán, japonés, polaco, coreano, rumano y
  griego (las frases nuevas, traducidas automáticamente por Claude; falta
  que las revise alguien nativo).
* **0.13.3** — Traducciones completas al ruso, portugués de Brasil, árabe,
  ucraniano, turco, alemán y francés (las frases nuevas, traducidas
  automáticamente por Claude; falta que las revise alguien nativo).
* **0.13.2** — Traducción completa al hindi (automática, hecha por Claude;
  falta que la revise alguien nativo).
* **0.13.1** — Traducción completa al hebreo y al persa (traducción
  automática hecha por Claude; falta que la revise alguien nativo).
* **0.13.0** — Traducciones: se quedan 21 idiomas (de 73 heredados de
  emesene, muchos casi vacíos) y se agregan hindi y persa para traducir.
  El portugués de Portugal usa el de Brasil, y el chino de Hong Kong el
  tradicional. Ver `TRADUCCIONES.md`.
* **0.12.7** — En Telegram, Acciones > Contacto ya no repite «Agregar»
  (está Acciones > Agregar contacto...).
* **0.12.6** — En Telegram, la información de un contacto ya no muestra la
  pestaña «Historial de mensajes» (está «Historial de conversaciones»).
* **0.12.5** — En Telegram, «Copiar información de contacto» ofrece «ID»
  en lugar de «Dirección de correo» y ya no muestra «Mensaje personal».
* **0.12.4** — Tu reacción se ve en cuanto la pones, sin cerrar y abrir
  la conversación; los GIF que mandaste (enlaces de KLIPY o GIPHY) ya no
  desaparecen cuando Telegram les agrega su vista previa.
* **0.12.3** — Si se corta la conexión justo al reaccionar, ya no sale
  «No se pudo reaccionar» cuando la reacción sí se puso: se muestra.
* **0.12.2** — Si alguien vuelve a poner una foto que ya había tenido, se
  muestra; el registro dice qué pasa con la foto de cada contacto.
* **0.12.1** — Avatares de quienes solo dejan ver su foto a sus
  contactos: ahora se muestra su foto pública o la que les pusiste desde el
  celular (se revisa una vez al día).
* **0.12.0** — Paquetes con todo incluido para Windows (portátil, con
  Python, Qt y ffmpeg), Flatpak (entorno de KDE, con ffmpeg) y `.deb` para
  Debian 12, 13 y testing y Ubuntu 24.04 y 26.04 (PC y ARM de 64 bits): ya
  no piden GTK, y cada uno se prueba al armarse.
* **0.11.4** — Limpieza: se quitaron 56 funciones y clases heredadas que
  nadie usaba (y el módulo XmlParser), con sus imports.
* **0.11.3** — Las conversaciones abiertas mucho tiempo ya no crecen sin
  fin en memoria (se guardan los últimos 400 mensajes y sus imágenes, más
  los anteriores que pidas).
* **0.11.2** — Las pruebas heredadas de emesene (historial, búfer de
  mensajes, cachés), reescritas para el código actual: ya pasan todas.
* **0.11.1** — Pruebas automáticas del formato de Telegram.
* **0.11.0** (28 de diciembre de 2026) — Llamadas de voz y videollamadas,
  con tu cámara en pequeño; videochats de grupo; Nuevo grupo; formato al
  recibir y al mandar (negrita, cursiva, subrayado, tachado,
  monoespaciado, spoiler, cita); apariencias Luna y Luna M; colores de
  burbujas a elegir; estado Inactivo en Telegram; el ícono junto al reloj
  en Preferencias → General.
* **0.1.0** (24 de diciembre de 2026) — Primera versión de Chac Mool TL: Qt 6,
  Telegram y XMPP, a partir de Chac Mool Messenger.


## Instalar

Los paquetes están en [Lanzamientos](https://github.com/rdarkstar/chacmooltl/releases)
y traen todo lo necesario (llamadas, cifrado OMEMO, GIF animados):

* **Windows:** el `.zip`; se descomprime donde sea y se abre
  `Chac Mool TL.exe`. No hay que instalar nada.
* **Linux, cualquier distribución:** el Flatpak, desde
  <https://rdarkstar.github.io/chacmooltl/> (se actualiza solo).
* **Debian, Ubuntu, Linux Mint, Raspberry Pi OS:** el `.deb` de tu sistema
  (`~ubuntu24.04`, `~ubuntu26.04`, `~deb12`, `~deb13`, `~debforky` para
  testing; `amd64` en PC, `arm64` en Raspberry Pi 4/5), con
  `sudo apt install ./archivo.deb`. Usa lo que ya trae el sistema (Python,
  numpy, ffmpeg, y Qt si la distribución tiene PySide6) y lleva dentro lo
  que no (Telethon, llamadas, OMEMO, y Qt en Debian 12 y Ubuntu 24.04).

Para armarlos: `packaging/linux/build_deb.sh` (en la distribución de
destino), `packaging/flatpak/construir.sh` y
`packaging/windows/build_portable.sh`; en GitHub los arman los workflows de
`.github/workflows` al subir una etiqueta `v*`. Si el repositorio tiene los
secretos `TELEGRAM_API_ID` y `TELEGRAM_API_HASH`, los paquetes llevan la
identificación del programa ante Telegram; si no, cada quien pone la suya
en `telegram.ini` (ver abajo).

## Desde el código: requisitos (Ubuntu / Debian)

```bash
sudo apt install python3 python3-requests python3-pyasn1 \
    python3-pyasn1-modules python3-slixmpp libxcb-cursor0
pip install --user --break-system-packages PySide6-Essentials
```

Para Telegram, la biblioteca Telethon. Instálala con pip: la versión de
los repositorios de Ubuntu y Debian es vieja y Telegram puede negarse a
mandarle el código de inicio de sesión.

```bash
pip install --user --break-system-packages -U telethon
```

Opcionales:

* Sonidos con GStreamer: `python3-gi gir1.2-gstreamer-1.0`.
* GIF y stickers de video de Telegram animados (Telegram los manda como
  video): `ffmpeg`.
* Entrar a Telegram con código QR: `python3-qrcode` (o
  `pip install qrcode`).
* Cifrado OMEMO en XMPP:
  `pip install --user --break-system-packages slixmpp-omemo`.
* Llamadas de Telegram:
  `pip install --user --break-system-packages py-tgcalls numpy` y `ffmpeg`
  (el micrófono se lee con ffmpeg; numpy hace que el video se vea a
  color). Sin py-tgcalls no aparecen los botones de llamar.

Telegram también pide que cada programa tenga su identificación
(`api_id` y `api_hash`). Desde el código, se sacan en
<https://my.telegram.org>, en «API development tools», y se guardan en
`~/.config/chacmooltl/telegram.ini` (con `chmod 600`; no los compartas ni
los subas a ningún repositorio):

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
of the classic messengers of the 2000s: contact list with statuses, avatars
and personal messages, and tabbed conversation windows. It also connects to
**XMPP** (Jabber).

It is based on [Chac Mool Messenger](https://github.com/rdarkstar/ChacMool),
the Escargot (MSN) and XMPP client, which in turn continues the development
of [emesene](https://github.com/emesene/emesene) (2008–2014), ported to
**Python 3** with a **Qt 6** interface. Its full history and credit to its
authors are kept; the code remains under the same GPL license.

> **Status:** in development (version 0.16.1). There are packages for
> Windows, Flatpak and Debian/Ubuntu on the
> [Releases](https://github.com/rdarkstar/chacmooltl/releases) page, still
> being tested. The MSN (Escargot) protocol has been removed.

Chac Mool TL installs separately from Chac Mool Messenger and shares no
accounts or settings with it: both can be used at the same time.

**Telegram:** login with phone and code, two-step verification or QR code;
contacts with status, last seen, photo and bio; adding and removing
contacts; Available and Invisible statuses; one-to-one chats with history,
typing notifications and sent/read checkmarks; groups, supergroups and
channels with participants, older messages and forum topics; creating
new groups (name, photo and members); photos,
stickers, animated GIFs and files; reply, forward and delete messages (for
me or for everyone); emoji reactions; Saved Messages; contact information
with phone and last seen; formatted messages, received and sent (bold,
italic, underline, strikethrough, monospace, spoiler and quote, with the
**B** button or the usual shortcuts); one-to-one voice and video calls and
group video chats (optional: needs `py-tgcalls`, `numpy` and `ffmpeg`).

**XMPP:** chats and group chats (MUC) with OMEMO encryption (also in group
chats and files), and HTTP file upload.

**For both:** rounded chat bubbles, Noto emoji picker with categories,
recents and search (classic smileys and `:names:` are sent as emoji), GIF
search (GIPHY or KLIPY), link previews, a visual editor for the contact list layout,
the **Luna** and **Luna M** appearances (classic messenger colors) with
your own bubble colors, image and sound themes, notifications, local
history and plugins.

**Install:** on Windows, unzip the `.zip` and open `Chac Mool TL.exe`; on any
Linux, use the Flatpak from <https://rdarkstar.github.io/chacmooltl/>; on
Debian, Ubuntu, Mint or Raspberry Pi OS, the `.deb` for your system
(`sudo apt install ./file.deb`). All of them include everything needed.

To run it from source, install the packages listed above (install Telethon
with pip: the distribution package is too old for Telegram's login), put
your own `api_id` and `api_hash` from <https://my.telegram.org> in
`~/.config/chacmooltl/telegram.ini`, then
`git clone https://github.com/rdarkstar/chacmooltl.git`,
`cd chacmooltl/chacmooltl` and `./chacmooltl`. Settings live in
`~/.config/chacmooltl` (on Windows, `%APPDATA%\chacmooltl`).

## Créditos / Credits

c10ud, pepeleproso, sbte, marianoguerra & rdarkstar, y todos los
colaboradores de emesene (ver `chacmooltl/CONTRIBUTORS`).

Licencia / License: GNU GPL v3 o posterior / or later.

[Política de privacidad / Privacy policy](PRIVACY.md)

## Bibliotecas incluidas / Embedded libraries

Solo en los paquetes / only in the packages (.deb, Flatpak, Windows):

* [slixmpp](https://codeberg.org/poezio/slixmpp) 1.8.5 (MIT)
* [Telethon](https://github.com/LonamiWebs/Telethon) (MIT)
* [py-tgcalls](https://github.com/pytgcalls/pytgcalls) y / and
  [NTgCalls](https://github.com/pytgcalls/ntgcalls) (LGPL 3)
* [python-omemo](https://github.com/Syndace/python-omemo) y sus
  bibliotecas / and its libraries (MIT)
* [segno](https://github.com/heuer/segno) (BSD)
* [PySide6 / Qt 6](https://www.qt.io/qt-for-python) (LGPL 3; en Windows y
  donde la distribución no lo trae / on Windows and where the distribution
  lacks it)
* [FFmpeg](https://ffmpeg.org) (LGPL 2.1; Windows y Flatpak / Windows and
  Flatpak)
* Python (PSF; Windows), numpy y requests (Windows y Flatpak / Windows and
  Flatpak)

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
