"""Every sensor and selector option must have a translation in every language."""
from __future__ import annotations

import json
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
