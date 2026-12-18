"""İzleme zinciri: tek bir açıklama, doğru karar ve SWAPP'a gidecek sinyallerin biçimi."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from plants.core import SensorDrift
from plants.trf import CoolingDegradation, TransformerPlant, simulate
from twin.trf import observations
from twin.trf.hotspot import HotSpotEstimate
from twin.trf.monitor import (
    OUTPUTS,
    STUCK_SIGNAL,
    SUMMARIES,
    VERDICT_SIGNAL,
    VERDICTS,
    Monitor,
    Summarizer,
    _safe_side,
    _verdicts,
    catalog,
    samples,
)

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
EVENT = START + 11 * DAY
OIL = ("transformer-1", "top_oil_temperature")


def _assess(faults=(), scenarios=(), seed=1):
    plant = TransformerPlant.preset("trf-a", START, seed=seed, faults=faults)
    r = simulate(plant, START, START + 16 * DAY, timedelta(minutes=10), scenarios)
    obs = observations(r.samples, plant.rating.lv_current)
    monitor = Monitor.fit(obs.window(START + 2 * DAY, START + 10 * DAY), plant.nominal_params)
    return monitor.assess(obs.window(START + 10 * DAY, START + 16 * DAY), draws=30)


@pytest.fixture(scope="module")
def healthy():
    return _assess()


def test_healthy_stays_quiet(healthy):
    assert not healthy.verdict.any()
    assert abs(healthy.cooling[-1] - 1) < 0.02
    assert np.all(healthy.bias == 0)
    assert np.all(healthy.hot_spot_low <= healthy.hot_spot) and np.all(
        healthy.hot_spot <= healthy.hot_spot_high
    )


def test_cooling_fault_is_explained_by_cooling_only():
    a = _assess(faults=(CoolingDegradation(EVENT, 2 * DAY, 1.10, hold=5 * DAY),))
    assert a.verdict_name(-1) == "sogutma"
    assert a.cooling[-1] == pytest.approx(1.10, abs=0.02)
    assert a.bias[-1] == 0  # panel tek bir açıklama gösterir
    assert a.balance[-1] > 1


def test_sensor_drift_is_explained_by_sensor_only():
    # Aşağı kayma: 10 tohumun 10'unda 2. günden sonra "sensör" (7. rapor). Yukarı kaymada bazı
    # tohumlar bir süre "soğutma" der; bu güvenli taraftadır ve raporda ayrıca ölçülür.
    a = _assess(scenarios=(SensorDrift(*OIL, EVENT, 5 * DAY, rate_per_day=-0.5),))
    assert a.verdict_name(-1) == "sensor"
    assert a.bias[-1] == pytest.approx(-2.5, abs=0.6)
    assert a.cooling[-1] == 1
    assert a.balance[-1] < -1
    # Sıcak nokta kaymış ölçümün değil, ayıklanmış üst yağın üstüne kurulur.
    assert a.top_oil[-1] > a.measured_top_oil[-1] + 1.5


def test_samples_cover_the_catalog(healthy):
    out = samples("trf-a", healthy) + Summarizer("trf-a").add(healthy)
    specs = {s.signal: s for s in catalog()}
    every = {n for n, *_ in OUTPUTS} | {VERDICT_SIGNAL, STUCK_SIGNAL}
    assert {s.signal for s in out} == set(specs) == every | {n for n, *_ in SUMMARIES}
    assert len(out) - len(healthy.excluded) >= len(healthy.times) * len(every)
    assert not healthy.excluded  # sağlıklı sensör donmuş sayılmaz
    for s in out:
        assert s.unit == specs[s.signal].unit != ""  # SWAPP boş birimi reddeder
        assert s.derived and np.isfinite(s.value)
    assert specs[VERDICT_SIGNAL].states == VERDICTS
    message = out[0].to_swapp(source="trf-twin", epoch="e1")
    assert message["equipment_id"] == "transformer-1"


def test_sensor_verdict_that_lowers_the_hot_spot_needs_stronger_evidence():
    """Sensör yüksek okuyor (b > 0) derse sıcak nokta düşer: 10:1 yetmez, 100:1 gerekir."""
    detected = np.ones(4, dtype=bool)
    lead = -np.array([0.5, 1.5, 3.0, 5.0])  # soğutma − sensör, log
    worse = np.ones(4, dtype=bool)
    up = _verdicts(detected, lead, np.full(4, 1.0), worse)
    down = _verdicts(detected, lead, np.full(4, -1.0), worse)
    names = {v: k for k, v in VERDICTS.items()}
    assert [names[v] for v in up] == ["belirsiz", "belirsiz", "belirsiz", "sensor"]
    assert [names[v] for v in down] == ["belirsiz", "belirsiz", "sensor", "sensor"]
    assert (_verdicts(~detected, lead, np.ones(4), worse) == VERDICTS["yok"]).all()
    assert (_verdicts(detected, -lead, np.ones(4), worse) >= VERDICTS["belirsiz"]).all()


def test_cooling_verdict_needs_cooling_to_get_worse():
    """Kanıt soğutma açıklamasını öne çıkarsa da ısıl direnç artmadıysa (düşük okuyan sensörü
    "soğutma iyileşti" diye açıklıyorsa) "soğutma bozuluyor" denmez: karar belirsizdir."""
    detected = np.ones(3, dtype=bool)
    lead = np.array([3.0, 3.0, 3.0])  # soğutma açıklaması 10:1'in üstünde önde
    worse = np.array([True, False, False])
    names = {v: k for k, v in VERDICTS.items()}
    got = [names[v] for v in _verdicts(detected, lead, np.zeros(3), worse)]
    assert got == ["sogutma", "belirsiz", "belirsiz"]


def test_undecided_reports_the_hotter_explanation_and_both_ranges():
    est = lambda m, lo, hi: HotSpotEstimate([], np.array(m), np.array(lo), np.array(hi))  # noqa: E731
    cooling = est([80.0, 80.0, 80.0], [76.0, 76.0, 76.0], [84.0, 84.0, 84.0])
    sensor = est([77.0, 83.0, 77.0], [74.0, 79.0, 74.0], [80.0, 86.0, 80.0])
    verdict = np.array([VERDICTS["belirsiz"], VERDICTS["belirsiz"], VERDICTS["sensor"]])
    hs, use_sensor = _safe_side(verdict, cooling, sensor)
    assert use_sensor.tolist() == [False, True, True]
    assert hs["median"].tolist() == [80.0, 83.0, 77.0]
    assert hs["low"].tolist() == [74.0, 76.0, 74.0]  # belirsizken iki aralığın birleşimi
    assert hs["high"].tolist() == [84.0, 86.0, 80.0]


def test_a_change_too_small_to_matter_is_not_an_event():
    """0,06 K/gün kayma 5 günde 0,3 K: ikiz istatistik olarak görüyor, ama etkisi B sınıfı toleransını
    (0,3 K) %90 güvenle aşmadığı için olay sayılmaz."""
    plant = TransformerPlant.preset("trf-a", START, seed=1)
    scen = (SensorDrift(*OIL, EVENT, 5 * DAY, rate_per_day=0.06),)
    r = simulate(plant, START, START + 16 * DAY, timedelta(minutes=10), scen)
    obs = observations(r.samples, plant.rating.lv_current)
    monitor = Monitor.fit(obs.window(START + 2 * DAY, START + 10 * DAY), plant.nominal_params)
    window = obs.window(START + 10 * DAY, START + 16 * DAY)
    assert not monitor.assess(window, draws=5).verdict.any()
    eager = replace(monitor, min_rise=float("-inf"), min_bias=float("-inf"))
    assert eager.assess(window, draws=5).verdict.any()
