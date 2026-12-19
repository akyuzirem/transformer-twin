"""Yük biçimleri: batarya bloğu trafosunun profili."""

import pytest

from plants.trf.profiles import shape


def test_battery_block_has_two_peaks_a_day_and_rests_between():
    # Blok gündüz (güneşle) şarj, gece deşarj olur; trafo yönü değil büyüklüğü görür: |güç|.
    assert shape("bess", 12) == pytest.approx(1.0)
    assert shape("bess", 0) == pytest.approx(1.0)
    assert shape("bess", 6) < 0.05 and shape("bess", 18) < 0.05
    assert shape("bess", 9) == pytest.approx(shape("bess", 21))


def test_battery_block_follows_the_storage_plant_in_swapp():
    # SWAPP'ın depolama çevrimi: blok gücü güneşin doğuşundan (06:00) başlayan tam bir sinüs, tepesi 2,5 MW.
    import math

    for hour in (7, 10.5, 15, 19, 23):
        power = 2.5 * abs(math.sin(2 * math.pi * (hour - 6) / 24))
        assert shape("bess", hour) == pytest.approx(0.02 + 0.98 * power / 2.5, abs=1e-9)
