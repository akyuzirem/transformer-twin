"""Her tesis tipinin paylaştığı benzetim döngüsü."""

from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta
from typing import Protocol

from .samples import Sample
from .scenarios import Scenario


class Plant(Protocol):
    site_id: str

    def step(self, at: datetime, dt: float) -> list[Sample]:
        """Fiziksel durumu `dt` saniye ilerletir ve `at` anındaki okumaları döndürür."""


def run(
    plant: Plant,
    start: datetime,
    end: datetime,
    step: timedelta,
    scenarios: Iterable[Scenario] = (),
) -> Iterator[Sample]:
    """`start` (dahil) ile `end` (hariç) arasındaki gözlenen örnekleri üretir.

    Bir senaryo örnekleri düşürse de tesis her adımda ilerler: bağlantısı kopan gerçek bir ünite
    de çalışmaya devam eder, fizik kesintisizdir.
    """
    if step.total_seconds() <= 0 or end <= start:
        raise ValueError("Adım pozitif, bitiş başlangıçtan sonra olmalı")
    scenarios = list(scenarios)
    dt = step.total_seconds()
    at = start
    while at < end:
        for sample in plant.step(at, dt):
            for scenario in scenarios:
                sample = scenario.apply(sample)
                if sample is None:
                    break
            if sample is not None:
                yield sample
        at += step
