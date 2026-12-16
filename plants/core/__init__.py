"""SWAPP ile ortak sözleşme: ölçüm örneği, sinyal kataloğu, gürültü, senaryolar ve benzetim döngüsü.

Bu dosyalar SWAPP'ın `plants/core` modülüne bağımlı değildir, ama alan adları, mesaj biçimi ve
senaryo davranışı onunla birebir aynıdır. `tests/test_swapp_contract.py` bunu denetler. SWAPP'a
taşınırken bu klasör bırakılır ve `plants/trf` SWAPP'ın kendi çekirdeğini kullanır.
"""

from .catalog import SignalSpec
from .noise import AR1
from .runner import Plant, run
from .samples import Sample, utc
from .scenarios import DataGap, Degradation, Scenario, SensorDrift, StuckSensor

__all__ = [
    "AR1",
    "DataGap",
    "Degradation",
    "Plant",
    "Sample",
    "Scenario",
    "SensorDrift",
    "SignalSpec",
    "StuckSensor",
    "run",
    "utc",
]
