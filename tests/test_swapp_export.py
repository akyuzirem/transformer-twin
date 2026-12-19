"""SWAPP kaydı filonun gününe oturur: istasyon trafosunun yükü santralin gücüyle aynı biçimde değişir."""

import json
import math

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
