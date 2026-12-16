"""Isıl modelin doğrulanması: denge, analitik çözüm, yakınsama ve kararlılık."""

import math

import pytest

from plants.trf.thermal import OilThermal, onan_defaults, steady_state, step_response

DIST = onan_defaults(1000, 693, 7600)  # dağıtım trafosu, k21 = 1
POWER = onan_defaults(6300, 3340, 38700)  # orta güç trafosu, k21 = 2


@pytest.mark.parametrize("p", [DIST, POWER])
def test_rated_load_gives_rated_rises(p):
    theta_o, theta_h = steady_state(p, 1.0, 20.0)
    assert theta_o == pytest.approx(20.0 + p.delta_theta_or)
    assert theta_h == pytest.approx(20.0 + p.delta_theta_or + p.hgr)


@pytest.mark.parametrize("p", [DIST, POWER])
def test_steady_state_does_not_move(p):
    m = OilThermal.steady(p, 0.8, 25.0)
    before = (m.theta_o, m.theta_h)
    for _ in range(600):
        m.step(0.8, 25.0, 1.0)
    assert (m.theta_o, m.theta_h) == pytest.approx(before, abs=1e-9)


def test_more_load_is_hotter():
    temps = [steady_state(POWER, k / 10, 25.0)[1] for k in range(0, 16)]
    assert temps == sorted(temps)


def _max_error(p, h, K0=0.5, K1=1.3, minutes=600):
    m = OilThermal.steady(p, K0, 25.0, max_substep=h)
    worst = 0.0
    for t in range(1, minutes + 1):
        m.step(K1, 25.0, 1.0)
        exact_o, exact_h = step_response(p, K0, K1, 25.0, t)
        worst = max(worst, abs(m.theta_o - exact_o), abs(m.theta_h - exact_h))
    return worst


@pytest.mark.parametrize("p", [DIST, POWER])
def test_matches_analytic_step_response(p):
    # Açık Euler'in bir basamak girişteki en büyük hatası, birinci dereceden terimle A·h/(2τ)·e⁻¹'dir.
    # En hızlı bileşen sargıdır: A, Δθh1'in sıçraması; τ = k22·τw. Ölçülen hata bunu %15'ten çok aşmamalı.
    h, A = 1.0, p.k21 * (p.hot_spot_gradient(1.3) - p.hot_spot_gradient(0.5))
    estimate = A * h / (2 * p.k22 * p.tau_w) * math.exp(-1)
    assert _max_error(p, h) < 1.15 * estimate


@pytest.mark.parametrize("p", [DIST, POWER])
def test_euler_converges_at_first_order(p):
    # Açık Euler birinci derecedendir: adım yarıya inince hata da yaklaşık yarıya iner.
    e1, e2, e3 = _max_error(p, 1.0), _max_error(p, 0.5), _max_error(p, 0.25)
    assert 0.4 < e2 / e1 < 0.6
    assert 0.4 < e3 / e2 < 0.6


def test_hot_spot_overshoots_only_with_k21_above_one():
    def peak_gradient(p):
        m = OilThermal.steady(p, 0.5, 25.0)
        worst = 0.0
        for _ in range(600):
            m.step(1.3, 25.0, 1.0)
            worst = max(worst, m.theta_h - m.theta_o)
        return worst

    # Orta güç trafosunda sargı yağdan önce ısınır: gradyan kısa süre dengedeki değerin üstüne çıkar.
    assert peak_gradient(POWER) > POWER.hot_spot_gradient(1.3) + 1.0
    assert peak_gradient(DIST) <= DIST.hot_spot_gradient(1.3) + 1e-9


def test_long_step_is_split_into_substeps():
    a = OilThermal.steady(POWER, 0.6, 25.0)
    b = OilThermal.steady(POWER, 0.6, 25.0)
    a.step(1.2, 30.0, 10.0)
    for _ in range(10):
        b.step(1.2, 30.0, 1.0)
    assert (a.theta_o, a.theta_h) == pytest.approx((b.theta_o, b.theta_h), abs=1e-12)


def test_substep_above_stability_limit_is_refused():
    # Dağıtım trafosunda en küçük zaman sabiti k22·τw = 8 dk; adım en çok 4 dk olabilir.
    OilThermal.steady(DIST, 1.0, 25.0, max_substep=4.0)
    with pytest.raises(ValueError):
        OilThermal.steady(DIST, 1.0, 25.0, max_substep=4.5)


def test_ambient_reaches_top_oil_with_oil_time_constant():
    # Ortam 10 K yükselince üst yağ hemen değil, k11·τo zaman sabitiyle izler.
    p = POWER
    m = OilThermal.steady(p, 1.0, 20.0)
    tau = p.k11 * p.tau_o
    for _ in range(round(tau)):
        m.step(1.0, 30.0, 1.0)
    rise = m.theta_o - steady_state(p, 1.0, 20.0)[0]
    assert rise == pytest.approx(10 * (1 - math.exp(-1)), abs=0.1)
