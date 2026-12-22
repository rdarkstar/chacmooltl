# Flatpak de Chac Mool

Para probar Chac Mool como paquete Flatpak (el formato de Flathub) en tu
computadora, sin publicar nada:

```bash
cd packaging/flatpak
./construir.sh
flatpak run io.github.rdarkstar.ChacMool
```

La primera vez descarga el entorno de GNOME desde Flathub (alrededor de 1 GB);
las siguientes es mucho más rápido. Se arma con el código de tu carpeta tal
como esté en ese momento (no hace falta hacer *commit*).

- `./construir.sh --paquete` crea además `ChacMool.flatpak`, que se puede
  instalar en otra computadora con `flatpak install --user ChacMool.flatpak`.
- La configuración del Flatpak es aparte de la del `.deb`: vive en
  `~/.var/app/io.github.rdarkstar.ChacMool/config/emesene2`.
- Para desinstalarlo: `flatpak uninstall --user io.github.rdarkstar.ChacMool`

Diferencias con el `.deb`, por ahora:

- Sin la vista de conversación de Adium (el entorno de GNOME ya no trae
  WebKit para GTK3): se usa la vista normal.
- El ícono junto al reloj usa el método antiguo (bandeja de X11); en Wayland
  puede no aparecer.
- Tiene acceso a tu carpeta personal para enviar y recibir archivos. Para
  Flathub habría que cambiarlo por los selectores de archivos del sistema.
