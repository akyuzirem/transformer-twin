"""Bir trafo merkezinin benzeticisi: SWAPP'ın `Plant` arayüzüyle ölçüm üretir.

Bu ilk sürümde benzetici ile ikizin modeli aynıdır ve ölçümler gürültüsüzdür. Sonraki adımda
benzetici, ikizin bilmediği parametre sapmaları, sensör gürültüsü ve etiketli arızalar kazanacak;
ikiz ise bu veriden kendi parametrelerini kestirecek (bkz. `docs/amac.md`).
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..core import Sample, SignalSpec
from .aging import relative_aging_rate
from .profiles import ambient, shape
from .thermal import OilThermal, ThermalParams, onan_defaults

EQUIPMENT = "transformer-1"
AMBIENT = "ambient-1"


@dataclass(frozen=True)
class Rating:
    kva: float
    lv_voltage: float  # V, fazlar arası
    p0: float  # W, boşta kayıp
    pk: float  # W, anma yükte yük kaybı

    @property
    def lv_current(self) -> float:
        """AG tarafı anma akımı, A."""
        return self.kva * 1000 / (math.sqrt(3) * self.lv_voltage)


# Kayıplar AB 548/2014 Kademe 2 azami değerleridir (1000 kVA: 693 W boşta, 7600 W yükte).
PRESETS = {
    "trf-a": dict(
        rating=Rating(kva=1000, lv_voltage=400, p0=693, pk=7600),
        profile="home",
        peak=1.05,
        ambient_mean=25.0,
        paper="kraft",
    ),
}


class TransformerPlant:
    def __init__(
        self,
        site_id: str,
        start: datetime,
        rating: Rating,
        profile: str,
        peak: float,
        ambient_mean: float,
        paper: str = "kraft",
        params: ThermalParams | None = None,
        utc_offset_hours: float = 3.0,
    ):
        self.site_id = site_id
        self.rating = rating
        self.profile = profile
        self.peak = peak
        self.ambient_mean = ambient_mean
        self.paper = paper
        self.params = params or onan_defaults(rating.kva, rating.p0, rating.pk)
        self.offset = timedelta(hours=utc_offset_hours)  # yük ve hava yerel saate göre değişir
        K, theta_a = self.inputs(start)
        self.thermal = OilThermal.steady(self.params, K, theta_a)
        self.now = start

    @classmethod
    def preset(cls, site_id: str, start: datetime, seed: int = 0) -> "TransformerPlant":
        # `seed`, SWAPP'taki imzayla aynı olsun diye var; gürültü eklenince kullanılacak.
        return cls(site_id, start, **PRESETS[site_id])

    def inputs(self, at: datetime) -> tuple[float, float]:
        """`at` anında yük faktörü K ve ortam sıcaklığı θa."""
        local = at + self.offset
        hour = local.hour + local.minute / 60 + local.second / 3600
        return self.peak * shape(self.profile, hour), ambient(hour, self.ambient_mean)

    def step(self, at: datetime, dt: float) -> list[Sample]:
        """Durumu son kalınan andan `at` anına getirir ve o anın değerlerini döndürür.

        Benzeticinin kendi saati vardır; böylece ilk çağrı başlangıç durumunu verir ve sonuç rapor
        aralığına (`dt`) bağlı olmaz. Yük ve hava, aralığın içinde de her alt adımda yeniden hesaplanır.
        """
        if at < self.now:
            raise ValueError("Zaman geri gidemez")
        span = (at - self.now).total_seconds()
        if span > 0:
            n = math.ceil(span / 60 / self.thermal.max_substep - 1e-12)
            h = span / n
            for k in range(n):
                K, theta_a = self.inputs(self.now + timedelta(seconds=(k + 1) * h))
                self.thermal.step(K, theta_a, h / 60)
            self.now = at
        K, theta_a = self.inputs(at)
        theta_h = self.thermal.theta_h
        s = self.site_id
        return [
            Sample(s, AMBIENT, "air_temperature", at, theta_a, "°C"),
            Sample(s, EQUIPMENT, "load_current", at, K * self.rating.lv_current, "A"),
            Sample(s, EQUIPMENT, "top_oil_temperature", at, self.thermal.theta_o, "°C"),
            Sample(s, EQUIPMENT, "hot_spot_temperature", at, theta_h, "°C", derived=True),
            Sample(
                s, EQUIPMENT, "aging_rate", at, relative_aging_rate(theta_h, self.paper), "pu", derived=True
            ),
        ]

    def catalog(self) -> list[SignalSpec]:
        """Her sinyalin anlamı. Olağan aralıklar, gürültülü benzetim koşulunca eklenecek."""
        return [
            SignalSpec(
                AMBIENT,
                "air_temperature",
                "°C",
                "measured",
                "Trafo merkezi dış hava sıcaklığı",
                "Outdoor air temperature at the substation",
            ),
            SignalSpec(
                EQUIPMENT, "load_current", "A", "measured", "AG tarafı faz akımı", "Low-voltage phase current"
            ),
            SignalSpec(
                EQUIPMENT,
                "top_oil_temperature",
                "°C",
                "measured",
                "Üst yağ sıcaklığı (kazan üstü termometre cebi)",
                "Top-oil temperature (thermometer pocket in the tank cover)",
            ),
            SignalSpec(
                EQUIPMENT,
                "hot_spot_temperature",
                "°C",
                "derived",
                "Sargı sıcak nokta sıcaklığı",
                "Winding hot-spot temperature",
                derivation="IEC 60076-7 fark denklemleri: üst yağ + sıcak nokta artışı",
            ),
            SignalSpec(
                EQUIPMENT,
                "aging_rate",
                "pu",
                "derived",
                "Kâğıt yalıtımın bağıl yaşlanma hızı",
                "Relative ageing rate of the paper insulation",
                derivation="IEC 60076-7: V = 2^((θh − 98)/6) normal kraft; Arrhenius iyileştirilmiş",
            ),
        ]
