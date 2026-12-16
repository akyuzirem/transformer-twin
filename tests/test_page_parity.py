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


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=_name)
def test_same_result_as_page(case):
    day = _python(case)
    for key, ours in (("o", day.theta_o), ("h", day.theta_h), ("a", day.theta_a)):
        assert ours[::STEP] == pytest.approx(case[key], abs=1e-5), key
    assert day.max_h == pytest.approx(case["max_h"], abs=1e-5)
    assert day.loss_of_life_h == pytest.approx(case["loss_of_life_h"], rel=1e-5)
