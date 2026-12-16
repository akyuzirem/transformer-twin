"""Python modeli ile sayfadaki (index.html) hesabın karşılaştırması.

Karşılaştırma verisi `node scripts/js-reference.mjs` ile sayfanın kendi kodundan üretilir.
"""

import json
from pathlib import Path

import pytest

from plants.trf.daily import periodic_day
from plants.trf.thermal import onan_defaults

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "js_reference.json").read_text())
STEP = FIXTURE["minutes_per_point"]
PAPER = {"kraft": "kraft", "tu": "upgraded"}


def _python(case):
    p = onan_defaults(case["kva"], case["p0"], case["pk"], case["dor"], case["dhr"])
    return periodic_day(p, case["prof"], case["peak"] / 100, case["amb"], case["swing"], PAPER[case["paper"]])


def _name(case):
    return f"{case['kva']}kVA-{case['prof']}-{case['peak']}-salinim{case['swing']}"


CONSTANT = [c for c in FIXTURE["cases"] if c["swing"] == 0]
SWINGING = [c for c in FIXTURE["cases"] if c["swing"] != 0]


@pytest.mark.parametrize("case", CONSTANT, ids=_name)
def test_same_result_as_page_with_constant_ambient(case):
    day = _python(case)
    for key, ours in (("o", day.theta_o), ("h", day.theta_h), ("a", day.theta_a)):
        assert ours[::STEP] == pytest.approx(case[key], abs=1e-5), key
    assert day.max_h == pytest.approx(case["max_h"], abs=1e-5)
    assert day.loss_of_life_h == pytest.approx(case["loss_of_life_h"], rel=1e-5)


@pytest.mark.parametrize("case", SWINGING, ids=_name)
def test_page_passes_ambient_swing_to_oil_without_delay(case):
    # Bilinen fark: sayfa ortamdaki salınımı üst yağa gecikmesiz ekliyor, standart ise τo ile süzüyor.
    # Ortam aynı; üst yağ farkı salınımın genliğini aşamaz ve sıfır da değildir.
    day = _python(case)
    assert day.theta_a[::STEP] == pytest.approx(case["a"], abs=1e-5)
    diff = max(abs(a - b) for a, b in zip(day.theta_o[::STEP], case["o"], strict=True))
    assert 0.5 < diff < case["swing"]
