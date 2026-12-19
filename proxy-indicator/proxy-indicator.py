#!/usr/bin/env python3
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
gi.require_version("NM", "1.0")
from gi.repository import Gtk, Gio, AyatanaAppIndicator3 as AI, GLib, NM

script = str(Path(__file__).resolve().parents[1] / "toggle-proxy")
settings = Gio.Settings.new("org.gnome.system.proxy")
protocols = [settings.get_child(name) for name in ("http", "https", "socks")]
client = NM.Client.new(None)
target = None
target_timeout = None


def proxy_label():
    mode = settings.get_string("mode")
    if mode == "none":
        return ""
    if mode == "auto":
        return "Auto"
    if all(p.get_string("host") == "127.0.0.1" and p.get_int("port") == 7897
           for p in protocols):
        return "Clash"
    return "Proxy"


def vpn_label():
    if not client.get_nm_running():
        return "Unknown", "Unknown"
    for connection in client.get_active_connections():
        name = connection.get_id()
        if not name.startswith("ProtonVPN ") or connection.get_connection_type() not in ("wireguard", "vpn", "tun"):
            continue
        server = name.removeprefix("ProtonVPN ")
        country, sep, _ = server.partition("#")
        label = country if sep and len(country) == 2 and country.isalpha() else "VPN"
        state = connection.get_state()
        if state == NM.ActiveConnectionState.ACTIVATED:
            return label, server
        if state in (NM.ActiveConnectionState.ACTIVATING, NM.ActiveConnectionState.DEACTIVATING):
            return label + "…", server + "…"
        if state == NM.ActiveConnectionState.UNKNOWN:
            return "Unknown", "Unknown"
    return "", "Off"


def update_label(*_):
    vpn, server = vpn_label()
    proxy = proxy_label()
    label = f"→ {target}" if target else " + ".join(filter(None, (vpn, proxy))) or "Direct"
    if indicator.get_label() != label:
        indicator.set_label(label, "")
    vpn_item.set_label("Proton VPN · " + server)
    proxy_item.set_label("System Proxy · " + (proxy or "Off"))


def clear_target():
    global target, target_timeout
    target = target_timeout = None
    update_label()
    return GLib.SOURCE_REMOVE


def on_target(bus, sender, path, interface, signal, params):
    global target, target_timeout
    if params.get_type_string() != "(s)":
        return
    value = params.unpack()[0]
    if value not in ("Clash", "Direct", "SG", "VN", "JP", "Done"):
        return
    if target_timeout is not None:
        GLib.source_remove(target_timeout)
    if value == "Done":
        clear_target()
        return
    target = value
    # Each country attempt is capped at 50 seconds. Recover if the script is killed.
    target_timeout = GLib.timeout_add_seconds(60, clear_target)
    update_label()


def watch_connection(_, connection):
    connection.connect("state-changed", update_label)
    update_label()


def run_action(_, action):
    Gio.Subprocess.new([script, action], Gio.SubprocessFlags.NONE)


gtk_ready, _ = Gtk.init_check()
if not gtk_ready:
    raise SystemExit("GTK graphical session is not ready")

indicator = AI.Indicator.new("proxy-indicator", "network-vpn-symbolic",
                             AI.IndicatorCategory.SYSTEM_SERVICES)
indicator.set_status(AI.IndicatorStatus.ACTIVE)
menu = Gtk.Menu()
vpn_item = Gtk.MenuItem()
proxy_item = Gtk.MenuItem()
for item in (vpn_item, proxy_item):
    item.set_sensitive(False)
    menu.append(item)
menu.append(Gtk.SeparatorMenuItem())
for title, action in (("Direct     Ctrl+Alt+D", "direct"),
                      ("Clash     Ctrl+Alt+P", "clash"),
                      ("Proton VPN     Ctrl+Alt+T", "vpn"),
                      ("Toggle System Proxy", "toggle")):
    item = Gtk.MenuItem(label=title)
    item.connect("activate", run_action, action)
    menu.append(item)
menu.append(Gtk.SeparatorMenuItem())
quit_item = Gtk.MenuItem(label="Quit")
quit_item.connect("activate", lambda *_: Gtk.main_quit())
menu.append(quit_item)
menu.show_all()
indicator.set_menu(menu)

session_bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
session_bus.signal_subscribe(None, "local.ProxyIndicator", "Target", "/local/ProxyIndicator",
                             None, Gio.DBusSignalFlags.NONE, on_target)
settings.connect("changed::mode", update_label)
for protocol in protocols:
    protocol.connect("changed::host", update_label)
    protocol.connect("changed::port", update_label)
client.connect("notify::nm-running", update_label)
client.connect("active-connection-added", watch_connection)
client.connect("active-connection-removed", update_label)
for connection in client.get_active_connections():
    watch_connection(client, connection)
update_label()


def on_resume(bus, sender, path, interface, signal, params):
    if not params.unpack()[0]:
        update_label()


for bus_type, name, path, interface, signal in (
    (Gio.BusType.SYSTEM, "org.freedesktop.login1", "/org/freedesktop/login1",
     "org.freedesktop.login1.Manager", "PrepareForSleep"),
    (Gio.BusType.SESSION, "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
     "org.gnome.ScreenSaver", "ActiveChanged"),
):
    bus = Gio.bus_get_sync(bus_type, None)
    bus.signal_subscribe(name, interface, signal, path, None, Gio.DBusSignalFlags.NONE,
                         on_resume)

Gtk.main()
