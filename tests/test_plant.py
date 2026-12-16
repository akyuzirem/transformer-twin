from datetime import UTC, datetime, timedelta

import pytest

from plants.core import run
from plants.trf import TransformerPlant

START = datetime(2026, 7, 1, tzinfo=UTC)


def _day(step_minutes):
    plant = TransformerPlant.preset("trf-a", START)
    return plant, list(run(plant, START, START + timedelta(days=1), timedelta(minutes=step_minutes)))


def test_every_step_reports_every_catalog_signal():
    plant, samples = _day(10)
    catalog = {(s.equipment_id, s.signal): s for s in plant.catalog()}
    assert len(samples) == 144 * len(catalog)
    for sample in samples:
        spec = catalog[(sample.equipment_id, sample.signal)]
        assert sample.unit == spec.unit
        assert sample.derived == (spec.kind == "derived")


def test_messages_are_unique_and_in_utc():
    _, samples = _day(10)
    messages = [s.to_swapp("sim", "deneme") for s in samples]
    assert len({m["record_id"] for m in messages}) == len(messages)
    assert all(m["source_time"].endswith("+00:00") for m in messages)


def test_result_does_not_depend_on_reporting_step():
    # 10 dakikada bir rapor eden benzetici, içeride 1 dakikalık adımla ilerler.
    _, coarse = _day(10)
    _, fine = _day(1)
    pick = {(s.source_time, s.signal): s.value for s in fine}
    for s in coarse:
        assert s.value == pytest.approx(pick[(s.source_time, s.signal)], abs=1e-9)


def test_hot_spot_is_above_top_oil():
    _, samples = _day(10)
    by_time = {}
    for s in samples:
        by_time.setdefault(s.source_time, {})[s.signal] = s.value
    assert all(v["hot_spot_temperature"] > v["top_oil_temperature"] for v in by_time.values())
