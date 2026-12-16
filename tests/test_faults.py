"""Fizikli arızaların etkisi kuramla karşılaştırılır."""

from datetime import UTC, datetime, timedelta

import pytest

from plants.trf import CoolingDegradation, Overload, TransformerPlant, simulate
from plants.trf.model import Rating

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
RATING = Rating(kva=1000, lv_voltage=400, p0=693, pk=7600)


def _flat(faults=(), days=4):
    # Düz yük ve sabit ortam: arızanın etkisi tek başına görünür.
    plant = TransformerPlant("t", START, RATING, "flat", 0.8, 25.0, realism=None, faults=faults)
    plant.profile_inputs = lambda at: (0.8, 25.0)
    return plant, simulate(plant, START, START + days * DAY, timedelta(minutes=10))


def test_cooling_degradation_raises_top_oil_by_the_expected_rise():
    fault = CoolingDegradation(START + DAY, ramp=timedelta(hours=6), factor=1.2, hold=3 * DAY)
    plant, faulty = _flat((fault,))
    _, healthy = _flat()
    rise = plant.true_params.top_oil_rise(0.8)
    # Dengeye ulaşınca üst yağ artışı ısıl dirençle aynı oranda büyür: (1,2 − 1)·Δθou.
    assert faulty.truth[-1].top_oil - healthy.truth[-1].top_oil == pytest.approx(0.2 * rise, abs=0.05)
    assert faulty.truth[-1].cooling_factor == pytest.approx(1.2)
    assert faulty.labels[0]["kind"] == "cooling_degradation"


def test_cooling_degradation_also_slows_the_oil():
    # Isıl direnç artınca zaman sabiti de artar: aynı yük basamağına yanıt daha yavaştır.
    plant = TransformerPlant("t", START, RATING, "flat", 0.8, 25.0, realism=None)
    tau = plant.true_params.k11 * plant.true_params.tau_o
    fault = CoolingDegradation(START, ramp=timedelta(0), factor=1.5, hold=10 * DAY)
    p, r = _flat((fault,), days=2)
    # t = 0'da direnç birden %50 artar; yağ yeni dengesine 1,5·τ zaman sabitiyle gider.
    start_o, end_o = r.truth[0].top_oil, r.truth[-1].top_oil
    at_tau = r.truth[round(1.5 * tau / 10)].top_oil
    assert (at_tau - start_o) / (end_o - start_o) == pytest.approx(1 - 2.718281828**-1, abs=0.02)


def test_overload_raises_load_only_inside_its_window():
    fault = Overload(START + DAY, timedelta(hours=3), 1.35)
    _, r = _flat((fault,), days=2)
    inside = [t.load_factor for t in r.truth if fault.start < t.at < fault.end]
    outside = [t.load_factor for t in r.truth if not fault.start <= t.at < fault.end]
    assert set(round(k, 9) for k in inside) == {round(0.8 * 1.35, 9)}
    assert set(round(k, 9) for k in outside) == {0.8}


def test_winding_resistance_raises_losses_when_hot():
    # Gerçek dünyada yük kaybı sargı sıcaklığıyla artar; 75 °C'nin üstünde ideal modelden sıcak çıkar.
    def hottest(realism):
        p = TransformerPlant("t", START, RATING, "flat", 1.2, 40.0, seed=0, realism=realism)
        p.true_params = p.nominal_params  # yalnızca direnç etkisini karşılaştırmak için
        p.thermal.p = p.nominal_params
        p.load_noise = p.weather_noise = None
        p.profile_inputs = lambda at: (1.2, 40.0)
        return simulate(p, START, START + 2 * DAY, timedelta(minutes=10)).truth[-1].hot_spot

    from plants.trf import Realism

    assert hottest(Realism()) > hottest(None) + 1.0
