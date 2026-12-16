"""SWAPP ile ortak sözleşme: ölçüm örneği, sinyal kataloğu ve benzetim döngüsü.

Bu dosyalar SWAPP'ın `plants/core` modülüne bağımlı değildir, ama alan adları ve mesaj biçimi
onunla birebir aynıdır. `tests/test_swapp_contract.py` bunu denetler. SWAPP'a taşınırken bu klasör
bırakılır ve `plants/trf` SWAPP'ın kendi çekirdeğini kullanır.
"""

from .catalog import SignalSpec
from .runner import Plant, run
from .samples import Sample, utc

__all__ = ["Plant", "Sample", "SignalSpec", "run", "utc"]
