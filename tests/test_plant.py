from datetime import UTC, datetime, timedelta

import pytest

from plants.core import run
from plants.trf import TransformerPlant, simulate
from plants.trf.daily import periodic_day
from plants.trf.demo import demo_faults, demo_scenarios

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)


def _ideal(step_minutes, days=1):
    plant = TransformerPlant.preset("trf-a", START, realism=None)
    return plant, list(run(plant, START, START + days * DAY, timedelta(minutes=step_minutes)))


def test_telemetry_holds_only_what_a_site_measures():
    plant, samples = _ideal(10)
    catalog = {(s.equipment_id, s.signal): s for s in plant.catalog()}
    assert {s.kind for s in catalog.values()} == {"measured"}
    assert len(samples) == 144 * len(catalog)
    for sample in samples:
        assert sample.unit == catalog[(sample.equipment_id, sample.signal)].unit
        assert not sample.derived


def test_messages_are_unique_and_in_utc():
    _, samples = _ideal(10)
    messages = [s.to_swapp("sim", "deneme") for s in samples]
    assert len({m["record_id"] for m in messages}) == len(messages)
    assert all(m["source_time"].endswith("+00:00") for m in messages)


def test_ideal_result_does_not_depend_on_reporting_step():
    _, coarse = _ideal(10)
    _, fine = _ideal(1)
    pick = {(s.source_time, s.signal): s.value for s in fine}
    for s in coarse:
        assert s.value == pytest.approx(pick[(s.source_time, s.signal)], abs=1e-9)


def test_ideal_plant_reaches_the_daily_cycle_of_the_model():
    # Üç gün sonra ideal benzetici, sayfayla doğrulanmış günlük döngüye oturur.
    plant = TransformerPlant.preset("trf-a", START, realism=None, utc_offset_hours=0)
    r = simulate(plant, START, START + 3 * DAY, timedelta(minutes=1))
    day = periodic_day(plant.nominal_params, "home", 1.05, 25.0)
    last = [t.hot_spot for t in r.truth[-1440:]]
    assert last == pytest.approx(day.theta_h, abs=0.01)


def test_same_seed_same_world_other_seed_other_world():
    def world(seed):
        p = TransformerPlant.preset("trf-a", START, seed=seed)
        return p.true_params, [s.value for s in run(p, START, START + DAY, timedelta(minutes=10))]

    assert world(3) == world(3)
    assert world(3) != world(4)


def test_true_parameters_differ_from_nominal_within_spread():
    for seed in range(20):
        p = TransformerPlant.preset("trf-a", START, seed=seed)
        n, t, r = p.nominal_params, p.true_params, p.realism
        assert abs(t.delta_theta_or / n.delta_theta_or - 1) <= r.spread_delta_theta_or
        assert abs(t.hgr / n.hgr - 1) <= r.spread_hgr
        assert abs(t.tau_o / n.tau_o - 1) <= r.spread_tau_o
        assert abs(t.tau_w / n.tau_w - 1) <= r.spread_tau_w
        assert (t.x, t.y, t.k11, t.k21, t.k22) == (n.x, n.y, n.k11, n.k21, n.k22)


def test_hot_spot_and_aging_stay_out_of_telemetry():
    plant = TransformerPlant.preset("trf-a", START, seed=1)
    r = simulate(plant, START, START + DAY, timedelta(minutes=10))
    assert {s.signal for s in r.samples} == {"air_temperature", "load_current", "top_oil_temperature"}
    assert len(r.truth) == 144
    assert all(t.hot_spot > t.top_oil for t in r.truth)


def test_demo_labels_every_event():
    plant = TransformerPlant.preset("trf-a", START, seed=1, faults=demo_faults(START))
    r = simulate(plant, START, START + 12 * DAY, timedelta(minutes=10), demo_scenarios(START))
    kinds = [label["kind"] for label in r.labels]
    assert kinds == ["overload", "cooling_degradation", "sensor_stuck", "sensor_drift", "data_gap"]
    gap = next(label for label in r.labels if label["kind"] == "data_gap")
    missing = [s for s in r.samples if gap["start"] <= s.source_time.isoformat() < gap["end"]]
    assert missing == []
    assert len(r.truth) == 12 * 144  # fizik veri kesintisinde de ilerler


def test_standard_rating_fills_losses_from_the_table():
    from plants.trf.model import PRESETS, Rating

    assert Rating.standard(1000) == PRESETS["trf-a"]["rating"]  # eski trafo, aynı kayıplar
    big = Rating.standard(3150, lv_voltage=690)
    assert (big.p0, big.pk) == (1980, 23000)
    assert big.lv_current == pytest.approx(3150e3 / (3**0.5 * 690))
    with pytest.raises(ValueError):
        Rating.standard(1100)  # tabloda yok: yuvarlamak başka bir makine olurdu
