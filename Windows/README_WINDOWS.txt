Amazing Box 2 - PES to card, for Windows 10/11
===============================================

EASIEST: run AmazingBox-Setup.exe if you have it (see installer\ folder to build it, or download it from the
project's Releases page). It installs the program and opens Zadig for the one-time driver step below.

Manual route:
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

Troubleshooting: if the program says the box was not found, click the "Diagnose" button in the program
(or double-click diagnose.bat) and read the list of USB devices it shows. The box (0dc0:0012) must be in
that list. If it is not, repeat the Zadig step and pick the entry with USB ID 0DC0 0012, even if it is
called "Unknown Device", then choose WinUSB and click Install/Replace Driver and replug the box.
