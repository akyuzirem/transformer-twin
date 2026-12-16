"""Birim denetimi: modelin içindeki elle yazılmış dönüşümler `pint` ile yeniden hesaplanır."""

import math

import pint
import pytest

from plants.trf.model import Rating
from plants.trf.thermal import onan_defaults

u = pint.UnitRegistry()


def test_rated_current():
    r = Rating(kva=1000, lv_voltage=400, p0=693, pk=7600)
    current = (1000 * u.kVA / (math.sqrt(3) * 400 * u.V)).to(u.A)
    assert r.lv_current == pytest.approx(current.magnitude)


def test_loss_ratio_is_dimensionless():
    ratio = (7600 * u.W) / (693 * u.W)
    assert ratio.dimensionless
    assert onan_defaults(1000, 693, 7600).R == pytest.approx(ratio.magnitude)


def test_euler_factor_is_dimensionless():
    p = onan_defaults(6300, 3340, 38700)
    factor = (1 * u.minute) / (p.k11 * p.tau_o * u.minute)
    assert factor.dimensionless and factor.magnitude < 1
