#!/bin/sh
# One-time setup for Linux Mint / Ubuntu: Python packages and permission to talk to the box.
set -e
sudo apt install -y python3-tk python3-usb
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="0dc0", ATTR{idProduct}=="0012", MODE="0666"' | sudo tee /etc/udev/rules.d/99-amazingbox.rules >/dev/null
sudo udevadm control --reload-rules
echo "Done. Unplug and replug the Amazing Box, then run:  python3 abox_gui.py"
