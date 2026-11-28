#!/usr/bin/env python3
"""Route Xfce power manager's Ask action to the Kilix 95 desktop."""
import argparse
import json
import os
from pathlib import Path

from gi.repository import Gio, GLib


BUS_NAME = "org.xfce.SessionManager"
OBJECT_PATH = "/org/xfce/SessionManager"
INTERFACE = "org.xfce.Session.Manager"
XML = f"""
<node>
  <interface name='{INTERFACE}'>
    <method name='Logout'>
      <arg type='b' name='show_dialog' direction='in'/>
      <arg type='b' name='allow_save' direction='in'/>
    </method>
    <method name='Shutdown'>
      <arg type='b' name='allow_save' direction='in'/>
    </method>
  </interface>
</node>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    runtime = parser.parse_args().runtime
    loop = GLib.MainLoop()
    node = Gio.DBusNodeInfo.new_for_xml(XML)
    interface = node.interfaces[0]

    def on_method(_connection, _sender, _path, _iface, method, parameters, invocation):
        if method != "Logout" or not parameters.unpack()[0]:
            invocation.return_dbus_error(
                INTERFACE + ".Error.Refused", "Use the desktop's shutdown dialog.")
            return
        _, allow_save = parameters.unpack()
        request = {
            "schema": "pleb.power-button-session/v1",
            "action": "kilix95.shutdown_dialog",
            "show_dialog": True,
            "allow_save": allow_save,
            "poweroff": False,
            "suspend": False,
        }
        try:
            temporary = runtime / "request.new"
            temporary.write_text(json.dumps(request) + "\n", encoding="utf-8")
            os.replace(temporary, runtime / "request.json")
        except OSError as exc:
            invocation.return_dbus_error(INTERFACE + ".Error.Unavailable", str(exc))
            return
        invocation.return_value(None)

    def on_bus_acquired(connection, _name):
        connection.register_object(OBJECT_PATH, interface, on_method, None, None)

    def on_name_acquired(_connection, _name):
        try:
            (runtime / "ready").touch()
        except OSError:
            loop.quit()

    def on_name_lost(_connection, _name):
        loop.quit()

    owner = Gio.bus_own_name(
        Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
        on_bus_acquired, on_name_acquired, on_name_lost)
    try:
        loop.run()
    finally:
        Gio.bus_unown_name(owner)


if __name__ == "__main__":
    main()
