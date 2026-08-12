"""Pure timing and configuration support for the Breathe Along widget."""

from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BreathingSettings:
    diameter: int = 480
    inhale: float = 4.0
    hold_full: float = 0.0
    exhale: float = 8.0
    hold_empty: float = 0.0
    opacity: float = 0.82
    fps: int = 24
    keep_above: bool = True
    click_through: bool = False
    position_x: int | None = None
    position_y: int | None = None


LIMITS: dict[str, tuple[float, float]] = {
    "diameter": (120, 1000),
    "inhale": (1, 20),
    "hold_full": (0, 20),
    "exhale": (1, 30),
    "hold_empty": (0, 20),
    "opacity": (0.10, 1.0),
}
VALID_FPS = (12, 24, 30)


def _number(value: Any, default: float, low: float, high: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return min(high, max(low, number))


def _optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def validate_settings(raw: Any) -> BreathingSettings:
    """Return settings with each malformed field independently repaired."""
    defaults = BreathingSettings()
    if not isinstance(raw, dict):
        return defaults

    diameter = int(_number(raw.get("diameter"), defaults.diameter, *LIMITS["diameter"]))
    inhale = _number(raw.get("inhale"), defaults.inhale, *LIMITS["inhale"])
    hold_full = _number(raw.get("hold_full"), defaults.hold_full, *LIMITS["hold_full"])
    exhale = _number(raw.get("exhale"), defaults.exhale, *LIMITS["exhale"])
    hold_empty = _number(raw.get("hold_empty"), defaults.hold_empty, *LIMITS["hold_empty"])
    opacity = _number(raw.get("opacity"), defaults.opacity, *LIMITS["opacity"])
    fps_raw = raw.get("fps", defaults.fps)
    try:
        fps_number = int(fps_raw) if not isinstance(fps_raw, bool) else defaults.fps
    except (TypeError, ValueError, OverflowError):
        fps_number = defaults.fps
    fps = fps_number if fps_number in VALID_FPS else defaults.fps
    keep_above = raw.get("keep_above", defaults.keep_above)
    if not isinstance(keep_above, bool):
        keep_above = defaults.keep_above
    click_through = raw.get("click_through", defaults.click_through)
    if not isinstance(click_through, bool):
        click_through = defaults.click_through

    return BreathingSettings(
        diameter=diameter,
        inhale=inhale,
        hold_full=hold_full,
        exhale=exhale,
        hold_empty=hold_empty,
        opacity=opacity,
        fps=fps,
        keep_above=keep_above,
        click_through=click_through,
        position_x=_optional_int(raw.get("position_x")),
        position_y=_optional_int(raw.get("position_y")),
    )


def breath_amount(elapsed: float, settings: BreathingSettings) -> float:
    """Return expansion from 0.0 to 1.0 for a monotonic elapsed time."""
    total = settings.inhale + settings.hold_full + settings.exhale + settings.hold_empty
    if total <= 0 or not math.isfinite(elapsed):
        return 0.0
    point = max(0.0, elapsed) % total
    if point < settings.inhale:
        progress = point / settings.inhale
        return 0.5 - 0.5 * math.cos(math.pi * progress)
    point -= settings.inhale
    if point < settings.hold_full:
        return 1.0
    point -= settings.hold_full
    if point < settings.exhale:
        progress = point / settings.exhale
        return 0.5 + 0.5 * math.cos(math.pi * progress)
    return 0.0


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "breathe-along" / "config.json"


def load_settings(path: Path | None = None) -> BreathingSettings:
    target = path or config_path()
    try:
        with target.open(encoding="utf-8") as handle:
            return validate_settings(json.load(handle))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return BreathingSettings()


def save_settings(settings: BreathingSettings, path: Path | None = None) -> None:
    """Atomically persist settings so interruption cannot truncate the file."""
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".config-", dir=target.parent, text=True)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(asdict(settings), handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, target)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def update_settings(settings: BreathingSettings, **changes: Any) -> BreathingSettings:
    """Apply changes through the same validation used for on-disk data."""
    values = asdict(settings)
    known = {field.name for field in fields(BreathingSettings)}
    values.update({key: value for key, value in changes.items() if key in known})
    return validate_settings(values)
