#!/usr/bin/env python3
"""A small, low-CPU breathing circle for GTK3/X11 desktops."""

from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

try:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    import cairo
    from gi.repository import Gdk, Gio, GLib, Gtk
except (ImportError, ValueError) as error:
    print(
        "Breathe Along requires GTK 3, PyGObject, and Cairo.\n"
        "On Linux Mint: sudo apt install python3-gi gir1.2-gtk-3.0 python3-cairo",
        file=sys.stderr,
    )
    raise SystemExit(1) from error

from breathing_core import BreathingSettings, breath_amount, load_settings, save_settings, update_settings  # noqa: I001


APP_ID = "io.github.turqoisehex.BreatheAlong"
APP_NAME = "Breathe Along"
PALETTE = (
    (13 / 255, 61 / 255, 61 / 255),
    (10 / 255, 92 / 255, 82 / 255),
    (15 / 255, 118 / 255, 110 / 255),
    (16 / 255, 153 / 255, 142 / 255),
    (20 / 255, 184 / 255, 166 / 255),
    (45 / 255, 212 / 255, 191 / 255),
)
RING_STEP = 0.18


def autostart_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "autostart" / "breathe-along.desktop"


def _desktop_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def set_autostart(enabled: bool) -> None:
    target = autostart_path()
    if not enabled:
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    command = f"{_desktop_quote(sys.executable)} {_desktop_quote(str(Path(__file__).resolve()))}"
    target.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f"Exec={command}\n"
        "Icon=breathe-along\n"
        "Terminal=false\n"
        "Categories=Utility;Accessibility;\n"
        "X-GNOME-Autostart-enabled=true\n",
        encoding="utf-8",
    )


class BreathingWindow(Gtk.ApplicationWindow):
    def __init__(self, application: Gtk.Application):
        super().__init__(application=application, title=APP_NAME)
        self.settings = load_settings()
        self._started = time.monotonic()
        self._paused_elapsed: float | None = None
        self._timer_id = 0
        self._drag_origin: tuple[int, int, float, float] | None = None
        self._placing_initially = True
        self._last_size = 0
        self._input_enabled: bool | None = None

        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.stick()
        self.set_keep_above(self.settings.keep_above)
        self.set_default_size(self.settings.diameter, self.settings.diameter)
        self.resize(self.settings.diameter, self.settings.diameter)

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        self.composited = bool(screen.is_composited() and visual is not None)

        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.connect("draw", self._draw)
        self.connect("realize", self._on_realize)
        self.connect("size-allocate", self._on_size_allocate)
        self.connect("button-press-event", self._on_button_press)
        self.connect("button-release-event", self._on_button_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("delete-event", self._on_delete)

        self._restart_timer()

    def show_widget(self) -> None:
        self.show_all()
        GLib.idle_add(self._restore_position)

    def _restore_position(self) -> bool:
        if self.settings.position_x is not None and self.settings.position_y is not None:
            self.move(self.settings.position_x, self.settings.position_y)
        else:
            display = self.get_display()
            monitor = display.get_monitor_at_window(self.get_window())
            geometry = monitor.get_workarea() if monitor else self.get_screen().get_monitor_workarea(0)
            margin = 32
            x = geometry.x + geometry.width - self.settings.diameter - margin
            y = geometry.y + geometry.height - self.settings.diameter - margin
            self.move(max(geometry.x, x), max(geometry.y, y))
        self._placing_initially = False
        return GLib.SOURCE_REMOVE

    def _elapsed(self) -> float:
        if self._paused_elapsed is not None:
            return self._paused_elapsed
        return time.monotonic() - self._started

    def _restart_timer(self) -> None:
        if self._timer_id:
            GLib.source_remove(self._timer_id)
        interval_ms = max(1, round(1000 / self.settings.fps))
        self._timer_id = GLib.timeout_add(interval_ms, self._tick)

    def _tick(self) -> bool:
        self._update_click_through()
        if self._paused_elapsed is None:
            self.queue_draw()
        return GLib.SOURCE_CONTINUE

    def _draw(self, _widget: Gtk.Widget, context: cairo.Context) -> bool:
        width = self.get_allocated_width()
        height = self.get_allocated_height()
        context.set_operator(cairo.OPERATOR_SOURCE)
        context.set_source_rgba(0, 0, 0, 0)
        context.paint()
        context.set_operator(cairo.OPERATOR_OVER)

        amount = breath_amount(self._elapsed(), self.settings)
        outer_factor = 1 + (len(PALETTE) - 1) * RING_STEP
        max_core = (min(width, height) / 2 - 3) / outer_factor
        core_radius = max_core * (0.33 + 0.67 * amount)
        center_x, center_y = width / 2, height / 2
        for index, color in enumerate(PALETTE):
            factor = 1 + (len(PALETTE) - 1 - index) * RING_STEP
            context.arc(center_x, center_y, core_radius * factor, 0, math.tau)
            context.set_source_rgba(*color, self.settings.opacity)
            context.fill()
        return True

    @staticmethod
    def _circle_region(size: int) -> cairo.Region:
        radius = size / 2
        region = cairo.Region()
        for y in range(size):
            dy = y + 0.5 - radius
            half_width = math.sqrt(max(0, radius * radius - dy * dy))
            left = max(0, math.floor(radius - half_width))
            right = min(size, math.ceil(radius + half_width))
            if right > left:
                region.union(cairo.RectangleInt(left, y, right - left, 1))
        return region

    def _apply_window_shape(self) -> None:
        window = self.get_window()
        if window is None:
            return
        size = min(self.get_allocated_width(), self.get_allocated_height())
        if size <= 0:
            return
        if size != self._last_size:
            self._last_size = size
            region = self._circle_region(size)
            window.shape_combine_region(None if self.composited else region, 0, 0)
        self._update_click_through(force=True)

    @staticmethod
    def _control_pressed() -> bool:
        root = Gdk.get_default_root_window()
        if root is None:
            return False
        # PyGObject exposes either (x, y, modifiers) or
        # (success, x, y, modifiers), depending on the GTK build.
        modifiers = root.get_pointer()[-1]
        return bool(modifiers & Gdk.ModifierType.CONTROL_MASK)

    def _update_click_through(self, force: bool = False) -> None:
        window = self.get_window()
        if window is None:
            return
        input_enabled = not self.settings.click_through or self._control_pressed()
        if not force and input_enabled == self._input_enabled:
            return
        if not input_enabled and self._drag_origin is not None:
            self._drag_origin = None
            self._remember_position(save=True)
        self._input_enabled = input_enabled
        region = self._circle_region(self._last_size) if input_enabled else cairo.Region()
        window.input_shape_combine_region(region, 0, 0)

    def _on_realize(self, _widget: Gtk.Widget) -> None:
        self._apply_window_shape()

    def _on_size_allocate(self, _widget: Gtk.Widget, _allocation: Gdk.Rectangle) -> None:
        self._apply_window_shape()

    def _on_button_press(self, _widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button == Gdk.BUTTON_SECONDARY:
            self._show_menu(event)
            return True
        if event.button == Gdk.BUTTON_PRIMARY:
            x, y = self.get_position()
            self._drag_origin = (x, y, event.x_root, event.y_root)
            return True
        return False

    def _on_motion(self, _widget: Gtk.Widget, event: Gdk.EventMotion) -> bool:
        if self._drag_origin is None:
            return False
        x, y, root_x, root_y = self._drag_origin
        self.move(x + round(event.x_root - root_x), y + round(event.y_root - root_y))
        return True

    def _on_button_release(self, _widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button != Gdk.BUTTON_PRIMARY or self._drag_origin is None:
            return False
        self._drag_origin = None
        self._remember_position(save=True)
        return True

    def _remember_position(self, save: bool = False) -> None:
        if self._placing_initially:
            return
        x, y = self.get_position()
        self.settings = update_settings(self.settings, position_x=x, position_y=y)
        if save:
            self._save()

    def _show_menu(self, event: Gdk.EventButton) -> None:
        menu = Gtk.Menu()
        pause = Gtk.MenuItem(label="Resume" if self._paused_elapsed is not None else "Pause")
        pause.connect("activate", lambda _item: self._toggle_pause())
        preferences = Gtk.MenuItem(label="Preferences")
        preferences.connect("activate", lambda _item: self._show_preferences())
        reset = Gtk.MenuItem(label="Reset position")
        reset.connect("activate", lambda _item: self._reset_position())
        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", lambda _item: self.get_application().quit())
        for item in (pause, preferences, reset, Gtk.SeparatorMenuItem(), quit_item):
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)

    def _toggle_pause(self) -> None:
        if self._paused_elapsed is None:
            self._paused_elapsed = self._elapsed()
        else:
            self._started = time.monotonic() - self._paused_elapsed
            self._paused_elapsed = None
        self.queue_draw()

    def _reset_position(self) -> None:
        self.settings = update_settings(self.settings, position_x=None, position_y=None)
        self._placing_initially = True
        self._restore_position()
        self._save()

    def _apply_settings(self, settings: BreathingSettings) -> None:
        previous_fps = self.settings.fps
        previous_size = self.settings.diameter
        self.settings = settings
        self.set_keep_above(settings.keep_above)
        if settings.diameter != previous_size:
            self._last_size = 0
            self.resize(settings.diameter, settings.diameter)
        if settings.fps != previous_fps:
            self._restart_timer()
        self._update_click_through(force=True)
        self.queue_draw()

    def _show_preferences(self) -> None:
        original = self.settings
        original_autostart = autostart_path().exists()
        dialog = Gtk.Dialog(title=f"{APP_NAME} Preferences", transient_for=self, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Save", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        grid = Gtk.Grid(column_spacing=12, row_spacing=10, margin=16)
        dialog.get_content_area().add(grid)

        controls: dict[str, Gtk.Widget] = {}

        def add_spin(row: int, key: str, label: str, low: float, high: float, step: float, digits: int) -> None:
            grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            control = Gtk.SpinButton.new_with_range(low, high, step)
            control.set_digits(digits)
            control.set_value(float(getattr(self.settings, key)))
            controls[key] = control
            grid.attach(control, 1, row, 1, 1)

        add_spin(0, "diameter", "Diameter (px)", 120, 1000, 20, 0)
        add_spin(1, "inhale", "Inhale (seconds)", 1, 20, 0.5, 1)
        add_spin(2, "hold_full", "Hold full (seconds)", 0, 20, 0.5, 1)
        add_spin(3, "exhale", "Exhale (seconds)", 1, 30, 0.5, 1)
        add_spin(4, "hold_empty", "Hold empty (seconds)", 0, 20, 0.5, 1)
        add_spin(5, "opacity", "Circle opacity", 0.10, 1.0, 0.05, 2)

        grid.attach(Gtk.Label(label="Animation rate", xalign=0), 0, 6, 1, 1)
        fps = Gtk.ComboBoxText()
        for value in (12, 24, 30):
            fps.append(str(value), f"{value} FPS")
        fps.set_active_id(str(self.settings.fps))
        controls["fps"] = fps
        grid.attach(fps, 1, 6, 1, 1)

        keep_above = Gtk.CheckButton(label="Always on top")
        keep_above.set_active(self.settings.keep_above)
        controls["keep_above"] = keep_above
        grid.attach(keep_above, 0, 7, 2, 1)
        click_through = Gtk.CheckButton(label="Click through (hold Ctrl to interact)")
        click_through.set_active(self.settings.click_through)
        controls["click_through"] = click_through
        grid.attach(click_through, 0, 8, 2, 1)
        autostart = Gtk.CheckButton(label="Start automatically after login")
        autostart.set_active(original_autostart)
        grid.attach(autostart, 0, 9, 2, 1)

        if not self.composited:
            notice = Gtk.Label(
                label="XFCE compositing is off. The circular shape still works, but translucent rings require compositing.",
                xalign=0,
                wrap=True,
            )
            notice.get_style_context().add_class("warning")
            grid.attach(notice, 0, 10, 2, 1)

        def collect() -> BreathingSettings:
            changes = {
                key: control.get_value() for key, control in controls.items() if isinstance(control, Gtk.SpinButton)
            }
            changes["fps"] = int(fps.get_active_id() or self.settings.fps)
            changes["keep_above"] = keep_above.get_active()
            changes["click_through"] = click_through.get_active()
            return update_settings(self.settings, **changes)

        def changed(_control: Gtk.Widget) -> None:
            self._apply_settings(collect())

        for control in controls.values():
            signal = "changed" if isinstance(control, Gtk.ComboBoxText) else "toggled" if isinstance(control, Gtk.CheckButton) else "value-changed"
            control.connect(signal, changed)

        dialog.show_all()
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            self._apply_settings(collect())
            try:
                set_autostart(autostart.get_active())
                self._save()
            except OSError as error:
                self._show_error(f"Could not save preferences: {error}")
        else:
            self._apply_settings(original)
            if autostart_path().exists() != original_autostart:
                try:
                    set_autostart(original_autostart)
                except OSError:
                    pass
        dialog.destroy()

    def _save(self) -> None:
        try:
            save_settings(self.settings)
        except OSError as error:
            self._show_error(f"Could not save configuration: {error}")

    def _show_error(self, message: str) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE,
            text=message,
        )
        dialog.run()
        dialog.destroy()

    def _on_delete(self, _widget: Gtk.Widget, _event: Gdk.Event) -> bool:
        self._remember_position(save=True)
        self.get_application().quit()
        return True


class BreatheAlongApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window: BreathingWindow | None = None

    def do_activate(self) -> None:
        if self.window is None:
            self.window = BreathingWindow(self)
            self.window.show_widget()
        else:
            self.window.present()


def main() -> int:
    application = BreatheAlongApplication()
    return application.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
