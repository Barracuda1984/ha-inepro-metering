"""Every sensor and selector option must have a translation in every language."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from custom_components.inepro_metering.const import (
    FRAMERS,
    MODELS,
    PARITIES,
    TARIFF_MAP,
)
from custom_components.inepro_metering.sensor import (
    INFO_DESCRIPTIONS,
    SENSOR_DESCRIPTIONS,
)

ROOT = Path(__file__).parent.parent / "custom_components" / "inepro_metering"
FILES = [ROOT / "strings.json", *sorted((ROOT / "translations").glob("*.json"))]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_translation_complete(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    sensors = data["entity"]["sensor"]
    for desc in (*SENSOR_DESCRIPTIONS, *INFO_DESCRIPTIONS):
        assert desc.translation_key in sensors, desc.translation_key
    assert set(sensors["tariff"]["state"]) == set(TARIFF_MAP.values())
    assert set(data["selector"]["framer"]["options"]) == set(FRAMERS)
    assert set(data["selector"]["model"]["options"]) == set(MODELS)
    assert set(data["selector"]["parity"]["options"]) == set(PARITIES)
    steps = data["config"]["step"]
    for step in ("network", "serial", "reconfigure_network", "reconfigure_serial"):
        assert step in steps, step
    assert set(steps["user"]["menu_options"]) == {"network", "serial"}


def test_strings_match_english() -> None:
    assert json.loads((ROOT / "strings.json").read_text()) == json.loads(
        (ROOT / "translations" / "en.json").read_text()
    )


def _leaves(data: dict, prefix: str = "") -> dict[str, str]:
    """Flatten nested strings to {"a.b.c": text}."""
    out: dict[str, str] = {}
    for key, value in data.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_leaves(value, f"{path}."))
        else:
            out[path] = value
    return out


@pytest.mark.parametrize(
    "path", sorted((ROOT / "translations").glob("*.json")), ids=lambda p: p.name
)
def test_same_keys_and_placeholders_as_english(path: Path) -> None:
    """No missing or stale keys, and placeholders like {error} are kept."""
    english = _leaves(json.loads((ROOT / "strings.json").read_text(encoding="utf-8")))
    other = _leaves(json.loads(path.read_text(encoding="utf-8")))
    assert set(other) == set(english)
    for key, text in english.items():
        for placeholder in re.findall(r"\{\w+\}", text):
            assert placeholder in other[key], (key, placeholder)
