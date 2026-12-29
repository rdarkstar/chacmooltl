# Flatpak de Chac Mool TL

Chac Mool TL se publica como Flatpak en un repositorio propio, en GitHub Pages:
<https://rdarkstar.github.io/chacmooltl/>. No está en Flathub; solo el entorno
de KDE que usa se descarga de ahí. Todo lo demás (Qt/PySide6, ffmpeg, las
bibliotecas de Telegram, llamadas y OMEMO) va dentro del paquete.

## Probarlo en tu computadora

Sin publicar nada:

```bash
cd packaging/flatpak
./construir.sh
flatpak run io.github.rdarkstar.ChacMoolTL
```

La primera vez descarga el entorno de KDE desde Flathub (alrededor de 1 GB),
arma ffmpeg y baja las bibliotecas de Python con pip (necesita internet); las
siguientes es mucho más rápido. Se arma con el código de tu carpeta tal
como esté en ese momento (no hace falta hacer *commit*).

- `./construir.sh --paquete` crea además `ChacMoolTL.flatpak`, que se puede
  instalar en otra computadora con `flatpak install --user ChacMoolTL.flatpak`.
- La configuración del Flatpak es aparte de la del `.deb`: vive en
  `~/.var/app/io.github.rdarkstar.ChacMoolTL/config/chacmooltl`.
- Para desinstalarlo: `flatpak uninstall --user io.github.rdarkstar.ChacMoolTL`

## Cómo se publica

El workflow `.github/workflows/flatpak.yml` corre al subir una etiqueta `v*`
(junto con los del `.deb` y Windows):

1. Arma el Flatpak con el manifiesto `io.github.rdarkstar.ChacMoolTL.yml`.
2. Lo pone en un repositorio Flatpak firmado con la llave GPG del proyecto.
3. Publica en GitHub Pages el repositorio, `chacmooltl.flatpakref` (instalar
   con un clic), `chacmooltl.flatpakrepo` y la página `pagina.html`.
4. Adjunta `ChacMoolTL-<versión>.flatpak` al lanzamiento. Instalado desde ese
   archivo, también recibe las actualizaciones del repositorio.

Quien lo instaló recibe la versión nueva con `flatpak update` o desde su
tienda de software. Dentro de Flatpak, Chac Mool TL no muestra su propio aviso
de versión nueva.

También se puede correr a mano (Actions > Flatpak > Run workflow): publica
lo que haya en `master`.

## Preparación (una sola vez)

### 1. Crear la llave que firma el repositorio

En tu Linux (cambia el correo por el tuyo):

```bash
gpg --batch --passphrase '' --quick-gen-key \
    "Chac Mool TL (Flatpak) <tu-correo@ejemplo.com>" ed25519 sign never
gpg --armor --export-secret-keys "Chac Mool TL (Flatpak)" > ~/chacmooltl-flatpak-llave.asc
```

Va sin contraseña porque la usa GitHub sin nadie que la escriba; la protege
que solo esté guardada como secreto en GitHub y en tu respaldo.

> **Guarda un respaldo de `chacmooltl-flatpak-llave.asc`** en un lugar seguro
> (memoria USB, gestor de contraseñas). Si se pierde, las instalaciones que ya
> existen no aceptarán las versiones firmadas con otra llave y habría que
> reinstalar. **Nunca la subas al repositorio.**

### 2. Guardarla como secreto en GitHub

En el repositorio: **Settings > Secrets and variables > Actions > New
repository secret**.

- Name: `FLATPAK_GPG_KEY`
- Secret: todo el contenido del archivo, desde
  `-----BEGIN PGP PRIVATE KEY BLOCK-----` hasta
  `-----END PGP PRIVATE KEY BLOCK-----` (puedes verlo con
  `cat ~/chacmooltl-flatpak-llave.asc`).

### 3. Activar GitHub Pages

**Settings > Pages > Build and deployment > Source: GitHub Actions.**

### 4. Permitir publicar desde etiquetas

Al activar Pages se crea el entorno `github-pages`, que por omisión solo
permite publicar desde `master`. En **Settings > Environments > github-pages
> Deployment branches and tags > Add deployment branch or tag rule**: tipo
**Tag**, patrón `v*`.

### 5. Primera publicación

**Actions > Flatpak > Run workflow** (rama `master`). Tarda unos minutos.
Al terminar, la página queda en <https://rdarkstar.github.io/chacmooltl/>.

## Diferencias con el `.deb`, por ahora

- El ícono junto al reloj usa el método antiguo (bandeja de X11); en Wayland
  puede no aparecer.
- Tiene acceso a tu carpeta personal para enviar y recibir archivos.
