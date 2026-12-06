Amazing Box 2 - PES to card, for Windows 10/11
===============================================

The box has no Windows driver, so this program talks to it directly through the generic WinUSB driver.
That needs a one-time setup:

1. Install Python 3.9 or newer from https://www.python.org/downloads/  (tick "Add python.exe to PATH").
   Python already includes the window toolkit (tkinter).
2. Double-click setup_windows.bat (installs pyusb and libusb-package).
3. Plug in the Amazing Box. Download Zadig from https://zadig.akeo.ie/ and run it:
     - Menu Options > List All Devices
     - pick the device with USB ID 0DC0 0012 (it may be called "Amazing Box", "Unknown Device" or similar)
     - choose the driver "WinUSB" and press "Install Driver" (or Replace Driver)
   Only do this for that one device. Unplug and replug the box afterwards.
4. Double-click run_abox.bat.

Use: Add PES files, then "Write to card". The card is backed up first (folder AmazingBox-backups in your
user folder), erased, written and read back to verify. Everything on the card is replaced.

If the program says the box is not found: check Zadig shows WinUSB for 0DC0 0012, replug, and make sure
the original Amazing Box software is not running (it holds the box).
Optional: build_exe.bat makes a single AmazingBox.exe with PyInstaller.
