"""Fiziği olan arızalar ve işletme olayları: ölçümü değil, trafonun kendisini değiştirirler.

`plants/core/scenarios.py` içindeki senaryolar ölçümü bozar (sensör kayması, donması, veri
kesintisi). Buradakiler ise sürecin kendisini değiştirir; ölçümdeki iz, fizikten kendiliğinden çıkar.
Etiketler aynı biçimdedir ve telemetriyle gönderilmez.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

EQUIPMENT = "transformer-1"


@dataclass
class CoolingDegradation:
    """Soğutmanın bozulması: radyatörlerin kirlenmesi ya da tıkanması, yağ dolaşımının zayıflaması.

    Isı aynı kayıpla daha zor atılır: ısıl direnç `factor` katına çıkar. Isıl direnç hem anma
    yükteki üst yağ artışını (Δθor = P·Rth) hem yağ zaman sabitini (τo = C·Rth) belirler; ikisi de
    aynı oranda büyür. Etki `ramp` boyunca doğrusal artar, sonra `hold` boyunca sabit kalır.
    """

    start: datetime
    ramp: timedelta
    factor: float
    hold: timedelta = timedelta(0)
    equipment_id: str = EQUIPMENT
    kind = "cooling_degradation"

    @property
    def end(self) -> datetime:
        return self.start + self.ramp + self.hold

    def multiplier(self, at: datetime) -> float:
        if not self.start <= at < self.end:
            return 1.0
        progress = min(1.0, (at - self.start) / self.ramp) if self.ramp else 1.0
        return 1 + progress * (self.factor - 1)

    def label(self) -> dict:
        return {
            "kind": self.kind,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "equipment_id": self.equipment_id,
            "thermal_resistance_factor": self.factor,
            "ramp_hours": self.ramp.total_seconds() / 3600,
        }


@dataclass
class Overload:
    """Aşırı yük: bir süre boyunca yük `factor` katına çıkar. Arıza değil, bir işletme olayıdır."""

    start: datetime
    duration: timedelta
    factor: float
    equipment_id: str = EQUIPMENT
    kind = "overload"

    @property
    def end(self) -> datetime:
        return self.start + self.duration

    def multiplier(self, at: datetime) -> float:
        return self.factor if self.start <= at < self.end else 1.0

    def label(self) -> dict:
        return {
            "kind": self.kind,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "equipment_id": self.equipment_id,
            "load_factor": self.factor,
        }
