"""SWAPP kaydı filonun gününe oturur: istasyon trafosunun yükü santralin gücüyle aynı biçimde değişir."""

import json
import math

import pytest

from scripts.swapp_export import (
    DAY,
    PLANT_MW,
    RATING,
    SCHEDULE,
    START,
    STATIONS,
    STEP,
    STEPS_A_DAY,
    StationTransformer,
    fleet_load,
    write,
)


def test_a_simulated_day_is_a_fleet_day():
    assert STEP * STEPS_A_DAY == DAY
    assert all(isinstance(days, int) and days > 0 for _, days in SCHEDULE)


def test_station_load_follows_the_plant_and_is_zero_at_night():
    plant = StationTransformer("t", START, RATING, "flat", 1.0, 0.0, seed=1)
    for i in range(STEPS_A_DAY):
        at = START + i * STEP
        k, ambient = plant.profile_inputs(at)
        phase = math.tau * i / STEPS_A_DAY
        assert math.isclose(k, PLANT_MW / STATIONS * fleet_load(phase) * 1000 / RATING.kva, abs_tol=1e-9)
        if math.sin(phase) < -1e-9:
            assert k == 0
        assert 14 <= ambient <= 28
    noon, _ = plant.profile_inputs(START + DAY / 4)
    assert 0.8 < noon <= 1.0  # bir istasyon trafosu öğlen anma gücüne yakın yüklenir


def test_the_page_gets_the_same_record_as_a_script(tmp_path):
    data = {"cycleS": 1800, "transformers": [{"id": "transformer-1", "traces": [[1.5, None]]}]}
    write(data, tmp_path / "kayit.json")
    write(data, tmp_path / "kayit.js")
    as_json = (tmp_path / "kayit.json").read_text(encoding="utf-8")
    as_script = (tmp_path / "kayit.js").read_text(encoding="utf-8")
    assert json.loads(as_json) == data
    assert as_script == f"window.GES_KAYDI={as_json};\n"


def test_block_transformer_carries_the_battery_both_ways_and_its_auxiliaries_at_rest():
    from scripts.swapp_export import AUX_MW, BLOCK_MW, SITES, BlockTransformer

    site = SITES["bess"]
    assert len(site.transformers) == 4 and site.rating.kva == 3150
    plant = BlockTransformer("t", START, site.rating, "flat", 1.0, 0.0, seed=1)
    load = [plant.profile_inputs(START + i * STEP)[0] * site.rating.kva / 1000 for i in range(STEPS_A_DAY)]
    # Gündüz şarj, gece deşarj: günde iki tepe, ikisi de bloğun gücünde; aralarında yalnız yardımcı yük.
    assert max(load[: STEPS_A_DAY // 2]) == pytest.approx(BLOCK_MW + AUX_MW, abs=0.01)
    assert max(load[STEPS_A_DAY // 2 :]) == pytest.approx(BLOCK_MW + AUX_MW, abs=0.01)
    assert min(load) == pytest.approx(AUX_MW, abs=0.15)
    assert max(load) * 1000 / site.rating.kva < 0.9  # blok trafosu tepede anma gücünün altında kalır


def test_block_load_follows_the_storage_plant_in_swapp():
    from scripts.swapp_export import block_load

    # SWAPP'ın depolama çevriminde blok gücü (`ops/demo/storage.py`, sağlıklı gün), 15 sn'lik adımlarla.
    swapp = {0: 0.261, 1: 0.0, 16: -1.673, 31: -2.5, 61: 0.0, 91: 2.5}
    for i, mw in swapp.items():
        assert block_load(math.tau * i / STEPS_A_DAY) == pytest.approx(abs(mw) + 0.05, abs=0.07)


def test_both_sites_are_written_with_their_own_rating():
    from scripts.swapp_export import SITES

    assert SITES["ges"].rating == RATING and SITES["ges"].transformers == (
        "transformer-1",
        "transformer-2",
        "transformer-3",
    )
    assert SITES["bess"].seed != SITES["ges"].seed
