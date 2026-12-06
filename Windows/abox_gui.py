#!/usr/bin/env python3
"""Amazing Box 2 - write .PES embroidery designs to a card (Linux).

Run:  python3 abox_gui.py        (needs python3-tk and python3-usb; see install.sh)
Add .PES files, check the capacity bar, press "Write to card". The card is backed up first, then erased,
written and read back for verification. EVERYTHING on the card is replaced by the listed designs.
"""
import datetime
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

import abox_build
import abox_pes
import abox_write as aw

BACKUP_DIR = os.path.expanduser("~/AmazingBox-backups")
SETUP_HINT = ("Run setup_windows.bat and the Zadig step in README_WINDOWS.txt, then replug the box."
              if sys.platform.startswith("win") else "Run install.sh once, then replug the box.")
MAX_DESIGNS = 12


# ---------------------------------------------------------------- dark purple theme
BG, PANEL, FIELD = "#15101f", "#1f1830", "#120d1b"
FG, MUTED, BORDER = "#ece7f7", "#9d93b8", "#3b2f58"
ACCENT, ACCENT_HI, ACCENT_LO = "#8b5cf6", "#a78bfa", "#6d3fd6"
FONT = ("Segoe UI", 10) if sys.platform.startswith("win") else ("DejaVu Sans", 10)


def apply_theme(root):
    root.configure(bg=BG)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=FG, fieldbackground=FIELD, bordercolor=BORDER, lightcolor=BORDER,
                 darkcolor=BORDER, troughcolor=FIELD, font=FONT, focuscolor=ACCENT)
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Muted.TLabel", foreground=MUTED)
    st.configure("Title.TLabel", font=(FONT[0], 15, "bold"), foreground=ACCENT_HI)
    st.configure("TButton", background=PANEL, foreground=FG, borderwidth=1, padding=(12, 6), relief="flat")
    st.map("TButton", background=[("active", BORDER), ("disabled", BG)], foreground=[("disabled", MUTED)])
    st.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", padding=(16, 7), font=(FONT[0], 10, "bold"))
    st.map("Accent.TButton", background=[("active", ACCENT_HI), ("pressed", ACCENT_LO), ("disabled", BORDER)],
           foreground=[("disabled", MUTED)])
    st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=FIELD, bordercolor=BORDER,
                 lightcolor=ACCENT, darkcolor=ACCENT)
    st.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=26, borderwidth=0)
    st.map("Treeview", background=[("selected", ACCENT_LO)], foreground=[("selected", "#ffffff")])
    st.configure("Treeview.Heading", background=PANEL, foreground=ACCENT_HI, relief="flat", font=(FONT[0], 10, "bold"))
    st.map("Treeview.Heading", background=[("active", BORDER)])
    st.configure("Vertical.TScrollbar", background=PANEL, troughcolor=FIELD, bordercolor=BORDER, arrowcolor=FG)
    dark_titlebar(root)


def dark_titlebar(win):
    """Windows 10/11: ask for a dark title bar (ignored elsewhere)."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def dialog(parent, title, text, buttons=("OK",), kind="info"):
    """Themed replacement for messagebox. Returns the label of the button pressed (or None)."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.configure(bg=BG)
    top.transient(parent)
    top.resizable(False, False)
    result = {"v": None}
    icon = {"info": "i", "error": "!", "warn": "!", "ask": "?"}[kind]
    colour = {"info": ACCENT_HI, "error": "#f87171", "warn": "#fbbf24", "ask": ACCENT_HI}[kind]
    body = ttk.Frame(top, padding=18)
    body.pack(fill="both", expand=True)
    tk.Label(body, text=icon, bg=BG, fg=colour, font=(FONT[0], 22, "bold"), width=2).grid(row=0, column=0, sticky="n")
    tk.Label(body, text=text, bg=BG, fg=FG, font=FONT, justify="left", wraplength=380).grid(row=0, column=1, sticky="w")
    row = ttk.Frame(body)
    row.grid(row=1, column=0, columnspan=2, sticky="e", pady=(16, 0))

    def pick(v):
        result["v"] = v
        top.destroy()

    for i, b in enumerate(buttons):
        btn = ttk.Button(row, text=b, command=lambda v=b: pick(v),
                         style="Accent.TButton" if i == 0 else "TButton")
        btn.pack(side="left", padx=(0 if i == 0 else 8, 0))
        if i == 0:
            btn.focus_set()
    top.protocol("WM_DELETE_WINDOW", lambda: pick(None))
    top.bind("<Escape>", lambda e: pick(None))
    top.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - top.winfo_width()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - top.winfo_height()) // 3
    top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    dark_titlebar(top)
    top.grab_set()
    parent.wait_window(top)
    return result["v"]


class Worker(threading.Thread):
    def __init__(self, fn, q):
        super().__init__(daemon=True)
        self.fn, self.q = fn, q

    def run(self):
        try:
            self.fn(self.q)
        except SystemExit as e:
            self.q.put(("error", str(e) or "stopped"))
        except Exception as e:  # shown to the user, not swallowed
            self.q.put(("error", f"{type(e).__name__}: {e}"))


def open_box():
    try:
        return aw.UsbBox()
    except SystemExit:
        raise SystemExit("Amazing Box not found. Click the Diagnose button to see what the program can see. "
                         "Plug it in (not attached to a virtual machine) and make sure the one-time setup was done: "
                         + SETUP_HINT)
    except Exception as e:
        raise SystemExit(f"Cannot open the box: {e}. {SETUP_HINT}")


def card_slot(box):
    st = aw.status(box)
    if st & 1:
        raise SystemExit("No card in slot 1. Insert the card and try again.")
    return 1


def job_write(image, q):
    box = open_box()
    slot = card_slot(box)
    q.put(("log", "Backing up the card first..."))
    backup = aw.read_card(box, slot, progress=lambda n: q.put(("progress", n * 100 // aw.CARD_SIZE // 4)))
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = os.path.join(BACKUP_DIR, "card_backup_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".bin")
    open(name, "wb").write(backup)
    q.put(("log", f"Backup saved: {name}"))
    q.put(("log", "Erasing the card..."))
    aw.erase(box, slot)
    todo = [i for i in range(0, aw.CARD_SIZE, aw.CHUNK) if image[i:i + aw.CHUNK] != b"\xff" * aw.CHUNK]
    for k, addr in enumerate(todo, 1):
        if not aw.write_chunk(box, slot, addr, image[addr:addr + aw.CHUNK]):
            raise SystemExit(f"Write failed at {addr:#x}. The card is partly written. Restore it with the backup: "
                             f"{name} (use 'Restore backup...').")
        if k % 8 == 0:
            q.put(("progress", 25 + k * 50 // len(todo)))
    q.put(("log", "Verifying..."))
    card = aw.read_card(box, slot, progress=lambda n: q.put(("progress", 75 + n * 25 // aw.CARD_SIZE)))
    if aw.diff_report(image, card):
        raise SystemExit(f"Verification FAILED. Restore the card with the backup: {name}")
    q.put(("done", "Done - the card now holds your designs (verified by reading it back)."))


def job_restore(path, q):
    image = aw.load_image(path, True)
    box = open_box()
    slot = card_slot(box)
    q.put(("log", "Erasing the card..."))
    aw.erase(box, slot)
    todo = [i for i in range(0, aw.CARD_SIZE, aw.CHUNK) if image[i:i + aw.CHUNK] != b"\xff" * aw.CHUNK]
    for k, addr in enumerate(todo, 1):
        if not aw.write_chunk(box, slot, addr, image[addr:addr + aw.CHUNK]):
            raise SystemExit(f"Write failed at {addr:#x}")
        if k % 8 == 0:
            q.put(("progress", k * 80 // len(todo)))
    card = aw.read_card(box, slot, progress=lambda n: q.put(("progress", 80 + n * 20 // aw.CARD_SIZE)))
    if aw.diff_report(image, card):
        raise SystemExit("Verification FAILED after restore")
    q.put(("done", "Backup restored and verified."))


def job_backup(path, q):
    box = open_box()
    slot = card_slot(box)
    data = aw.read_card(box, slot, progress=lambda n: q.put(("progress", n * 100 // aw.CARD_SIZE)))
    open(path, "wb").write(data)
    q.put(("done", f"Card saved to {path}"))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Amazing Box 2 - PES to card")
        self.geometry("680x560")
        self.minsize(600, 480)
        apply_theme(self)
        self.designs = []
        self.q = queue.Queue()
        self.busy = False

        top = ttk.Frame(self, padding=8)
        top.pack(fill="both", expand=True)
        ttk.Label(top, text="Amazing Box 2", style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, text="Designs for the card, in this order:", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        mid = ttk.Frame(top)
        mid.pack(fill="both", expand=True, pady=4)
        self.tree = ttk.Treeview(mid, columns=("size", "colours", "bytes"), show="tree headings", height=10)
        self.tree.heading("#0", text="File")
        self.tree.heading("size", text="Size (mm)")
        self.tree.heading("colours", text="Colours")
        self.tree.heading("bytes", text="Card space")
        self.tree.column("#0", width=260)
        self.tree.column("size", width=90, anchor="center")
        self.tree.column("colours", width=70, anchor="center")
        self.tree.column("bytes", width=90, anchor="e")
        self.tree.pack(side="left", fill="both", expand=True)
        btns = ttk.Frame(mid)
        btns.pack(side="left", fill="y", padx=(6, 0))
        for text, cmd in (("Add PES...", self.add), ("Remove", self.remove), ("Move up", lambda: self.move(-1)),
                          ("Move down", lambda: self.move(1))):
            ttk.Button(btns, text=text, command=cmd).pack(fill="x", pady=2)

        self.cap = ttk.Progressbar(top, maximum=100)
        self.cap.pack(fill="x", pady=(6, 0))
        self.cap_label = ttk.Label(top, text="", style="Muted.TLabel")
        self.cap_label.pack(anchor="w")

        row = ttk.Frame(top)
        row.pack(fill="x", pady=6)
        self.write_btn = ttk.Button(row, text="Write to card", command=self.write, style="Accent.TButton")
        self.write_btn.pack(side="left")
        ttk.Button(row, text="Save image file...", command=self.save_image).pack(side="left", padx=6)
        ttk.Button(row, text="Back up card...", command=self.backup).pack(side="left")
        ttk.Button(row, text="Restore backup...", command=self.restore).pack(side="left", padx=6)
        ttk.Button(row, text="Diagnose", command=self.diagnose).pack(side="left", padx=(0, 6))
        if sys.platform.startswith("win"):
            ttk.Button(row, text="USB driver setup", command=self.driver_setup).pack(side="left")

        self.prog = ttk.Progressbar(top, maximum=100)
        self.prog.pack(fill="x")
        self.log = tk.Text(top, height=8, state="disabled", bg=FIELD, fg=MUTED, insertbackground=FG, relief="flat",
                           highlightthickness=1, highlightbackground=BORDER, font=FONT, padx=8, pady=6)
        self.log.pack(fill="both", expand=True, pady=(6, 0))
        self.say("Add one or more .PES files. Writing replaces everything on the card (a backup is saved first).")
        self.after(100, self.poll)
        self.refresh()

    # -------------------------------------------------------------- helpers
    def say(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def image_or_none(self, quiet=False):
        if not self.designs:
            return None
        try:
            return abox_build.build_image(self.designs)
        except ValueError as e:
            if not quiet:
                dialog(self, "Cannot build the card", str(e), kind="error")
            return None

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for d in self.designs:
            self.tree.insert("", "end", text=d.name, values=(f"{d.width / 10:.1f} x {d.height / 10:.1f}", d.nblocks,
                                                            f"{len(d.block()) // 1024 + 1} KB"))
        used = self.used_bytes()
        self.cap["value"] = min(100, used * 100 / aw.CARD_SIZE)
        self.cap_label.config(text=f"{len(self.designs)} design(s), about {used // 1024} KB of {aw.CARD_SIZE // 1024} KB used")
        self.write_btn.config(state="normal" if self.designs and not self.busy else "disabled")

    def used_bytes(self):
        if not self.designs:
            return 0
        n, C = len(self.designs), sum(d.nblocks for d in self.designs)
        return 0x15400 + 231 * (n + C) + 3 * n + sum(len(d.block()) for d in self.designs)

    # -------------------------------------------------------------- list actions
    def add(self):
        paths = filedialog.askopenfilenames(title="Choose PES files", filetypes=[("PES embroidery", "*.pes *.PES"),
                                                                                 ("All files", "*")])
        for p in paths:
            if len(self.designs) >= MAX_DESIGNS:
                dialog(self, "Card full", f"At most {MAX_DESIGNS} designs fit on a card.", kind="warn")
                break
            try:
                self.designs.append(abox_pes.load_pes(p))
            except (abox_pes.PesError, OSError) as e:
                dialog(self, "Cannot use this file", str(e), kind="error")
        if self.used_bytes() > aw.CARD_SIZE:
            dialog(self, "Too big", "These designs are larger than the card. Remove some before writing.", kind="warn")
        self.refresh()

    def selected(self):
        sel = self.tree.selection()
        return self.tree.index(sel[0]) if sel else None

    def remove(self):
        i = self.selected()
        if i is not None:
            del self.designs[i]
            self.refresh()

    def move(self, d):
        i = self.selected()
        if i is None or not 0 <= i + d < len(self.designs):
            return
        self.designs[i], self.designs[i + d] = self.designs[i + d], self.designs[i]
        self.refresh()
        self.tree.selection_set(self.tree.get_children()[i + d])

    # -------------------------------------------------------------- jobs
    def start(self, fn):
        if self.busy:
            return
        self.busy = True
        self.prog["value"] = 0
        self.write_btn.config(state="disabled")
        Worker(fn, self.q).start()

    def write(self):
        img = self.image_or_none()
        if img is None:
            return
        if dialog(self, "Replace the card contents?",
                  "This ERASES the card and writes only the designs in the list.\n"
                  f"A backup is saved to {BACKUP_DIR} first.\n\nContinue?", ("Write to card", "Cancel"), "ask") != "Write to card":
            return
        self.start(lambda q: job_write(img, q))

    def save_image(self):
        img = self.image_or_none()
        if img is None:
            return
        p = filedialog.asksaveasfilename(defaultextension=".bin", initialfile="card_image.bin")
        if p:
            open(p, "wb").write(img)
            self.say(f"Image saved: {p}")

    def backup(self):
        p = filedialog.asksaveasfilename(defaultextension=".bin", initialfile="card_backup.bin")
        if p:
            self.start(lambda q: job_backup(p, q))

    def restore(self):
        p = filedialog.askopenfilename(title="Backup image", initialdir=BACKUP_DIR if os.path.isdir(BACKUP_DIR) else None)
        if p and dialog(self, "Restore", "This erases the card and writes the backup. Continue?",
                        ("Restore", "Cancel"), "ask") == "Restore":
            self.start(lambda q: job_restore(p, q))

    def diagnose(self):
        self.say("--- Diagnose ---")
        self.say(aw.diagnose())
        self.say("--- end ---")

    def driver_setup(self):
        base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
        z = os.path.join(base, "zadig.exe")
        if not os.path.exists(z):
            dialog(self, "Driver setup", "zadig.exe was not found next to this program.\nSee README_WINDOWS.txt for the "
                   "manual steps (download Zadig from zadig.akeo.ie).", kind="warn")
            return
        dialog(self, "USB driver setup",
               "A window called Zadig will open.\n\n1. Choose the device with USB ID 0DC0 0012 in the list.\n"
               "2. Make sure the driver box shows WinUSB.\n3. Click Install Driver (or Replace Driver).\n\n"
               "Then unplug and replug the box.", ("Open Zadig",))
        try:
            os.startfile(z)  # noqa: triggers the UAC prompt Zadig needs
        except OSError as e:
            dialog(self, "Driver setup", f"Could not start Zadig: {e}", kind="error")

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.say(val)
                elif kind == "progress":
                    self.prog["value"] = val
                elif kind in ("done", "error"):
                    self.busy = False
                    self.prog["value"] = 100 if kind == "done" else self.prog["value"]
                    self.say(val)
                    dialog(self, "Amazing Box", val, kind="info" if kind == "done" else "error")
                    self.refresh()
        except queue.Empty:
            pass
        self.after(100, self.poll)


if __name__ == "__main__":
    App().mainloop()
