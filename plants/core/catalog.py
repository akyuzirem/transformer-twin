"""Sinyal kataloğu: her sinyalin ne olduğu, birimi ve olağan aralığı.

SWAPP bu bilgiyi her mesajda değil, sinyal başına bir kez sözlüğünde tutar.
"""

from dataclasses import asdict, dataclass

# measured: modellenmiş bir sensör okuması. derived: başka sinyallerden hesaplanır, sensörü yoktur.
# state: sayısal kodlarla gönderilen işletme durumu; `states` adları kodlara eşler.
KINDS = {"measured", "derived", "state"}


@dataclass(frozen=True)
class SignalSpec:
    equipment_id: str
    signal: str
    unit: str
    kind: str
    description_tr: str
    description_en: str
    normal_low: float | None = None
    normal_high: float | None = None
    derivation: str | None = None
    states: dict[str, int] | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"Bilinmeyen sinyal türü: {self.kind}")
        if (self.kind == "derived") != (self.derivation is not None):
            raise ValueError("Yalnızca hesaplanan sinyallerin bir hesap açıklaması olur")
        if (self.kind == "state") != (self.states is not None):
            raise ValueError("Yalnızca durum sinyallerinin durum kodları olur")

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}
