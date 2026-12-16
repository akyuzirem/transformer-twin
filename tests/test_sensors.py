"""Sensör modelinin istatistikleri: sabit hata, gürültü, ilişki ve çözünürlük."""

import math
import random
import statistics

import pytest

from plants.core import AR1
from plants.trf.sensors import PT100_CLASSES, CurrentSensor, TemperatureSensor


def test_pt100_tolerances_follow_iec_60751():
    assert PT100_CLASSES["B"](0) == pytest.approx(0.30)
    assert PT100_CLASSES["B"](100) == pytest.approx(0.80)
    assert PT100_CLASSES["A"](100) == pytest.approx(0.35)


def test_bias_stays_inside_the_class_band():
    rng = random.Random(0)
    for _ in range(500):
        s = TemperatureSensor.make(rng, "B", noise_sigma=0)
        for theta in (0, 60, 120):
            assert abs(s.bias(theta)) <= PT100_CLASSES["B"](theta) + 1e-12


def test_reading_is_rounded_to_resolution():
    s = TemperatureSensor.make(random.Random(1), "B", resolution=0.1)
    for theta in (20.0, 55.55, 71.234):
        v = s.read(theta, 600)
        assert v == pytest.approx(round(v, 1), abs=1e-9)


def _autocorrelation(xs, lag):
    mean = statistics.fmean(xs)
    pairs = zip(xs[:-lag], xs[lag:], strict=True)
    return sum((a - mean) * (b - mean) for a, b in pairs) / sum((a - mean) ** 2 for a in xs)


def test_ar1_has_its_sigma_and_memory():
    noise = AR1(random.Random(2), sigma=0.5, phi_ref=0.8)
    xs = [noise.step(600) for _ in range(40000)]
    assert statistics.pstdev(xs) == pytest.approx(0.5, rel=0.05)
    assert _autocorrelation(xs, 1) == pytest.approx(0.8, abs=0.02)


def test_ar1_keeps_its_memory_in_time_not_in_steps():
    # 60 sn'lik adımla on adım, 600 sn'lik bir adımla aynı ilişkiyi taşır.
    noise = AR1(random.Random(3), sigma=1.0, phi_ref=0.8)
    xs = [noise.step(60) for _ in range(200000)]
    assert _autocorrelation(xs, 10) == pytest.approx(0.8, abs=0.03)


def test_current_sensor_gain_is_within_ratio_error():
    rng = random.Random(4)
    for _ in range(500):
        s = CurrentSensor.make(rng, rated=1443, ratio_error=0.005, noise_sigma=0)
        assert abs(s.gain - 1) <= 0.005
        assert s.read(1000.0, 600) == pytest.approx(round(1000 * s.gain))


def test_measurement_error_has_the_assumed_size():
    # Okuma − gerçek = sabit hata + gürültü + yuvarlama; ortalaması sabit hata, sapması gürültüye yakın.
    s = TemperatureSensor.make(random.Random(5), "B", noise_sigma=0.1, noise_phi=0.5, resolution=0.1)
    errors = [s.read(60.0, 600) - 60.0 for _ in range(20000)]
    assert statistics.fmean(errors) == pytest.approx(s.bias(60.0), abs=0.01)
    expected = math.sqrt(0.1**2 + 0.1**2 / 12)  # gürültü ve düzgün yuvarlama hatası
    assert statistics.pstdev(errors) == pytest.approx(expected, rel=0.08)
