"""Her tesis tipinin paylaştığı benzetim döngüsü."""

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Protocol

from .samples import Sample


class Plant(Protocol):
    site_id: str

    def step(self, at: datetime, dt: float) -> list[Sample]:
        """Fiziksel durumu `dt` saniye ilerletir ve `at` anındaki gerçek değerleri döndürür."""


def run(plant: Plant, start: datetime, end: datetime, step: timedelta) -> Iterator[Sample]:
    """`start` (dahil) ile `end` (hariç) arasındaki örnekleri üretir.

    Arıza ve veri kalitesi senaryoları sonraki adımda eklenecek; SWAPP'taki gibi buraya bağlanacaklar.
    """
    if step.total_seconds() <= 0 or end <= start:
        raise ValueError("Adım pozitif, bitiş başlangıçtan sonra olmalı")
    dt = step.total_seconds()
    at = start
    while at < end:
        yield from plant.step(at, dt)
        at += step
