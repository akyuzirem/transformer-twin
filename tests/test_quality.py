"""Veri kalitesi ön denetimi: donan sensör. Olasılık formülü bağımsız Monte Carlo ile, karar benzeticiyle."""

import math
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from plants.core import StuckSensor
from plants.trf import TransformerPlant, simulate
from twin.trf import Observations, observations
from twin.trf.monitor import LiveMonitor, Monitor
from twin.trf.quality import StuckCheck, repeat_probability

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
OIL = ("transformer-1", "top_oil_temperature")
FREEZE = START + 11 * DAY + 3 * HOUR  # gece: sıcaklık yavaş değişir, sağlam sensör de sık tekrarlar


@pytest.mark.parametrize("d,s", [(0.0, 0.03), (0.0, 0.1), (0.04, 0.05), (0.12, 0.08), (0.3, 0.1)])
def test_repeat_probability_matches_monte_carlo(d, s):
    """Okuma = yuvarla((θ + gürültü)/q)·q; bin içindeki konum düzgün, fark N(d, s²)."""
    rng = np.random.default_rng(1)
    q, n = 0.1, 400_000
    theta = rng.uniform(0, 100, n)
    first = theta + rng.normal(0, s / math.sqrt(2), n)
    second = theta + d + rng.normal(0, s / math.sqrt(2), n)
    same = np.round(first / q) == np.round(second / q)
    assert repeat_probability(np.array([d]), s, q)[0] == pytest.approx(same.mean(), abs=0.004)


def test_spread_is_learned_from_independent_noise():
    rng = np.random.default_rng(2)
    n, sigma, q = 5000, 0.06, 0.1
    theta = 50 + np.cumsum(rng.normal(0, 0.01, n))
    reading = np.round((theta + rng.normal(0, sigma, n)) / q) * q
    obs = Observations(
        [START + i * timedelta(minutes=10) for i in range(n)],
        np.arange(n) * 10.0,
        np.full(n, 0.5),
        np.full(n, 20.0),
        reading,
        np.zeros(n, dtype=int),
    )

    # Beklenen değişim sıfır verilir: θ'nin kendi yavaş değişimi (0,01 K) yayılıma eklenir.
    chk = StuckCheck.from_changes(np.zeros(n), obs)
    assert chk.spread == pytest.approx(math.hypot(sigma * math.sqrt(2), 0.01), rel=0.08)


@pytest.fixture(scope="module")
def frozen():
    plant = TransformerPlant.preset("trf-a", START, seed=4)
    r = simulate(
        plant, START, START + 13 * DAY, timedelta(minutes=10), (StuckSensor(*OIL, FREEZE, 6 * HOUR),)
    )
    obs = observations(r.samples, plant.rating.lv_current)
    monitor = Monitor.fit(obs.window(START + 2 * DAY, START + 10 * DAY), plant.nominal_params)
    return plant, r.samples, obs, monitor


def test_stuck_sensor_is_withheld_and_not_blamed_on_cooling(frozen):
    _, _, obs, monitor = frozen
    a = monitor.assess(obs.window(START + 10 * DAY, START + 13 * DAY), draws=20)
    hours = np.array([(t - FREEZE) / HOUR for t in a.excluded])
    assert len(hours) >= 0.7 * 36  # 6 saatin (36 ölçüm) çoğu ayrıldı
    assert hours.min() >= 0 and hours.max() < 6  # donma dışında hiçbir ölçüm ayrılmadı
    assert hours.min() < 1.5  # en geç 1,5 saatte yakalandı
    assert not a.verdict.any()  # eskiden "soğutma" diye açıklanıyordu (4. rapor)


def test_live_withholds_the_same_samples(frozen):
    plant, samples, obs, monitor = frozen
    watch = (START + 10 * DAY, START + 13 * DAY)
    batch = monitor.assess(obs.window(*watch), draws=20)
    live = LiveMonitor(monitor, plant.rating.lv_current, draws=20)
    excluded, times, at = [], [], watch[0]
    edge = watch[0] + DAY
    while at < watch[1]:
        chunk = [s for s in samples if at <= s.source_time < edge]
        result = live.update(chunk)
        if result is not None:
            excluded += result.excluded
            times += result.times
        at, edge = edge, min(watch[1], edge + 20 * timedelta(minutes=10))
    assert excluded == batch.excluded
    assert times == batch.times
