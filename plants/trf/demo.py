"""Gösterim senaryoları: okunaklı, küçük bir karışım. SWAPP'taki `demo_scenarios` ile aynı amaçla."""

from datetime import datetime, timedelta

from ..core import DataGap, SensorDrift, StuckSensor
from .faults import CoolingDegradation, Overload
from .model import EQUIPMENT

DAY, HOUR = timedelta(days=1), timedelta(hours=1)


def demo_faults(start: datetime) -> tuple:
    """Fiziği olan olaylar: tesis kurulurken verilir."""
    return (
        # Akşam tepesinde üç saatlik aşırı yük (yerel 19:00–22:00, UTC+3).
        Overload(start + 1 * DAY + 16 * HOUR, 3 * HOUR, 1.35),
        # Radyatörler iki günde kirlenir: ısıl direnç %10 artar, iki gün öyle kalır. Üst yağdaki iz,
        # olağan saçılmanın birkaç katıdır: görülebilir ama kendiliğinden belli değil.
        CoolingDegradation(start + 3 * DAY, ramp=2 * DAY, factor=1.1, hold=2 * DAY),
    )


def demo_scenarios(start: datetime) -> tuple:
    """Ölçüm sorunları: benzetim döngüsüne verilir."""
    return (
        StuckSensor(EQUIPMENT, "top_oil_temperature", start + 2 * DAY + 6 * HOUR, 6 * HOUR),
        SensorDrift(EQUIPMENT, "top_oil_temperature", start + 8 * DAY, 3 * DAY, rate_per_day=1.0),
        DataGap(start + 5 * DAY + 12 * HOUR, 2 * HOUR),
    )
