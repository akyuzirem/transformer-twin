"""Bir benzetilmiş ölçüm ve onun SWAPP telemetri mesajı."""

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True, slots=True)
class Sample:
    site_id: str
    equipment_id: str
    signal: str
    source_time: datetime
    value: float | None
    unit: str
    quality: str = "good"
    derived: bool = False  # sensörden değil, hesapla elde edilen değer

    def to_swapp(self, source: str, epoch: str, revision: int = 1) -> dict:
        """`swapp/v1/{site}/in/{source}/telemetry` konusuna gönderilecek mesaj.

        SWAPP bilinmeyen alanı reddeder; bu yüzden `derived` mesajda yoktur, sinyal kataloğunda durur.
        `record_id` aynı epoch, ekipman, sinyal ve saniye için sabittir: aynı tohumla tekrar oynatılan
        veri yeni satır açmaz, yinelenen kayıt olarak ayıklanır.
        """
        at = self.source_time.astimezone(UTC)
        return {
            "site_id": self.site_id,
            "source": source,
            "equipment_id": self.equipment_id,
            "signal": self.signal,
            "epoch": epoch,
            "record_id": f"{epoch}:{self.equipment_id}:{self.signal}:{int(at.timestamp())}",
            "revision": revision,
            "source_time": at.isoformat(),
            "value": None if self.value is None else round(self.value, 4),
            "unit": self.unit,
            "quality": self.quality,
        }


def utc(text: str) -> datetime:
    """ISO zamanı okur; saat dilimi zorunludur, çünkü SWAPP her zamanı UTC saklar."""
    at = datetime.fromisoformat(text)
    if at.tzinfo is None:
        raise ValueError("Zaman bir UTC farkı içermeli, örneğin 2026-01-01T00:00:00Z")
    return at.astimezone(UTC)
