"""15 dakikalık panel özetleri: pencereler, toplama kuralları, parça parça gelişte aynı sonuç."""

from datetime import UTC, datetime, timedelta

import numpy as np

from twin.trf.monitor import SUMMARIES, Assessment, Summarizer, _empty, catalog, window_end

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
MIN = timedelta(minutes=1)


def assessment(minutes: list[int]) -> Assessment:
    """Her alanın değeri dakikadan türer, böylece beklenen özet elle hesaplanabilir."""
    m = np.array(minutes, dtype=float)
    return Assessment(
        times=[T0 + int(k) * MIN for k in minutes],
        measured_top_oil=50 + m,
        top_oil=49 + m,
        top_oil_std=np.full(len(m), 0.2),
        hot_spot=70 + np.sin(m),
        hot_spot_low=65 + np.sin(m),
        hot_spot_high=75 + np.sin(m),
        aging_rate=m / 100,
        cooling=np.ones(len(m)),
        bias=np.zeros(len(m)),
        evidence_cooling=np.zeros(len(m)),
        evidence_sensor=np.zeros(len(m)),
        balance=np.zeros(len(m)),
        verdict=np.zeros(len(m), dtype=int),
        ambient=20 + m / 10,
    )


def table(samples):
    return {(s.signal, s.source_time): s.value for s in samples}


def test_window_end_is_interval_ending():
    assert window_end(T0) == T0  # 10:00 ölçümü (09:45, 10:00] penceresindedir
    assert window_end(T0 + timedelta(seconds=1)) == T0 + 15 * MIN
    assert window_end(T0 + 14 * MIN) == T0 + 15 * MIN
    assert window_end(T0 + 15 * MIN) == T0 + 15 * MIN


def test_only_finished_windows_are_sent():
    out = table(Summarizer("trf-a").add(assessment(list(range(1, 48)))))
    ends = sorted({t for _, t in out})
    assert ends == [T0 + 15 * MIN, T0 + 30 * MIN, T0 + 45 * MIN]  # 10:46–10:47 yarım kalır
    assert len(out) == 3 * len(SUMMARIES)
    end = T0 + 45 * MIN
    m = np.arange(31, 46)  # (10:30, 10:45]
    assert out["top_oil_temperature_15m", end] == np.mean(50 + m)
    assert out["twin_top_oil_temperature_15m", end] == np.mean(49 + m)
    assert out["hot_spot_temperature_15m", end] == np.max(70 + np.sin(m))
    assert out["hot_spot_temperature_p05_15m", end] == np.min(65 + np.sin(m))
    assert out["hot_spot_temperature_p95_15m", end] == np.max(75 + np.sin(m))
    assert np.isclose(out["relative_aging_rate_15m", end], np.mean(m / 100))
    assert np.isclose(out["ambient_temperature_15m", end], np.mean(20 + m / 10))


def test_pieces_match_one_pass():
    minutes = list(range(1, 200))
    whole = table(Summarizer("trf-a").add(assessment(minutes)))
    live, pieces, i = Summarizer("trf-a"), [], 0
    for size in [1, 7, 15, 3, 40, 2] * 10:
        if i >= len(minutes):
            break
        pieces += live.add(assessment(minutes[i : i + size]))
        pieces += live.add(_empty([]))  # yalnız donmuş ölçüm gelen adım bir şey kapatmaz
        i += size
    assert table(pieces) == whole
    assert len(pieces) == len(whole)  # her pencere bir kez


def test_gap_closes_windows_and_skips_empty_ones():
    s = Summarizer("trf-a")
    first = s.add(assessment([1, 2, 3]))
    assert first == []
    later = table(s.add(assessment([61])))  # bir saatlik kesinti
    assert sorted({t for _, t in later}) == [T0 + 15 * MIN]  # boş pencereler için değer uydurulmaz


def test_summary_signals_are_in_catalog():
    names = {spec.signal for spec in catalog()}
    assert {n for n, *_ in SUMMARIES} <= names
    assert len(names) == len(catalog())
