import json

import pytest

from breathing_core import (
    BreathingSettings,
    breath_amount,
    load_settings,
    save_settings,
    update_settings,
    validate_settings,
)


def test_default_cycle_boundaries():
    settings = BreathingSettings()
    assert breath_amount(0, settings) == pytest.approx(0)
    assert breath_amount(2, settings) == pytest.approx(0.5)
    assert breath_amount(4, settings) == pytest.approx(1)
    assert breath_amount(8, settings) == pytest.approx(0.5)
    assert breath_amount(12, settings) == pytest.approx(0)


def test_holds_and_cycle_wrap():
    settings = BreathingSettings(inhale=2, hold_full=3, exhale=2, hold_empty=3)
    assert breath_amount(3, settings) == pytest.approx(1)
    assert breath_amount(6, settings) == pytest.approx(0.5)
    assert breath_amount(8, settings) == pytest.approx(0)
    assert breath_amount(10, settings) == pytest.approx(0)
    assert breath_amount(11, settings) == pytest.approx(0.5)


def test_validation_repairs_fields_independently_and_clamps_ranges():
    settings = validate_settings({
        "diameter": 5000,
        "inhale": "bad",
        "hold_full": -2,
        "exhale": 9,
        "hold_empty": float("inf"),
        "opacity": 0,
        "fps": 99,
        "keep_above": "yes",
        "click_through": "yes",
        "position_x": "42",
        "position_y": False,
    })
    assert settings.diameter == 1000
    assert settings.inhale == 4
    assert settings.hold_full == 0
    assert settings.exhale == 9
    assert settings.hold_empty == 0
    assert settings.opacity == pytest.approx(0.1)
    assert settings.fps == 24
    assert settings.keep_above is True
    assert settings.click_through is False
    assert settings.position_x == 42
    assert settings.position_y is None


def test_invalid_document_uses_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("not json", encoding="utf-8")
    assert load_settings(path) == BreathingSettings()


def test_save_round_trip_and_no_temporary_file(tmp_path):
    path = tmp_path / "nested" / "config.json"
    expected = update_settings(BreathingSettings(), diameter=612, fps=30, position_x=-100)
    save_settings(expected, path)
    assert load_settings(path) == expected
    assert json.loads(path.read_text(encoding="utf-8"))["diameter"] == 612
    assert list(path.parent.iterdir()) == [path]


def test_update_ignores_unknown_fields():
    original = BreathingSettings()
    assert update_settings(original, unknown="value") == original
