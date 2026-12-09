#!/usr/bin/env python3
# A plain GTK app with a menu for tests. Writes what happens to the file in POPUP_LOG.
# The button fills the window, so any click on the window opens the menu. The menu items log when chosen.
import os
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

log = open(os.environ.get("POPUP_LOG", "/dev/null"), "a", buffering=1)
win = Gtk.Window(title="popup test")
win.set_default_size(900, 500)
win.connect("destroy", Gtk.main_quit)
menu = Gtk.Menu()
for name in ["First", "Second", "Third", "Fourth"]:
    item = Gtk.MenuItem(label=name)
    item.connect("activate", lambda _i, n=name: print("chose", n, file=log))
    menu.append(item)
menu.show_all()
menu.connect("show", lambda _m: print("menu shown", file=log))
menu.connect("hide", lambda _m: print("menu hidden", file=log))
button = Gtk.MenuButton(label="Open menu")
button.set_popup(menu)
win.add(button)
win.show_all()
print("start", file=log)
Gtk.main()
