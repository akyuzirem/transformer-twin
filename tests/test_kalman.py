"""Kalman filtresinin doğrulanması: bağımsız Riccati çözümü, tutarlılık, arıza ve sensör ayrımı, kesinti."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from scipy.linalg import solve_discrete_are

from plants.core import DataGap, SensorDrift
from plants.trf import CoolingDegradation, TransformerPlant, simulate
from plants.trf.model import PRESETS
from twin.trf import (
    HYPOTHESES,
    KalmanTuning,
    Observations,
    TwinModel,
    compare,
    learn_gap_error,
    observations,
    run_filter,
    tune_oil_noise,
)

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
STEP = timedelta(minutes=10)
RATED = PRESETS["trf-a"]["rating"].lv_current
OIL = ("transformer-1", "top_oil_temperature")


def _ideal(days=6, faults=(), scenarios=()):
    plant = TransformerPlant.preset("trf-a", START, realism=None, faults=faults)
    r = simulate(plant, START, START + days * DAY, STEP, scenarios)
    return plant, r, observations(r.samples, RATED)


def _constant(n=400, K=0.8, theta_a=25.0, theta_o=60.0):
    times = [START + i * STEP for i in range(n)]
    return Observations(
        times,
        np.arange(n) * 10.0,
        np.full(n, K),
        np.full(n, theta_a),
        np.full(n, theta_o),
        np.zeros(n, dtype=int),
    )


def test_steady_state_uncertainty_matches_an_independent_riccati_solution():
    # Yalnızca üst yağ belirsiz (c ve b sabit): tek durumlu doğrusal sistem. Filtrenin kararlı durumdaki
    # yenilik varyansı, ayrık Riccati denkleminin scipy çözümüyle aynı olmalı.
    plant = TransformerPlant.preset("trf-a", START, realism=None)
    model = TwinModel(plant.nominal_params, resistance=False)
    tuning = KalmanTuning(oil_per_day=2.0)
    kf = run_filter(model, _constant(), tuning)

    p = plant.nominal_params
    h, steps = 1.0, 10
    phi = 1 - h / (p.k11 * p.tau_o)
    q = tuning.oil_per_day**2 / 1440 * h
    a = phi**steps
    qd = q * sum(phi ** (2 * j) for j in range(steps))
    r = tuning.measurement_std**2
    prior = solve_discrete_are(np.array([[a]]), np.array([[1.0]]), np.array([[qd]]), np.array([[r]]))[0, 0]
    assert kf.innovation_var[-1] == pytest.approx(prior + r, rel=1e-6)


def test_filter_is_consistent_when_its_noise_is_tuned_on_healthy_data():
    # Gerçekçi ölçüm, ayarlanmamış ikiz: model hatası ne olursa olsun ortalama NIS 1'e çekilebilmeli.
    plant = TransformerPlant.preset("trf-a", START, seed=3)
    obs = observations(simulate(plant, START, START + 4 * DAY, STEP).samples, RATED)
    model = TwinModel(plant.nominal_params)
    q = tune_oil_noise(model, obs)
    assert run_filter(model, obs, KalmanTuning(oil_per_day=q)).nis.mean() == pytest.approx(1.0, abs=0.02)


def test_cooling_factor_follows_a_cooling_fault():
    fault = CoolingDegradation(START + 2 * DAY, ramp=DAY, factor=1.1, hold=4 * DAY)
    plant, r, obs = _ideal(days=6, faults=(fault,))
    kf = run_filter(TwinModel(plant.nominal_params, resistance=False), obs, HYPOTHESES["sogutma"])
    late = np.array([(t - START) / DAY for t in kf.times]) > 4.5
    assert np.abs(kf.cooling[late] - 1.1).max() < 0.01
    early = np.array([(t - START) / DAY for t in kf.times]) < 2
    assert np.abs(kf.cooling[early] - 1.0).max() < 0.01


def test_sensor_bias_follows_a_drifting_sensor_and_the_oil_estimate_ignores_it():
    drift = SensorDrift(*OIL, START + 2 * DAY, 3 * DAY, rate_per_day=1.0)
    plant, r, obs = _ideal(days=5, scenarios=(drift,))
    kf = run_filter(TwinModel(plant.nominal_params, resistance=False), obs, HYPOTHESES["sensor"])
    days = np.array([(t - START) / DAY for t in kf.times])
    true_bias = np.clip(days - 2, 0, None)
    assert np.abs(kf.bias - true_bias).max() < 0.3
    truth = np.array([t.top_oil for t in r.truth])
    assert np.abs(kf.top_oil - truth).max() < 0.4


@pytest.mark.parametrize(
    ("faults", "scenarios", "winner"),
    [
        ((CoolingDegradation(START + 2 * DAY, ramp=DAY, factor=1.1, hold=3 * DAY),), (), "sogutma"),
        ((), (SensorDrift(*OIL, START + 2 * DAY, 3 * DAY, rate_per_day=1.0),), "sensor"),
    ],
)
def test_the_right_explanation_wins(faults, scenarios, winner):
    plant, r, obs = _ideal(days=5, faults=faults, scenarios=scenarios)
    ll = compare(TwinModel(plant.nominal_params, resistance=False), obs)
    final = {k: v[-1] for k, v in ll.items()}
    assert max(final, key=final.get) == winner
    assert final[winner] - final["saglikli"] > 100


def test_a_gap_widens_the_uncertainty_by_what_was_learned():
    plant, r, obs = _ideal(days=5, scenarios=(DataGap(START + 3 * DAY, 6 * timedelta(hours=1)),))
    model = TwinModel(plant.nominal_params, resistance=False)
    tuning = KalmanTuning(oil_per_day=0.3)
    learned = learn_gap_error(model, obs.window(START, START + 3 * DAY), tuning, hours=(1, 3, 6))
    assert learned.rms[0] <= learned.rms[1] <= learned.rms[2]
    i = int(np.argmax(np.diff(obs.minutes))) + 1
    plain = run_filter(model, obs, tuning)
    widened = run_filter(model, obs, tuning, gap=learned)
    assert widened.innovation_var[i] == pytest.approx(
        plain.innovation_var[i] + learned.variance(360), rel=1e-6
    )
