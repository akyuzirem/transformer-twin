import pytest

from plants.trf.aging import loss_of_life_hours, relative_aging_rate


def test_kraft_doubles_every_six_kelvin():
    assert relative_aging_rate(98) == pytest.approx(1.0)
    assert relative_aging_rate(104) == pytest.approx(2.0)
    assert relative_aging_rate(92) == pytest.approx(0.5)


def test_upgraded_paper_is_rated_at_110():
    assert relative_aging_rate(110, "upgraded") == pytest.approx(1.0)
    # Aynı sıcaklıkta iyileştirilmiş kâğıt normal kraftan yavaş yaşlanır.
    for theta in (80, 98, 110, 130):
        assert relative_aging_rate(theta, "upgraded") < relative_aging_rate(theta, "kraft")


def test_rate_rises_with_temperature():
    for paper in ("kraft", "upgraded"):
        rates = [relative_aging_rate(t, paper) for t in range(60, 160, 5)]
        assert rates == sorted(rates)


def test_one_day_at_rated_hot_spot_costs_one_day():
    assert loss_of_life_hours([1.0] * 1440, 1.0) == pytest.approx(24.0)


def test_unknown_paper_is_refused():
    with pytest.raises(ValueError):
        relative_aging_rate(98, "nomex")
