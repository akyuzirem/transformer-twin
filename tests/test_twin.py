"""İkizin doğrulanması: model, kalibrasyon, belirsizlik ve cevap anahtarından bağımsızlık."""

import ast
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from plants.core import DataGap
from plants.trf import TransformerPlant, simulate
from plants.trf.model import PRESETS
from twin.trf import HotSpotPrior, TwinModel, calibrate, estimate_hot_spot, observations, predict_top_oil

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
STEP = timedelta(minutes=10)
RATED = PRESETS["trf-a"]["rating"].lv_current


def _ideal(params=None, days=6, scenarios=()):
    plant = TransformerPlant.preset("trf-a", START, realism=None, params=params)
    return plant, simulate(plant, START, START + days * DAY, STEP, scenarios)


def test_twin_model_follows_an_ideal_plant():
    # Aynı parametreler, gürültüsüz ölçüm: fark yalnızca ölçümler arasındaki ara değerlemeden gelir.
    plant, r = _ideal()
    obs = observations(r.samples, RATED)
    predicted, gradient = predict_top_oil(TwinModel(plant.nominal_params, resistance=False), obs)
    truth = np.array([t.top_oil for t in r.truth])
    hot = np.array([t.hot_spot for t in r.truth])
    assert np.max(np.abs(predicted - truth)) < 0.3
    assert np.max(np.abs(truth + gradient - hot)) < 0.6


def test_calibration_recovers_parameters_when_the_model_is_right():
    # Model biçimi doğru ve gürültü yoksa kestirim gerçek parametrelere oturmalı.
    nominal = TransformerPlant.preset("trf-a", START, realism=None).nominal_params
    true = replace(nominal, delta_theta_or=nominal.delta_theta_or * 0.92, tau_o=nominal.tau_o * 1.15)
    _, r = _ideal(params=true)
    obs = observations(r.samples, RATED)
    cal = calibrate(obs, nominal, free=("delta_theta_or", "tau_o"), offset=False, resistance=False)
    assert cal.values[0] == pytest.approx(true.delta_theta_or, rel=0.005)
    assert cal.values[1] == pytest.approx(true.tau_o, rel=0.02)
    assert cal.rmse < 0.1


def test_correlated_residuals_widen_the_interval():
    plant = TransformerPlant.preset("trf-a", START, seed=1)
    r = simulate(plant, START, START + 8 * DAY, STEP)
    cal = calibrate(observations(r.samples, RATED), plant.nominal_params, free=("delta_theta_or", "tau_o"))
    assert 0 < cal.phi < 1
    assert np.all(cal.std > cal.std_naive)
    assert cal.n_effective < cal.n


def test_calibrated_twin_predicts_unseen_days():
    plant = TransformerPlant.preset("trf-a", START, seed=1)
    r = simulate(plant, START, START + 16 * DAY, STEP)
    obs = observations(r.samples, RATED)
    cal = calibrate(
        obs.window(START + 2 * DAY, START + 9 * DAY), plant.nominal_params, free=("delta_theta_or", "tau_o")
    )
    test = obs.window(START + 9 * DAY, START + 16 * DAY)
    after = test.theta_o - predict_top_oil(cal.model, test)[0]
    before = test.theta_o - predict_top_oil(TwinModel(plant.nominal_params), test)[0]
    assert np.std(after) < 0.3 and np.max(np.abs(after)) < 1.0
    assert np.max(np.abs(after)) < np.max(np.abs(before)) / 2


def test_hot_spot_interval_covers_the_truth():
    plant = TransformerPlant.preset("trf-a", START, seed=2)
    r = simulate(plant, START, START + 10 * DAY, STEP)
    obs = observations(r.samples, RATED)
    cal = calibrate(
        obs.window(START + 2 * DAY, START + 8 * DAY), plant.nominal_params, free=("delta_theta_or", "tau_o")
    )
    test = obs.window(START + 8 * DAY, START + 10 * DAY)
    est = estimate_hot_spot(test, cal, HotSpotPrior(), draws=60)
    truth = np.array([t.hot_spot for t in r.truth if t.at in set(test.times)])
    assert np.mean((truth >= est.low) & (truth <= est.high)) > 0.9
    assert np.max(np.abs(est.median - truth)) < 5.0


def test_a_data_gap_starts_a_new_segment():
    gap = DataGap(START + 2 * DAY, timedelta(hours=3))
    _, r = _ideal(days=4, scenarios=(gap,))
    obs = observations(r.samples, RATED)
    assert list(np.unique(obs.segment)) == [0, 1]
    assert len(obs) == 4 * 144 - 18


def test_twin_never_reads_the_answer_key():
    # İkiz yalnızca telemetriyi görür; benzeticinin gerçek değerlerine, etiketlerine ve benzetici
    # sınıflarına kodda dokunmaz (açıklama metinleri sayılmaz).
    attributes = {"truth", "labels", "true_params", "faults"}
    modules = {"plants.trf", "plants.trf.model", "plants.trf.faults", "plants.trf.demo"}
    for path in Path(__file__).parents[1].joinpath("twin").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Attribute):
                assert node.attr not in attributes, (path, node.attr)
            if isinstance(node, ast.ImportFrom):
                assert node.module not in modules, (path, node.module)
