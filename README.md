# imageTacker

Captura una región de la pantalla, anótala con lápiz y cópiala/pégala como imagen.

## Requisitos
Python 3.14 y PyQt6 (con QtDBus). Sin dependencias adicionales.

## Instalación
```bash
./install.sh              # instala/actualiza para tu usuario (sin sudo)
./install.sh --uninstall  # desinstala
```
Queda en el menú de aplicaciones como **imageTacker** y como comando `imagetacker`.
Tras cambiar el código, vuelve a ejecutar `./install.sh` para actualizar la copia instalada.

## Uso
```bash
./run.sh            # o: python3 -m imagetacker
```
1. Pulsa **Capturar**: la ventana se oculta y aparece la pantalla congelada y oscurecida.
2. Arrastra un rectángulo y suelta (Esc o clic derecho cancela).
3. Dibuja con el lápiz (color predefinido o personalizado, grosor), deshaz con Ctrl+Z.
4. **Copiar** (Ctrl+C) pone la imagen en el portapapeles; **Pegar** (Ctrl+V) carga una imagen del portapapeles; **Nueva captura** (Ctrl+N).

Mantén la app abierta para que otras apps puedan pegar la imagen (portapapeles de Wayland).

## Captura
- Wayland: portal `org.freedesktop.portal.Screenshot` (no interactivo). GNOME puede guardar el archivo en tu carpeta de imágenes; la app no lo borra.
- X11: `QScreen.grabWindow(0)`.

## Pruebas
```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest -q
```
