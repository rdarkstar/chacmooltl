# Privacy policy / Política de privacidad

*[Español abajo](#español)*

This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or
operating it.

Chac Mool TL has no telemetry, no analytics and no advertising. The
project does not run any server and does not receive any data from users.

## What is sent, and to whom

| When | Sent to | What | Can it be turned off? |
|---|---|---|---|
| You sign in and chat | The server of **your** account: the XMPP server you chose | Your address and password, contacts, status, messages, pictures and files you send | It is how instant messaging works |
| You sign in to Telegram and chat | Telegram's servers | Your phone number, the login code and two-step password you type, the name of this program and your system (shown in Telegram's list of active sessions), your status, bio and messages | It is how Telegram works |
| You open the GIF search | The GIF service chosen in Preferences (KLIPY by default, or GIPHY) | Your search words, a random identifier of this installation (not linked to your account) and your IP address | Yes: Preferences → General → GIFs → *Disabled* |
| A message contains a link to a GIF or image | The website that hosts that image | Your IP address (the image is downloaded to show it) | Yes: Preferences → General → GIFs, uncheck *Show GIFs and images…* |
| You click a link | Your web browser opens it | — | — |

Each of those services has its own privacy policy:
[KLIPY](https://klipy.com),
[GIPHY](https://giphy.com), [Telegram](https://telegram.org/privacy) and
the policy of your XMPP server.

## What is stored on your computer

Your accounts (passwords only if you ask the program to remember them),
settings, avatars and, if enabled, your conversation history. For Telegram
also `telegram.session`, which keeps you signed in (anyone who copies it can
use your account: it is saved readable only by your user; you can close that
session from Telegram → Settings → Devices). They are kept only on your
computer:

- Linux: `~/.config/chacmooltl/`
- Windows: `%APPDATA%\chacmooltl\`

You can delete the saved conversations from Preferences → General →
*Delete all saved conversations…*, or stop saving them with *Save
conversation history on this computer*. Deleting that folder removes
everything.

## Contact

Questions about this policy:
[open an issue](https://github.com/rdarkstar/chacmooltl/issues).

---

## Español

Este programa no transfiere ninguna información a otros sistemas en red a
menos que lo pida expresamente el usuario o la persona que lo instala o lo
usa.

Chac Mool TL no tiene telemetría, estadísticas de uso ni publicidad.
El proyecto no tiene servidores propios y no recibe datos de los usuarios.

**Qué se envía y a quién:**

- **Al iniciar sesión y conversar:** al servidor de **tu** cuenta (el
  servidor XMPP que elegiste): tu dirección y contraseña, contactos,
  estado, mensajes, imágenes y archivos que envíes.
- **Al iniciar sesión en Telegram y conversar:** a los servidores de
  Telegram: tu teléfono, el código y la contraseña de dos pasos que
  escribas, el nombre de este programa y de tu sistema (aparecen en la
  lista de sesiones activas de Telegram), tu estado, biografía y mensajes.
  Ver la [política de Telegram](https://telegram.org/privacy).
- **Al buscar GIF:** al servicio elegido en Preferencias (KLIPY por omisión,
  o GIPHY): lo que buscas, un identificador aleatorio de esta instalación
  (no ligado a tu cuenta) y tu dirección IP. Se desactiva en Preferencias →
  General → GIF → *Desactivado*.
- **Cuando un mensaje trae el enlace a un GIF o imagen:** al sitio donde está
  la imagen, que ve tu dirección IP al descargarla para mostrarla. Se
  desactiva quitando *Mostrar dentro de la conversación los GIF e
  imágenes…*.
- **Al hacer clic en un enlace:** lo abre tu navegador.

**Qué se guarda en tu equipo:** cuentas (contraseñas solo si pides que se
recuerden), configuración, avatares y, si está activado, el historial de
conversaciones. Para Telegram también `telegram.session`, que mantiene la
sesión abierta (quien lo copie puede usar tu cuenta: se guarda para que solo
tu usuario lo lea; la sesión se puede cerrar desde Telegram → Ajustes →
Dispositivos). Solo en tu equipo: `~/.config/chacmooltl/` en Linux y
`%APPDATA%\chacmooltl\` en Windows. Las conversaciones se pueden borrar desde
Preferencias → General → *Borrar todas las conversaciones guardadas…*;
borrar esa carpeta elimina todo.

**Contacto:** [abre un reporte](https://github.com/rdarkstar/chacmooltl/issues).
