"""Only the private compositor in shell.py gets these GTK test windows."""
import os
import sys
import gi

if os.getenv("WAYLAND_DISPLAY") != "yueyue-lab":
    sys.exit("仅供 shell.py 调用")

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk, GLib

Gtk.init()
loop = GLib.MainLoop()
window = Gtk.Window(default_width=910, default_height=624, decorated=False)
panel = Gtk.Box()
window.set_child(panel)
menu = Gtk.Popover(autohide=False, has_arrow=False, position=Gtk.PositionType.TOP)
menu.set_parent(panel)
menu.set_child(Gtk.Box(width_request=300, height_request=237))
point = Gdk.Rectangle()
point.y, point.width, point.height = 592, 2, 2
dialog = Gtk.Window(default_width=1256, default_height=658, decorated=False, transient_for=window, modal=True)
dialog.set_child(Gtk.Entry())
clicks = []
for widget in (window, dialog):
    click = Gtk.GestureClick()
    click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    click.connect("pressed", lambda event, *_: clicks.append("D" if event.get_widget() == dialog else "W"))
    widget.add_controller(click)


def command(*_):
    line = sys.stdin.readline().strip()
    if not line or line == "exit":
        loop.quit()
        return False
    if line == "open":
        dialog.present()
    elif line == "close":
        dialog.set_visible(False)
    elif line in ("popup", "edge"):
        point.x = 310 if line == "popup" else 585
        menu.set_pointing_to(point)
        menu.popup()
    elif line == "drop":
        menu.popdown()
    elif line != "count":
        raise ValueError(line)
    print("clicks:" + "".join(clicks), flush=True)
    return True


GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
window.present()
loop.run()
menu.unparent()
dialog.destroy()
window.destroy()
