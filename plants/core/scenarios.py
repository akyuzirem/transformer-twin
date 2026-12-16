"""Etiketli arıza ve veri kalitesi senaryoları.

Bir senaryo, kendi zaman penceresindeki ölçümleri değiştirir ya da düşürür ve neyin, ne zaman
eklendiğini söyleyen bir etiket verir. Etiketler kuralların, modellerin ve ajanların başarısını
ölçmek için cevap anahtarıdır; telemetriyle birlikte asla gönderilmez.

Sınıflar, alanlar ve etiket türleri SWAPP'ın `plants/core/scenarios.py` modülüyle aynıdır
(`tests/test_swapp_contract.py`).
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from .samples import Sample


class Scenario:
    kind = "scenario"
    start: datetime
    duration: timedelta

    @property
    def end(self) -> datetime:
        return self.start + self.duration

    def active(self, at: datetime) -> bool:
        return self.start <= at < self.end

    def apply(self, sample: Sample) -> Sample | None:
        raise NotImplementedError

    def label(self) -> dict:
        return {"kind": self.kind, "start": self.start.isoformat(), "end": self.end.isoformat()}


def _targets(scenario, sample: Sample) -> bool:
    return (
        sample.equipment_id == scenario.equipment_id
        and sample.signal == scenario.signal
        and scenario.active(sample.source_time)
    )


@dataclass
class SensorDrift(Scenario):
    """Sensör okuması gerçek değerden doğrusal olarak uzaklaşır; süreç değişmez."""

    equipment_id: str
    signal: str
    start: datetime
    duration: timedelta
    rate_per_day: float
    kind = "sensor_drift"

    def apply(self, sample):
        if not _targets(self, sample) or sample.value is None:
            return sample
        days = (sample.source_time - self.start).total_seconds() / 86400
        return replace(sample, value=sample.value + self.rate_per_day * days)

    def label(self):
        return super().label() | {
            "equipment_id": self.equipment_id,
            "signal": self.signal,
            "rate_per_day": self.rate_per_day,
        }


@dataclass
class StuckSensor(Scenario):
    """Kanal son değerini tekrarlar; zaman damgası ilerler ve kalite hâlâ "good" görünür."""

    equipment_id: str
    signal: str
    start: datetime
    duration: timedelta
    kind = "sensor_stuck"
    _held: float | None = field(default=None, init=False, repr=False)

    def apply(self, sample):
        if not _targets(self, sample):
            return sample
        if self._held is None:
            self._held = sample.value
        return replace(sample, value=self._held)

    def label(self):
        return super().label() | {"equipment_id": self.equipment_id, "signal": self.signal}


@dataclass
class DataGap(Scenario):
    """Hiç ölçüm gelmez: bir ekipman için ya da (equipment_id=None) bütün tesis için."""

    start: datetime
    duration: timedelta
    equipment_id: str | None = None
    kind = "data_gap"

    def apply(self, sample):
        if self.active(sample.source_time) and self.equipment_id in (None, sample.equipment_id):
            return None
        return sample

    def label(self):
        return super().label() | {"equipment_id": self.equipment_id}


@dataclass
class Degradation(Scenario):
    """Gelişen bir ekipman arızasının ölçüme yansıması: kaymalar `ramp` boyunca doğrusal büyür,
    sonra `hold` boyunca sabit kalır.

    Fiziği olan arızalar (örneğin soğutmanın bozulması) bunun yerine tesis modelinin içinde
    benzetilir; bu sınıf, fiziği yazılmamış bir arızanın yalnızca izini bırakmak içindir.
    """

    equipment_id: str
    start: datetime
    ramp: timedelta
    effects: dict[str, float]
    hold: timedelta = timedelta(0)
    kind = "equipment_degradation"

    @property
    def duration(self) -> timedelta:  # type: ignore[override]
        return self.ramp + self.hold

    def apply(self, sample):
        if (
            sample.equipment_id != self.equipment_id
            or sample.signal not in self.effects
            or not self.active(sample.source_time)
            or sample.value is None
        ):
            return sample
        progress = min(1.0, (sample.source_time - self.start) / self.ramp) if self.ramp else 1.0
        return replace(sample, value=sample.value + progress * self.effects[sample.signal])

    def label(self):
        return super().label() | {
            "equipment_id": self.equipment_id,
            "effects": dict(self.effects),
            "ramp_hours": self.ramp.total_seconds() / 3600,
        }
