"""A stand-in for bluetoothd on the private bus that test_bluetooth_menu.py starts.

  fake_bluez.py <scenario.json> <log>

The scenario holds "objects" ({path: {interface: {property: value}}}) and "pairing" ({device path:
[step, ...]}), where a step is an agent method and its arguments, sent to the agent of the program that
called Pair(), or ["fail", error name]. Everything the script does is logged, one line each.
"""
import json
import sys

from gi.repository import Gio, GLib

ADAPTER, DEVICE = "org.bluez.Adapter1", "org.bluez.Device1"
SIGNATURES = {"DisplayPasskey": "(ouq)", "RequestConfirmation": "(ou)", "DisplayPinCode": "(os)",
              "AuthorizeService": "(os)"}
METHODS = {
    "org.freedesktop.DBus.ObjectManager": '<method name="GetManagedObjects">'
                                          '<arg type="a{oa{sa{sv}}}" direction="out"/></method>',
    "org.freedesktop.DBus.Properties":
        '<method name="Get"><arg type="s" direction="in"/><arg type="s" direction="in"/>'
        '<arg type="v" direction="out"/></method>'
        '<method name="Set"><arg type="s" direction="in"/><arg type="s" direction="in"/>'
        '<arg type="v" direction="in"/></method>',
    ADAPTER: '<method name="StartDiscovery"/><method name="StopDiscovery"/>'
             '<method name="RemoveDevice"><arg type="o" direction="in"/></method>',
    DEVICE: '<method name="Pair"/><method name="Connect"/><method name="Disconnect"/>',
    "org.bluez.AgentManager1":
        '<method name="RegisterAgent"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>'
        '<method name="RequestDefaultAgent"><arg type="o" direction="in"/></method>'
        '<method name="UnregisterAgent"><arg type="o" direction="in"/></method>',
    "test.Control": '<method name="Change"><arg type="s" direction="in"/></method>',
}


def variant(value):
    kinds = {bool: "b", str: "s", int: "n"}
    return GLib.Variant(kinds[type(value)], value)


class Fake:
    def __init__(self, scenario, log):
        self.objects, self.pairing = scenario["objects"], scenario.get("pairing", {})
        self.errors = scenario.get("errors", {})
        self.log_file = open(log, "a", buffering=1)
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.agents, self.scanners = {}, set()
        for path in ("/", "/org/bluez", *self.objects):
            self.export(path)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  None, None, Gio.DBusSignalFlags.NONE, self.owner_changed)
        Gio.bus_own_name_on_connection(self.bus, "org.bluez", Gio.BusNameOwnerFlags.NONE, None, None)

    def log(self, *words):
        print(*words, file=self.log_file)

    def export(self, path):
        for name, methods in METHODS.items():
            xml = f'<node><interface name="{name}">{methods}</interface></node>'
            if name == "org.freedesktop.DBus.Properties":
                continue     # GDBus has its own, which can't be replaced: see on_message
            self.bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0],
                                     self.on_call, None, None)

    def owner_changed(self, _bus, _sender, _path, _interface, _signal, params):
        name, _, new = params.unpack()
        if not new and name in self.scanners:
            self.scanners.discard(name)
            self.log("scan ended: client gone")

    def change(self, path, interface, values):
        self.objects[path][interface].update(values)
        self.bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             GLib.Variant("(sa{sv}as)", (interface, {k: variant(v) for k, v in values.items()}, [])))

    def managed(self):
        return GLib.Variant("(a{oa{sa{sv}}})", ({
            path: {name: {k: variant(v) for k, v in values.items()} for name, values in interfaces.items()}
            for path, interfaces in self.objects.items()},))

    def on_call(self, _bus, sender, path, _interface, method, params, call):
        args = params.unpack()
        if method == "GetManagedObjects":
            call.return_value(self.managed())
            return
        if method == "Change":     # from the test: {"path", "interface", "values"} or {"add": objects}
            request = json.loads(args[0])
            if "add" in request:
                for new, interfaces in request["add"].items():
                    self.objects[new] = interfaces
                    self.export(new)
                    self.bus.emit_signal(None, "/", "org.freedesktop.DBus.ObjectManager", "InterfacesAdded",
                                         GLib.Variant("(oa{sa{sv}})", (new, {})))
            else:
                self.change(request["path"], request["interface"], request["values"])
            call.return_value(None)
            return
        self.log(method, path, *args)
        if method in self.errors:
            call.return_dbus_error(*self.errors[method])
            return
        if method == "RegisterAgent":
            self.agents[sender] = args[0]
        elif method == "StartDiscovery":
            self.scanners.add(sender)
        elif method == "StopDiscovery":
            self.scanners.discard(sender)
        elif method == "RemoveDevice":
            del self.objects[args[0]]
        elif method in ("Connect", "Disconnect"):
            self.change(path, DEVICE, {"Connected": method == "Connect"})
        elif method == "Pair":
            self.pair(sender, path, call, list(self.pairing.get(path, [])))
            return
        call.return_value(None)

    def pair(self, sender, device, call, steps):
        if not steps:
            self.change(device, DEVICE, {"Paired": True})
            call.return_value(None)
            return
        method, *args = steps.pop(0)
        if method == "fail":
            call.return_dbus_error(f"org.bluez.Error.{args[0]}", "Failed")
            return
        if method == "paired":     # bonded, with services still being looked up
            self.change(device, DEVICE, {"Paired": True})
            self.pair(sender, device, call, steps)
            return

        def answered(bus, res):
            try:
                self.log("answer", method, args[0], "ok", *(bus.call_finish(res).unpack()))
            except GLib.Error as e:
                self.log("answer", method, args[0], Gio.DBusError.get_remote_error(e))
                if args[0] == device:
                    call.return_dbus_error("org.bluez.Error.AuthenticationFailed", "Authentication Failed")
                    return
            self.pair(sender, device, call, steps)

        self.bus.call(sender, self.agents[sender], "org.bluez.Agent1", method,
                      GLib.Variant(SIGNATURES.get(method, "(o)"), tuple(args)), None,
                      Gio.DBusCallFlags.NONE, 20000, None, answered)

    def on_message(self, _bus, message, incoming):
        """Properties.Set and Get, for which GDBus would need typed interface definitions."""
        if not (incoming and message.get_message_type() == Gio.DBusMessageType.METHOD_CALL
                and message.get_interface() == "org.freedesktop.DBus.Properties"):
            return message
        body, path = message.get_body().unpack(), message.get_path()
        GLib.idle_add(self.property_call, message, path, message.get_member(), body)
        return None

    def property_call(self, message, path, member, body):
        reply = Gio.DBusMessage.new_method_reply(message)
        if member == "Get":
            reply.set_body(GLib.Variant("(v)", (variant(self.objects[path][body[0]][body[1]]),)))
        else:
            self.log("Set", path, body[1], body[2])
            if "Set" in self.errors:
                reply = Gio.DBusMessage.new_method_error_literal(message, *self.errors["Set"])
            else:
                self.change(path, body[0], {body[1]: body[2]})
        self.bus.send_message(reply, Gio.DBusSendMessageFlags.NONE)
        return GLib.SOURCE_REMOVE


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        fake = Fake(json.load(f), sys.argv[2])
    fake.bus.add_filter(fake.on_message)
    GLib.MainLoop().run()
