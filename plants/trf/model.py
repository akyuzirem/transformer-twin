"""Bir trafo merkezinin benzeticisi: "gerçek dünya". SWAPP'ın `Plant` arayüzüyle ölçüm üretir.

Benzetici, ikizin bilmediği bir trafoyu oynar:

- **gerçek parametreler** ikizin bildiği anma değerlerinden sapar (`Realism`, tohumla çekilir);
- **standart modelde olmayan fizik:** sargı direnci sıcaklıkla artar, yük kayıpları da onunla;
- **yük ve hava** profilin etrafında ilişkili olarak dalgalanır;
- **sensörler** kusurludur (`sensors.py`);
- **arızalar** fiziğin içinde (`faults.py`) ya da ölçümün üstünde (`plants/core/scenarios.py`) eklenir.

Telemetride yalnızca sahada ölçülebilen üç sinyal vardır: hava sıcaklığı, AG akımı ve üst yağ
sıcaklığı. Sıcak nokta ve yaşlanma ölçülmez; gerçek değerleri `truth` listesinde, etiketler gibi
yalnızca değerlendirme için tutulur. İkiz bunları ölçümden kestirmek zorundadır.
"""

import math
import random
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from ..core import AR1, Sample, SignalSpec, run
from ..core.scenarios import Scenario
from .aging import relative_aging_rate
from .faults import CoolingDegradation, Overload
from .profiles import ambient, shape
from .sensors import CurrentSensor, PerfectSensor, TemperatureSensor
from .thermal import OilThermal, ThermalParams, onan_defaults

EQUIPMENT = "transformer-1"
AMBIENT = "ambient-1"
# Direncin sıcaklık katsayısı için sabit: R(θ) ∝ T + θ (IEC 60076-1). Kayıplar 75 °C'ye göre verilir.
RESISTANCE_T = {"copper": 235.0, "aluminium": 225.0}
REFERENCE_C = 75.0


@dataclass(frozen=True)
class Rating:
    kva: float
    lv_voltage: float  # V, fazlar arası
    p0: float  # W, beyan edilen boşta kayıp
    pk: float  # W, beyan edilen anma yük kaybı (75 °C)

    @property
    def lv_current(self) -> float:
        """AG tarafı anma akımı, A."""
        return self.kva * 1000 / (math.sqrt(3) * self.lv_voltage)

    @classmethod
    def standard(cls, kva: float, lv_voltage: float = 400) -> "Rating":
        """Etiketinde kayıp yazmayan bir trafo: kayıplar o gücün standart tablosundan.

        Yalnızca tablodaki güçler kabul edilir; arada bir güç yuvarlanırsa başka bir makine olurdu.
        Etikette kayıplar yazıyorsa `Rating(kva, lv_voltage, p0, pk)` doğrudan kullanılır.
        """
        if kva not in STANDARD_LOSSES:
            raise ValueError(f"Standart tabloda {kva} kVA yok; seçenekler {sorted(STANDARD_LOSSES)}")
        p0, pk = STANDARD_LOSSES[kva]
        return cls(kva, lv_voltage, p0, pk)


# Yağlı dağıtım trafolarında en çok boşta ve yük kaybı, W (AB Ecodesign 548/2014, 2. aşama). Sayfadaki
# (`index.html`) `ECO` tablosunun aynısıdır. 3150 kVA'nın üstü orta güç trafosudur, bu tabloda yoktur.
STANDARD_LOSSES = {
    25: (63, 600), 50: (81, 750), 100: (130, 1250), 160: (189, 1750), 250: (270, 2350), 315: (324, 2800),
    400: (387, 3250), 500: (459, 3900), 630: (540, 4600), 800: (585, 6000), 1000: (693, 7600),
    1250: (855, 9500), 1600: (1080, 12000), 2000: (1305, 15000), 2500: (1575, 18500), 3150: (1980, 23000),
}  # fmt: skip


@dataclass(frozen=True)
class Realism:
    """Gerçek dünyanın ikizden farkı. Değerler bu projenin varsayımıdır (bkz. docs/dogrulama/02)."""

    # Gerçek ısıl parametrelerin anma değerinden en büyük bağıl sapması (düzgün dağılım)
    spread_delta_theta_or: float = 0.10
    spread_hgr: float = 0.15
    spread_tau_o: float = 0.20
    spread_tau_w: float = 0.25
    # Gerçek kayıpların beyan edilen azami değere oranı
    p0_actual: tuple[float, float] = (0.85, 1.0)
    pk_actual: tuple[float, float] = (0.90, 1.0)
    winding: str = "copper"
    resistance_correction: bool = True  # yük kaybı sargı sıcaklığıyla değişir (standart modelde yok)
    # Anma yük kaybının kaçak ve girdap kayıplarından oluşan payı; bu pay ısındıkça azalır
    stray_fraction: tuple[float, float] = (0.05, 0.15)
    # Yükün profil etrafındaki bağıl dalgalanması ve havanın günlük biçimden sapması (10 dk'da)
    load_sigma: float = 0.04
    load_phi: float = 0.9
    weather_sigma: float = 1.5
    weather_phi: float = 0.98
    # Sensörler
    temperature_class: str = "B"
    temperature_noise: float = 0.1
    temperature_phi: float = 0.5
    temperature_resolution: float = 0.1
    ratio_error: float = 0.005
    current_noise: float = 0.002
    current_resolution: float = 1.0


@dataclass(frozen=True)
class TruthRow:
    """Bir anın gerçek değerleri: cevap anahtarı, telemetriyle gönderilmez."""

    at: datetime
    load_factor: float
    ambient: float
    top_oil: float
    hot_spot: float
    aging_rate: float
    cooling_factor: float


def true_parameters(nominal: ThermalParams, rating: Rating, r: Realism, rng: random.Random) -> ThermalParams:
    def spread(s):
        return 1 + rng.uniform(-s, s)

    p0 = rating.p0 * rng.uniform(*r.p0_actual)
    pk = rating.pk * rng.uniform(*r.pk_actual)
    return replace(
        nominal,
        delta_theta_or=nominal.delta_theta_or * spread(r.spread_delta_theta_or),
        hgr=nominal.hgr * spread(r.spread_hgr),
        tau_o=nominal.tau_o * spread(r.spread_tau_o),
        tau_w=nominal.tau_w * spread(r.spread_tau_w),
        R=pk / p0,
    )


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
        seed: int = 0,
        realism: Realism | None = Realism(),
        faults: tuple[CoolingDegradation | Overload, ...] = (),
        params: ThermalParams | None = None,
        utc_offset_hours: float = 3.0,
    ):
        """`realism=None` ideal benzetimdir: sapma, dalgalanma ve sensör hatası yoktur."""
        self.site_id = site_id
        self.rating = rating
        self.profile = profile
        self.peak = peak
        self.ambient_mean = ambient_mean
        self.paper = paper
        self.realism = realism
        self.faults = list(faults)
        self.offset = timedelta(hours=utc_offset_hours)  # yük ve hava yerel saate göre değişir
        rng = random.Random(seed)
        self.nominal_params = params or onan_defaults(rating.kva, rating.p0, rating.pk)
        r = realism
        if r is None:
            self.true_params = self.nominal_params
            self.load_noise = self.weather_noise = None
            self.air_sensor = self.oil_sensor = self.current_sensor = PerfectSensor()
        else:
            self.true_params = true_parameters(self.nominal_params, rating, r, rng)
            self.load_noise = AR1(rng, r.load_sigma, r.load_phi)
            self.weather_noise = AR1(rng, r.weather_sigma, r.weather_phi)

            def temperature():
                return TemperatureSensor.make(
                    rng, r.temperature_class, r.temperature_noise, r.temperature_phi, r.temperature_resolution
                )

            self.air_sensor = temperature()
            self.oil_sensor = temperature()
            self.current_sensor = CurrentSensor.make(
                rng, rating.lv_current, r.ratio_error, r.current_noise, resolution=r.current_resolution
            )
        # Seçilen değerlerin sırası korunur: önceki tohumların dünyası değişmesin diye en sonda çekilir.
        self.stray_fraction = rng.uniform(*realism.stray_fraction) if realism else 0.0
        self.now = start
        self.K, self.theta_a = self._inputs(start, 0.0)
        self.thermal = OilThermal.steady(self.true_params, self.K, self.theta_a)
        self.truth: list[TruthRow] = []

    @classmethod
    def preset(cls, site_id: str, start: datetime, seed: int = 0, **options) -> "TransformerPlant":
        return cls(site_id, start, **PRESETS[site_id], seed=seed, **options)

    def profile_inputs(self, at: datetime) -> tuple[float, float]:
        """`at` anında profilin yük faktörü ve günlük ortam biçimi (dalgalanmasız)."""
        local = at + self.offset
        hour = local.hour + local.minute / 60 + local.second / 3600
        return self.peak * shape(self.profile, hour), ambient(hour, self.ambient_mean)

    def _inputs(self, at: datetime, dt: float) -> tuple[float, float]:
        """Gerçek yük ve hava: profil, ilişkili dalgalanma ve işletme olayları. `dt` saniye."""
        K, theta_a = self.profile_inputs(at)
        if self.load_noise:
            K *= max(0.0, 1 + self.load_noise.step(dt))
        if self.weather_noise:
            theta_a += self.weather_noise.step(dt)
        for f in self.faults:
            if isinstance(f, Overload):
                K *= f.multiplier(at)
        return K, theta_a

    def _cooling(self, at: datetime) -> float:
        m = 1.0
        for f in self.faults:
            if isinstance(f, CoolingDegradation):
                m *= f.multiplier(at)
        return m

    def _effective_load(self, K: float) -> float:
        """Yük kaybı sargı sıcaklığıyla değişir (IEC 60076-1'deki sıcaklık düzeltmesi).

        Anma yük kaybı 75 °C'de verilir ve iki kısımdır: direnç kaybı (I²R) sıcaklıkla artar,
        kaçak ve girdap kayıpları azalır:

            c = (1 − a)·(T + θw)/(T + 75) + a·(T + 75)/(T + θw)

        Bu, kayıpları K·√c akımındaki kayıplara eşdeğer kılar; hem yağ hem sargı terimine aynı yoldan
        girer. Ortalama sargı sıcaklığı θw, üst yağ ile sıcak noktanın ortalaması olarak yaklaşıklanır.
        """
        if self.realism is None or not self.realism.resistance_correction:
            return K
        T = RESISTANCE_T[self.realism.winding]
        theta_w = (self.thermal.theta_o + self.thermal.theta_h) / 2
        ratio = (T + theta_w) / (T + REFERENCE_C)
        a = self.stray_fraction
        return K * math.sqrt((1 - a) * ratio + a / ratio)

    def step(self, at: datetime, dt: float) -> list[Sample]:
        """Durumu son kalınan andan `at` anına getirir ve o anın okumalarını döndürür.

        Benzeticinin kendi saati vardır; ilk çağrı başlangıç durumunu verir. Fizik 1 dakikalık
        alt adımlarla ilerler; yük ve hava her alt adımda yeniden hesaplanır.
        """
        if at < self.now:
            raise ValueError("Zaman geri gidemez")
        span = (at - self.now).total_seconds()
        if span > 0:
            n = math.ceil(span / 60 / self.thermal.max_substep - 1e-12)
            h = span / n
            for k in range(n):
                t = self.now + timedelta(seconds=(k + 1) * h)
                self.K, self.theta_a = self._inputs(t, h)
                m = self._cooling(t)
                self.thermal.p = replace(
                    self.true_params,
                    delta_theta_or=self.true_params.delta_theta_or * m,
                    tau_o=self.true_params.tau_o * m,
                )
                self.thermal.step(self._effective_load(self.K), self.theta_a, h / 60)
            self.now = at
        theta_h = self.thermal.theta_h
        self.truth.append(
            TruthRow(
                at,
                self.K,
                self.theta_a,
                self.thermal.theta_o,
                theta_h,
                relative_aging_rate(theta_h, self.paper),
                self._cooling(at),
            )
        )
        s = self.site_id
        return [
            Sample(s, AMBIENT, "air_temperature", at, self.air_sensor.read(self.theta_a, span), "°C"),
            Sample(
                s,
                EQUIPMENT,
                "load_current",
                at,
                self.current_sensor.read(self.K * self.rating.lv_current, span),
                "A",
            ),
            Sample(
                s,
                EQUIPMENT,
                "top_oil_temperature",
                at,
                self.oil_sensor.read(self.thermal.theta_o, span),
                "°C",
            ),
        ]

    def catalog(self) -> list[SignalSpec]:
        """Telemetrideki her sinyalin anlamı. Olağan aralıklar, ikiz kalibre edilince eklenecek."""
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
        ]

    def labels(self) -> list[dict]:
        return [f.label() for f in self.faults]


@dataclass
class Run:
    samples: list[Sample]
    truth: list[TruthRow]
    labels: list[dict] = field(default_factory=list)


def simulate(
    plant: TransformerPlant,
    start: datetime,
    end: datetime,
    step: timedelta,
    scenarios: tuple[Scenario, ...] = (),
) -> Run:
    """Telemetriyi, gerçek değerleri ve bütün etiketleri (fizik arızaları ve ölçüm senaryoları) birlikte verir."""
    samples = list(run(plant, start, end, step, scenarios))
    return Run(samples, list(plant.truth), plant.labels() + [s.label() for s in scenarios])
