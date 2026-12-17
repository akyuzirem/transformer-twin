"""Telemetriyi ikizin kullandığı zaman serisine çevirir."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from plants.core import Sample

EQUIPMENT = "transformer-1"
AMBIENT = "ambient-1"
SIGNALS = {
    (AMBIENT, "air_temperature"): "theta_a",
    (EQUIPMENT, "load_current"): "current",
    (EQUIPMENT, "top_oil_temperature"): "theta_o",
}


@dataclass
class Observations:
    times: list[datetime]
    minutes: np.ndarray  # ilk ölçümden bu yana geçen dakika
    K: np.ndarray  # ölçülen akım / anma akımı
    theta_a: np.ndarray  # ölçülen hava, °C
    theta_o: np.ndarray  # ölçülen üst yağ, °C
    segment: np.ndarray  # veri kesintisinden sonra artan parça numarası

    def __len__(self) -> int:
        return len(self.times)

    def window(self, start: datetime, end: datetime) -> "Observations":
        keep = [i for i, t in enumerate(self.times) if start <= t < end]
        idx = np.array(keep, dtype=int)
        return Observations(
            [self.times[i] for i in keep],
            self.minutes[idx],
            self.K[idx],
            self.theta_a[idx],
            self.theta_o[idx],
            self.segment[idx],
        )


def complete_rows(samples: list[Sample]) -> dict[datetime, dict[str, float]]:
    """Üç sinyalin de iyi kaliteyle bulunduğu anlar: an → {current, theta_a, theta_o}."""
    rows: dict[datetime, dict[str, float]] = {}
    for s in samples:
        key = SIGNALS.get((s.equipment_id, s.signal))
        if key and s.value is not None and s.quality == "good":
            rows.setdefault(s.source_time, {})[key] = s.value
    return {t: r for t, r in sorted(rows.items()) if len(r) == len(SIGNALS)}


def from_rows(
    rows: dict[datetime, dict[str, float]], rated_current: float, max_gap_factor: float = 1.5
) -> Observations:
    times = sorted(rows)
    if len(times) < 2:
        raise ValueError("En az iki tam ölçüm anı gerekli")
    minutes = np.array([(t - times[0]).total_seconds() / 60 for t in times])
    steps = np.diff(minutes)
    usual = float(np.median(steps))
    segment = np.concatenate([[0], np.cumsum(steps > max_gap_factor * usual)])
    return Observations(
        times,
        minutes,
        np.array([rows[t]["current"] for t in times]) / rated_current,
        np.array([rows[t]["theta_a"] for t in times]),
        np.array([rows[t]["theta_o"] for t in times]),
        segment,
    )


def observations(samples: list[Sample], rated_current: float, max_gap_factor: float = 1.5) -> Observations:
    """Üç sinyalin de bulunduğu anları alır. Adım, olağan adımın `max_gap_factor` katını aşınca
    yeni bir parça başlar: kesintinin ardından model durumu ölçümden yeniden kurulur."""
    return from_rows(complete_rows(samples), rated_current, max_gap_factor)
