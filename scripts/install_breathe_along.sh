#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_dir=$(dirname -- "$script_dir")
data_home=${XDG_DATA_HOME:-"$HOME/.local/share"}
bin_dir=${HOME}/.local/bin
app_dir=${data_home}/breathe-along
applications_dir=${data_home}/applications
icon_dir=${data_home}/icons/hicolor/256x256/apps

if [ "${1:-}" = "--uninstall" ]; then
    rm -f -- "$bin_dir/breathe-along"
    rm -f -- "$applications_dir/breathe-along.desktop"
    rm -f -- "$icon_dir/breathe-along.png"
    rm -f -- "${XDG_CONFIG_HOME:-"$HOME/.config"}/autostart/breathe-along.desktop"
    rm -rf -- "$app_dir"
    printf '%s\n' "Breathe Along was removed. Your preferences were left in ~/.config/breathe-along/."
    exit 0
fi

mkdir -p -- "$bin_dir" "$app_dir" "$applications_dir" "$icon_dir"
install -m 0755 "$project_dir/breathe_along.py" "$app_dir/breathe_along.py"
install -m 0644 "$project_dir/breathing_core.py" "$app_dir/breathing_core.py"
install -m 0644 "$project_dir/packaging/breathe-along.desktop" "$applications_dir/breathe-along.desktop"
install -m 0644 "$project_dir/icon.png" "$icon_dir/breathe-along.png"

wrapper="$bin_dir/breathe-along"
printf '%s\n' '#!/bin/sh' "exec /usr/bin/python3 \"$app_dir/breathe_along.py\" \"\$@\"" > "$wrapper"
chmod 0755 "$wrapper"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$applications_dir" >/dev/null 2>&1 || true
fi

printf '%s\n' "Installed Breathe Along. Launch it from the XFCE application menu or run: $wrapper"
