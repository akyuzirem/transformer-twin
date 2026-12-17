"""İzleme zinciri: tek bir açıklama, doğru karar ve SWAPP'a gidecek sinyallerin biçimi."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from plants.core import SensorDrift
from plants.trf import CoolingDegradation, TransformerPlant, simulate
from twin.trf import observations
from twin.trf.monitor import OUTPUTS, STUCK_SIGNAL, VERDICT_SIGNAL, VERDICTS, Monitor, catalog, samples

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
    a = _assess(scenarios=(SensorDrift(*OIL, EVENT, 5 * DAY, rate_per_day=0.5),))
    assert a.verdict_name(-1) == "sensor"
    assert a.bias[-1] == pytest.approx(2.5, abs=0.6)
    assert a.cooling[-1] == 1
    assert a.balance[-1] < -1
    # Sıcak nokta kaymış ölçümün değil, ayıklanmış üst yağın üstüne kurulur.
    assert a.top_oil[-1] < a.measured_top_oil[-1] - 1.5


def test_samples_cover_the_catalog(healthy):
    out = samples("trf-a", healthy)
    specs = {s.signal: s for s in catalog()}
    assert {s.signal for s in out} == set(specs) == {n for n, *_ in OUTPUTS} | {VERDICT_SIGNAL, STUCK_SIGNAL}
    assert len(out) == len(healthy.times) * len(specs) + len(healthy.excluded)
    assert not healthy.excluded  # sağlıklı sensör donmuş sayılmaz
    for s in out:
        assert s.unit == specs[s.signal].unit != ""  # SWAPP boş birimi reddeder
        assert s.derived and np.isfinite(s.value)
    assert specs[VERDICT_SIGNAL].states == VERDICTS
    message = out[0].to_swapp(source="trf-twin", epoch="e1")
    assert message["equipment_id"] == "transformer-1"
