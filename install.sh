#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"

/usr/bin/python3 - <<'PY'
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
gi.require_version("NM", "1.0")
PY

bin="$HOME/bin"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
install -Dm755 toggle-proxy "$bin/toggle-proxy"
install -Dm644 proxy-indicator/proxy-indicator.py "$bin/proxy-indicator/proxy-indicator.py"

# 使用当前用户的主目录和桌面会话提供的显示设置。
mkdir -p "$units"
sed -e 's|/home/makoto/|%h/|g' -e 's/^Partof=/PartOf=/' \
    -e '/^Environment=DISPLAY=/d' -e '/^# 改成/d' -e '/^# 注入/d' \
    proxy-indicator/proxy-indicator.service > "$units/proxy-indicator.service"
systemctl --user daemon-reload
systemctl --user enable proxy-indicator.service
systemctl --user restart proxy-indicator.service
