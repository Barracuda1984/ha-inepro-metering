"""The example dashboards must match what scripts/dashboards.py generates."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent.parent
_spec = importlib.util.spec_from_file_location("dashboards", ROOT / "scripts" / "dashboards.py")
dashboards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dashboards)


@pytest.mark.parametrize("lang", list(dashboards.TEXT))
def test_dashboard_is_up_to_date(lang: str) -> None:
    """Run `.venv/bin/python scripts/dashboards.py` when this fails."""
    path = ROOT / "homeassistant" / f"dashboard_{lang}.yaml"
    assert yaml.safe_load(path.read_text(encoding="utf-8")) == dashboards.build(lang)


def test_dashboard_entity_ids() -> None:
    """Spot-check the slugified IDs against a real Czech install."""
    text = (ROOT / "homeassistant" / "dashboard_cs.yaml").read_text(encoding="utf-8")
    assert "sensor.pro380_mod_12345678_vykon_l1" in text
    assert "sensor.pro380_mod_12345678_energie_odber_t2" in text
    assert "button.pro380_mod_12345678_vynulovat_resetovatelny_citac_energie" in text
