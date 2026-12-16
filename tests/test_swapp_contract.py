"""SWAPP sözleşmesi: mesaj ve katalog biçimi SWAPP'ın `plants/core` modülüyle aynı mı?

SWAPP deposu yanında duruyorsa onun koduyla birebir karşılaştırılır:

    SWAPP_DIR=../watt2work-swapp uv run pytest tests/test_swapp_contract.py
"""

import dataclasses
import importlib.util
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from plants.core import Sample, SignalSpec

MESSAGE_KEYS = {
    "site_id", "source", "equipment_id", "signal", "epoch", "record_id",
    "revision", "source_time", "value", "unit", "quality",
}  # fmt: skip
SAMPLE = Sample(
    "trf-a", "transformer-1", "top_oil_temperature", datetime(2026, 7, 1, 12, tzinfo=UTC), 71.23456, "°C"
)


def test_message_has_exactly_the_swapp_fields():
    message = SAMPLE.to_swapp("sim", "e1")
    assert set(message) == MESSAGE_KEYS
    assert message["record_id"] == "e1:transformer-1:top_oil_temperature:1782907200"
    assert message["value"] == 71.2346


def _swapp_module(name):
    root = os.environ.get("SWAPP_DIR")
    if not root:
        pytest.skip("SWAPP_DIR tanımlı değil; SWAPP koduyla karşılaştırma atlandı")
    path = Path(root) / "plants" / "core" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"swapp_core_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fields(cls):
    return [(f.name, f.default) for f in dataclasses.fields(cls)]


def test_sample_matches_swapp():
    theirs = _swapp_module("samples").Sample
    assert _fields(Sample) == _fields(theirs)
    copy = theirs(*(getattr(SAMPLE, f.name) for f in dataclasses.fields(Sample)))
    assert SAMPLE.to_swapp("sim", "e1", 2) == copy.to_swapp("sim", "e1", 2)


def test_signal_spec_matches_swapp():
    module = _swapp_module("catalog")
    assert _fields(SignalSpec) == _fields(module.SignalSpec)
    from plants.core.catalog import KINDS

    assert module.KINDS == KINDS


def test_ar1_matches_swapp():
    import random

    from plants.core import AR1

    theirs = _swapp_module("noise").AR1(random.Random(7), 0.4, 0.85)
    ours = AR1(random.Random(7), 0.4, 0.85)
    for dt in (600, 600, 60, 1, 3600, 600):
        assert ours.step(dt) == theirs.step(dt)


def test_scenarios_match_swapp():
    import sys
    from datetime import timedelta

    from plants.core import scenarios as ours

    samples_module = _swapp_module("samples")
    # SWAPP'ın senaryo modülü `.samples` içe aktarır: aynı paket altında yüklenmesi gerekir.
    sys.modules.setdefault("swapp_core", type(sys)("swapp_core"))
    sys.modules["swapp_core.samples"] = samples_module
    root = Path(os.environ["SWAPP_DIR"]) / "plants" / "core" / "scenarios.py"
    spec = importlib.util.spec_from_file_location("swapp_core.scenarios", root)
    theirs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(theirs)

    t0 = datetime(2026, 7, 1, tzinfo=UTC)
    hour = timedelta(hours=1)
    stream = [
        Sample("trf-a", eq, sig, t0 + i * hour / 6, 50.0 + i * 0.3, "°C")
        for i in range(60)
        for eq, sig in (("transformer-1", "top_oil_temperature"), ("ambient-1", "air_temperature"))
    ]

    def build(m):
        return [
            m.SensorDrift("transformer-1", "top_oil_temperature", t0 + hour, 3 * hour, 2.0),
            m.StuckSensor("transformer-1", "top_oil_temperature", t0 + 5 * hour, 2 * hour),
            m.DataGap(t0 + 8 * hour, hour, "ambient-1"),
            m.Degradation("transformer-1", t0 + 2 * hour, hour, {"top_oil_temperature": 3.0}, hour),
        ]

    for a, b in zip(build(ours), build(theirs), strict=True):
        assert type(a).__name__ == type(b).__name__ and a.kind == b.kind
        assert [a.apply(s) for s in stream] == [b.apply(s) for s in stream]
        assert a.label() == b.label()
