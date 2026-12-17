"""Canlı izleme: parça parça işlenen ölçümler toplu hesapla aynı sonucu vermeli."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from plants.trf import CoolingDegradation, TransformerPlant, simulate
from twin.trf import observations, run_filter
from twin.trf.monitor import LiveMonitor, Monitor

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
EVENT = START + 11 * DAY


@pytest.fixture(scope="module")
def world():
    plant = TransformerPlant.preset(
        "trf-a", START, seed=2, faults=(CoolingDegradation(EVENT, 2 * DAY, 1.10, hold=5 * DAY),)
    )
    r = simulate(plant, START, START + 14 * DAY, timedelta(minutes=10))
    obs = observations(r.samples, plant.rating.lv_current)
    monitor = Monitor.fit(obs.window(START + 2 * DAY, START + 10 * DAY), plant.nominal_params)
    return plant, r.samples, obs, monitor


def test_resumed_filter_matches_one_pass(world):
    _, _, obs, monitor = world
    window = obs.window(START + 10 * DAY, START + 12 * DAY)
    tuning = monitor.tunings["sogutma"]
    whole = run_filter(monitor.cal.model, window, tuning, monitor.gap)
    head = run_filter(
        monitor.cal.model, window.window(window.times[0], window.times[100]), tuning, monitor.gap
    )
    rest = run_filter(monitor.cal.model, window, tuning, monitor.gap, head.state, 100)
    np.testing.assert_allclose(np.vstack([head.x, rest.x]), whole.x, rtol=0, atol=1e-12)
    with pytest.raises(ValueError):
        run_filter(monitor.cal.model, window, tuning, state=head.state)


def test_live_matches_batch(world):
    plant, samples, obs, monitor = world
    watch = (START + 10 * DAY, START + 14 * DAY)
    batch = monitor.assess(obs.window(*watch), draws=40)
    live = LiveMonitor(monitor, plant.rating.lv_current, draws=40)
    pieces, at = [], watch[0]
    # Önce bir gün toplu, sonra 1, 3 ve 7 ölçümlük parçalar: canlı akışın düzensiz gelişi.
    edges = [watch[0] + DAY]
    sizes = [1, 3, 7]
    while edges[-1] < watch[1]:
        edges.append(min(watch[1], edges[-1] + sizes[len(edges) % 3] * timedelta(minutes=10)))
    for end in edges:
        chunk = [s for s in samples if at <= s.source_time < end]
        result = live.update(chunk)
        if result is not None:
            pieces.append(result)
        at = end

    def joined(field):
        return np.concatenate([getattr(p, field) for p in pieces])

    assert [t for p in pieces for t in p.times] == batch.times
    for field in ("top_oil", "cooling", "bias", "evidence_cooling", "evidence_sensor", "balance"):
        np.testing.assert_allclose(joined(field), getattr(batch, field), rtol=1e-9, atol=1e-9, err_msg=field)
    np.testing.assert_array_equal(joined("verdict"), batch.verdict)
    # Sıcak nokta son 8 saatlik bağlamla hesaplanır; toplu hesaptan farkı küçük kalmalı.
    assert np.max(np.abs(joined("hot_spot") - batch.hot_spot)) < 0.3
    assert len(live.rows) <= 25 * 6 + 1  # bellek 25 saatle sınırlı
    assert batch.verdict[-1] == 2  # soğutma
