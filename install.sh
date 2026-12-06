#!/bin/sh
# One-time setup for Linux Mint / Ubuntu: Python packages and permission to talk to the box.
set -e
sudo /usr/bin/apt install -y python3-tk python3-usb
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="0dc0", ATTR{idProduct}=="0012", MODE="0666"' | sudo tee /etc/udev/rules.d/99-amazingbox.rules >/dev/null
sudo udevadm control --reload-rules
echo "Driver permission set."
# menu entry
D="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/amazing-box.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Amazing Box 2
Comment=Write PES designs to an embroidery card
Exec=python3 $D/abox_gui.py
Path=$D
Terminal=false
Categories=Utility;
EOF
echo "Added 'Amazing Box 2' to your application menu."
echo "Unplug and replug the box, then start Amazing Box 2 from your application menu (or: python3 abox_gui.py)."
