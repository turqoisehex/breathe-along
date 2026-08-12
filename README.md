# Breathe Along

A small ambient breathing circle for Linux/XFCE. It uses GTK 3 and Cairo vector drawing for smooth animation with modest CPU use.

The default cycle is four seconds in and eight seconds out. Right-click the circle to pause it or adjust its size, timing, opacity, frame rate, always-on-top behavior, click-through behavior, and login autostart.

With click-through enabled, normal mouse input passes to the windows underneath. Hold **Ctrl** while left-clicking to drag the circle or right-clicking to open its menu.

## Requirements

On Linux Mint or Ubuntu:

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 python3-cairo
```

## Run from source

```bash
python3 breathe_along.py
```

## Install for the current user

```bash
./scripts/install_breathe_along.sh
breathe-along
```

The installer adds an application-menu entry and command under `~/.local` without requiring root access. Preferences are stored in `~/.config/breathe-along/config.json`.

To uninstall the application while preserving preferences:

```bash
./scripts/install_breathe_along.sh --uninstall
```

## Test

```bash
python3 -m pytest -q
```

## License

MIT
