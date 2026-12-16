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
