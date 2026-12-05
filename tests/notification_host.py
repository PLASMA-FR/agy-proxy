"""Test-only notification service on an isolated, private session bus."""
from pathlib import Path
import sys

from gi.repository import Gio, GLib

NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"
destination = Path(sys.argv[1])
xml = '<node><interface name="org.freedesktop.Notifications"><method name="Notify">' + "".join(
    f'<arg type="{kind}" direction="in"/>' for kind in ("s", "u", "s", "s", "s", "as", "a{sv}", "i")
) + '<arg type="u" direction="out"/></method></interface></node>'


def notify(connection, sender, path, interface, method, params, invocation):
    with destination.open("a") as out:
        out.write(params.unpack()[4] + "\n")
    invocation.return_value(GLib.Variant("(u)", (1,)))


bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], notify, None, None)
Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE,
                               lambda *_: print("ready", flush=True), None)
GLib.MainLoop().run()
