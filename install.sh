#!/usr/bin/env bash
# Instala imageTacker para el usuario actual (sin sudo).
#   ./install.sh            instala o actualiza
#   ./install.sh --uninstall desinstala
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA/imagetacker"
BIN="$HOME/.local/bin/imagetacker"
DESKTOP="$DATA/applications/imagetacker.desktop"
ICON="$DATA/icons/hicolor/256x256/apps/imagetacker.png"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -rf "$APP_DIR"
    rm -f "$BIN" "$DESKTOP" "$ICON"
    update-desktop-database "$DATA/applications" 2>/dev/null || true
    echo "imageTacker desinstalado."
    exit 0
fi

python3 -c "import PyQt6.QtWidgets, PyQt6.QtDBus" \
    || { echo "Falta PyQt6 (con QtDBus) para python3." >&2; exit 1; }

# Copia del paquete (sin tests ni cachés)
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR"
cp -r "$SRC/imagetacker" "$APP_DIR/"
find "$APP_DIR" -name "__pycache__" -type d -prune -exec rm -rf {} +

# Lanzador de línea de comandos
mkdir -p "$(dirname "$BIN")"
cat > "$BIN" <<EOF
#!/usr/bin/env bash
cd "$APP_DIR" && exec python3 -m imagetacker "\$@"
EOF
chmod +x "$BIN"

# Ícono (generado con el mismo dibujo que usa la app)
mkdir -p "$(dirname "$ICON")"
(cd "$APP_DIR" && QT_QPA_PLATFORM=offscreen python3 - "$ICON" <<'PY' 2>/dev/null
import sys
from PyQt6.QtWidgets import QApplication
app = QApplication([])
from imagetacker import icons
icons.app_pixmap(256).save(sys.argv[1], "PNG")
PY
)

# Entrada en el menú de aplicaciones
mkdir -p "$(dirname "$DESKTOP")"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=imageTacker
GenericName=Captura de pantalla
Comment=Captura un área de la pantalla, anótala y cópiala como imagen
Exec=$BIN
Icon=imagetacker
Terminal=false
Categories=Utility;
Keywords=captura;screenshot;pantalla;recorte;
StartupWMClass=imagetacker
EOF
update-desktop-database "$DATA/applications" 2>/dev/null || true
gtk-update-icon-cache -q "$DATA/icons/hicolor" 2>/dev/null || true

echo "imageTacker instalado. Búscalo como 'imageTacker' en Actividades o ejecuta: imagetacker"
