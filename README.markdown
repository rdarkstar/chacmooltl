# Chac Mool Messenger

*[English below](#english)*

[![Estado de la traducción](https://hosted.weblate.org/widget/chac-mool-messenger/svg-badge.svg)](https://hosted.weblate.org/engage/chac-mool-messenger/)

Chac Mool Messenger es un cliente de mensajería instantánea al estilo de MSN
Messenger para Linux y Windows. Se conecta al servidor [Escargot](https://escargot.chat),
que mantiene viva la red de MSN, y a cualquier servidor XMPP (Jabber). Es un fork de
[emesene](https://github.com/emesene/emesene), portado a **Python 3** y **GTK3**.

Chac Mool continúa el desarrollo de emesene (2008–2014), el cliente libre de
MSN creado por Mariano Guerra y una gran comunidad de colaboradores. Se
conserva todo su historial y el reconocimiento a sus autores (ver
[Créditos](#créditos--credits)); el código sigue bajo la misma licencia GPL.

> **Estado:** versión 3.0.5. Funcionan el inicio de sesión, la lista de
> contactos, los mensajes, los avatares, la configuración, las salas de chat
> de XMPP, el historial de conversaciones y el envío de GIF. Puede haber
> errores.

## Descargar para Windows

Descarga `ChacMool-<versión>-windows.zip` de la
[página de lanzamientos](https://github.com/rdarkstar/ChacMool/releases/latest),
descomprímelo donde quieras y abre `Chac Mool.exe`. No necesita instalarse.

El `.zip` no está firmado digitalmente, así que Windows puede mostrar
"Windows protegió su PC" (SmartScreen): elige "Más información" y luego
"Ejecutar de todas formas". Ver también la
[política de privacidad](PRIVACY.md).

## Instalar en Linux (Debian, Ubuntu, Mint, Raspberry Pi OS)

Descarga `chacmool_<versión>_all.deb` de la
[página de lanzamientos](https://github.com/rdarkstar/ChacMool/releases/latest)
e instálalo (apt instala también lo que falte):

```bash
sudo apt install ./chacmool_*_all.deb
```

Queda en el menú de aplicaciones como **Chac Mool Messenger**, o se abre
con el comando `chacmool`. Para quitarlo: `sudo apt remove chacmool`.

## Instalar en Linux con Flatpak (cualquier distribución)

Desde el [repositorio Flatpak de Chac Mool](https://rdarkstar.github.io/ChacMool/),
con un clic en **Instalar con Flatpak**, o desde la terminal:

```bash
flatpak install --user https://rdarkstar.github.io/ChacMool/chacmool.flatpakref
```

Así instalado, las versiones nuevas llegan con `flatpak update` o desde tu
tienda de software (GNOME Software, Discover). Necesita Flatpak y el
repositorio de [Flathub](https://flathub.org/setup), de donde sale el entorno
de GNOME.

## Desde el código: requisitos (Ubuntu / Debian)

```bash
sudo apt install git python3 python3-gi python3-gi-cairo python3-dbus \
    python3-pycryptodome python3-requests python3-slixmpp \
    gir1.2-gtk-3.0 gir1.2-notify-0.7 gir1.2-gstreamer-1.0
```

Opcional, para ver las conversaciones con temas de Adium (burbujas,
avatares): `sudo apt install gir1.2-webkit2-4.1` y luego activarlo en
Preferencias → Temas → Tema de Adium.

## Desde el código: descargar y abrir

```bash
git clone https://github.com/rdarkstar/ChacMool.git
cd ChacMool/emesene
./emesene
```

No hace falta compilar nada: es Python, se abre directamente.

## Cuenta

Necesitas una cuenta de Escargot. Puedes crearla en
[escargot.chat](https://escargot.chat). En la ventana de inicio de sesión deja
el servicio MSN (viene elegido de fábrica) y escribe tu correo y contraseña de
Escargot.

También puedes usar una cuenta **XMPP (Jabber)** de cualquier servidor, por
ejemplo jabberes.org: elige el servicio *jabber* y escribe tu dirección
completa (`usuario@servidor`). El programa encuentra solo el servidor.

Con XMPP también puedes entrar a **salas de chat** desde el menú
*Entrar a un chat de grupo…*: escribe la dirección de la sala o búscala con
*Buscar salas…*. La ventana de la sala muestra quién está; con doble clic
en alguien abres un chat privado.

## Traducciones

Las traducciones se hacen en [Weblate](https://hosted.weblate.org/engage/chac-mool-messenger/):
eliges tu idioma y traduces desde el navegador, sin instalar nada. Si el
programa no está completo en tu idioma, ¡ayúdanos!

[![Estado de la traducción](https://hosted.weblate.org/widget/chac-mool-messenger/multi-auto.svg)](https://hosted.weblate.org/engage/chac-mool-messenger/)

Para quien programa: [TRADUCCIONES.md](TRADUCCIONES.md).

## Versión anterior

La versión original en Python 2 (GTK2) se conserva en la etiqueta
[`v2-python2`](https://github.com/rdarkstar/ChacMool/tree/v2-python2).

---

## English

Chac Mool Messenger is an MSN Messenger–style instant messaging client for
Linux and Windows. It connects to the [Escargot](https://escargot.chat) server, which keeps
the MSN network alive, and to any XMPP (Jabber) server. It is a fork of
[emesene](https://github.com/emesene/emesene), ported to **Python 3** and
**GTK3**.

Chac Mool continues the development of emesene (2008–2014), the free MSN
client created by Mariano Guerra and a large community of contributors. Its
full history and credit to its authors are preserved (see
[Credits](#créditos--credits)); the code remains under the same GPL license.

> **Status:** version 3.0.5. Login, contact list, messages, avatars, settings,
> XMPP group chats, conversation history and GIFs work. Expect bugs.

### Download for Windows

Download `ChacMool-<version>-windows.zip` from the
[Releases page](https://github.com/rdarkstar/ChacMool/releases/latest), unzip
it anywhere and open `Chac Mool.exe`. No installation needed.

The `.zip` is not digitally signed, so Windows may show "Windows protected
your PC" (SmartScreen): choose "More info" and then "Run anyway". See also
the [privacy policy](PRIVACY.md).

### Install on Linux (Debian, Ubuntu, Mint, Raspberry Pi OS)

Download `chacmool_<version>_all.deb` from the
[Releases page](https://github.com/rdarkstar/ChacMool/releases/latest) and
install it (apt also installs whatever is missing):

```bash
sudo apt install ./chacmool_*_all.deb
```

It appears in the applications menu as **Chac Mool Messenger**, or run
`chacmool`. To remove it: `sudo apt remove chacmool`.

### Install on Linux with Flatpak (any distribution)

From the [Chac Mool Flatpak repository](https://rdarkstar.github.io/ChacMool/)
with one click on **Instalar con Flatpak**, or from a terminal:

```bash
flatpak install --user https://rdarkstar.github.io/ChacMool/chacmool.flatpakref
```

Installed this way, new versions arrive with `flatpak update` or through your
software center (GNOME Software, Discover). It needs Flatpak and the
[Flathub](https://flathub.org/setup) repository, which provides the GNOME
runtime.

### From source: requirements (Ubuntu / Debian)

```bash
sudo apt install git python3 python3-gi python3-gi-cairo python3-dbus \
    python3-pycryptodome python3-requests python3-slixmpp \
    gir1.2-gtk-3.0 gir1.2-notify-0.7 gir1.2-gstreamer-1.0
```

Optional, to show conversations with Adium message styles (bubbles,
avatars): `sudo apt install gir1.2-webkit2-4.1`, then enable it in
Preferences → Themes → Adium theme.

### From source: download and run

```bash
git clone https://github.com/rdarkstar/ChacMool.git
cd ChacMool/emesene
./emesene
```

There is nothing to compile: it is Python and runs directly.

### Account

You need an Escargot account; you can create one at
[escargot.chat](https://escargot.chat). In the login window keep the MSN
service (selected by default) and enter your Escargot email and password.

You can also use an **XMPP (Jabber)** account from any server, e.g.
jabberes.org: choose the *jabber* service and enter your full address
(`user@server`). The program finds the server on its own.

With XMPP you can also join **group chats** from the *Join group chat…* menu:
type the room address or find it with *Discover rooms…*. The room window
shows who is there; double-click someone to open a private chat.

### Translations

Chac Mool is translated on [Weblate](https://hosted.weblate.org/engage/chac-mool-messenger/):
pick your language and translate in your browser, nothing to install. If the
program is not complete in your language, please help!

### Previous version

The original Python 2 (GTK2) version is kept in the
[`v2-python2`](https://github.com/rdarkstar/ChacMool/tree/v2-python2) tag.

---

## Créditos / Credits

c10ud, pepeleproso, sbte, marianoguerra & rdarkstar, y todos los
colaboradores de emesene (ver `emesene/CONTRIBUTORS`).

Licencia / License: GNU GPL v3 o posterior / or later.

[Política de privacidad / Privacy policy](PRIVACY.md)

## Bibliotecas incluidas / Embedded libraries

* [papyon](https://github.com/emesene/papyon) (MSN, portada a Python 3 / ported to Python 3)
* [pygtkcompat](https://gitlab.gnome.org/GNOME/pygobject) (copia local / local copy, LGPL)
* [slixmpp](https://codeberg.org/poezio/slixmpp) 1.8.5 (solo en los paquetes .deb, Flatpak y de Windows / only in the .deb, Flatpak and Windows packages, MIT)
