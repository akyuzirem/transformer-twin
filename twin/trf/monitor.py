"""İzleme: ikizin bütün adımlarını bir araya getirir ve çıktılarını sinyal olarak verir.

Adımlar 3. ve 4. doğrulama raporlarındakiyle aynıdır:

1. Sağlıklı olduğu bilinen bir pencerede kalibrasyon, model hatası ayarı, yeniliklerin ilintisi,
   tespit eşiği ve veri kesintisi hatası öğrenilir (`Monitor.fit`).
2. İzlenen pencerede üç varsayımın Kalman filtresi koşar. Son 24 saatin kanıtı eşiği aşınca
   "bir şey değişti" denir. Hangi açıklamanın önde olduğu birikimli kanıta bakılarak söylenir (`assess`).
3. Sıcak nokta, öne çıkan açıklamanın üst yağı üstüne kurulur. Sensör açıklaması öndeyse sensör
   filtresi kullanılır, aksi halde soğutma filtresi. Üst yağ, c ve b de aynı filtreden gelir;
   böylece panel tek bir tutarlı açıklama gösterir. Yaşlanma hızı medyandan hesaplanır.

Yalnızca telemetri kullanılır; cevap anahtarı (`Run.truth`, `Run.labels`) hiçbir adımda okunmaz.
"""

import bisect
import math
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta

import numpy as np

from plants.core import Sample, SignalSpec
from plants.trf.aging import relative_aging_rate
from plants.trf.thermal import ThermalParams

from .calibrate import Calibration, calibrate
from .hotspot import HotSpotPrior, estimate_hot_spot
from .kalman import (
    HYPOTHESES,
    FilterState,
    GapError,
    KalmanResult,
    KalmanTuning,
    _without,
    learn_gap_error,
    log_likelihood,
    run_filter,
    tune_oil_noise,
)
from .model import DEFAULT_STRAY
from .observe import EQUIPMENT, Observations, complete_rows, from_rows
from .quality import StuckCheck

DETECT_FLOOR = math.log(100)  # tespit eşiği en az 100:1; trafoya göre eğitim penceresinden büyütülür
DECIDE = math.log(10)  # iki açıklama arasında 10:1
# Sensör kararı sıcak noktayı düşürecekse (sensör yüksek okuyor, b > 0) istenen kanıt. Soğutma arızasını
# sensör kayması sanmak gerçek ısınmayı gizler; bu yüzden o yönde daha güçlü kanıt aranır (4. rapor, Bulgu 3).
SENSOR_LOWERS = math.log(100)
# Olay tanımı (docs/dogrulama/07-mevsim.md). Kanıt eşiği yalnızca "fark var mı?" sorar; ikiz 0,1 K'lik
# farkları bile ayırt edebiliyor. Ama mevsim, kaçak kayıp payı ya da sensör toleransının sıcaklıkla
# değişmesi bu kadar küçük farklar doğurur. Bu yüzden bir değişiklik ancak şu büyüklükteyse olaydır:
MIN_RISE = 1.0  # K: soğutma, anma yükünde üst yağ artışını en az bu kadar değiştirmeli
MIN_BIAS = 0.3  # K: sensör en az bu kadar kaymalı; IEC 60751 B sınıfının en dar toleransı
Z90 = 1.645  # etkinin olay büyüklüğünü %90 güvenle aştığı söylenebilmeli
VERDICTS = {"yok": 0, "belirsiz": 1, "sogutma": 2, "sensor": 3}
DEFAULT_PRIOR = HotSpotPrior()


def _evidence(cal: Calibration, obs: Observations, tunings: dict, inflate: float, gap=None) -> dict:
    """Her varsayımın sağlıklıya göre birikimli kanıtı (log olabilirlik oranı), ilintiye göre küçültülmüş.
    Filtre sonuçları da döner; aynı koşu sıcak nokta için yeniden kullanılır."""
    runs = {k: run_filter(cal.model, obs, t, gap=gap) for k, t in tunings.items()}
    ll = {k: np.cumsum(log_likelihood(r)) for k, r in runs.items()}
    return {k: (ll[k] - ll["saglikli"]) / inflate for k in ("sogutma", "sensor")}, runs


def _last_day(minutes: np.ndarray, e: dict) -> dict:
    """Son 24 saatin kanıtı: birikimli kanıtın 24 saat önceki değerinden farkı."""
    j = np.searchsorted(minutes, minutes - 1440)
    return {k: v - np.where(j > 0, v[np.maximum(j - 1, 0)], 0.0) for k, v in e.items()}


@dataclass
class Assessment:
    times: list[datetime]
    measured_top_oil: np.ndarray
    top_oil: np.ndarray  # öne çıkan açıklamanın filtresinden, sensör hatası ayıklanmış
    top_oil_std: np.ndarray
    hot_spot: np.ndarray  # medyan
    hot_spot_low: np.ndarray  # %5
    hot_spot_high: np.ndarray  # %95
    aging_rate: np.ndarray  # medyan sıcak noktadan, anma koşullarına göre kat
    cooling: np.ndarray  # ısıl direnç çarpanı c, öne çıkan açıklamanın filtresinden
    bias: np.ndarray  # sensör sapması b, K, öne çıkan açıklamanın filtresinden
    evidence_cooling: np.ndarray  # son 24 saatin kanıtı / tespit eşiği; 1'i aşınca tespit
    evidence_sensor: np.ndarray
    balance: np.ndarray  # birikimli kanıt farkı (soğutma − sensör) / karar eşiği; >1 soğutma, <−1 sensör
    verdict: np.ndarray  # VERDICTS kodları
    # donmuş sayılıp ikize verilmeyen üst yağ ölçümleri
    excluded: list[datetime] = field(default_factory=list)
    ambient: np.ndarray = field(default_factory=lambda: np.empty(0))  # ölçülen dış hava, °C

    def verdict_name(self, i: int) -> str:
        return {v: k for k, v in VERDICTS.items()}[int(self.verdict[i])]


@dataclass
class Monitor:
    cal: Calibration
    tunings: dict[str, KalmanTuning]
    inflate: float
    limit: float
    gap: GapError
    paper: str = "kraft"
    prior: HotSpotPrior = DEFAULT_PRIOR
    quality: StuckCheck | None = None  # donan sensör ön denetimi; None: denetim yok
    # Olay tanımı: istatistik eşiği aşan bir değişiklik ancak bu büyüklükteyse olay sayılır.
    min_rise: float = MIN_RISE
    min_bias: float = MIN_BIAS

    def relevant(self, cooling: KalmanResult, sensor: KalmanResult) -> tuple[np.ndarray, np.ndarray]:
        """Soğutma filtresinin c'si ve sensör filtresinin b'si pratikte önemli mi? Etki, %90 güvenle
        (kestirim − 1,645·std) olay büyüklüğünü aşmalı."""
        d = self.cal.model.params.delta_theta_or
        rise = (cooling.x[:, 1] - 1 - Z90 * cooling.std[:, 1]) * d
        bias = np.abs(sensor.x[:, 3]) - Z90 * sensor.std[:, 3]
        return rise >= self.min_rise, bias >= self.min_bias

    @classmethod
    def fit(
        cls,
        train: Observations,
        nominal: ThermalParams,
        paper: str = "kraft",
        prior: HotSpotPrior = DEFAULT_PRIOR,
        stray: float = DEFAULT_STRAY,
    ) -> "Monitor":
        """Sağlıklı olduğu bilinen pencerede ikizin bütün ayarları. `stray`: kaçak kayıp payı, deney
        raporundan (yük kaybı − I²R) / yük kaybı; rapor yoksa varsayılan."""
        cal = calibrate(train, nominal, stray=stray)
        q = tune_oil_noise(cal.model, train)
        base = KalmanTuning(oil_per_day=q)
        kf = run_filter(cal.model, train, base)
        y = kf.innovation / np.sqrt(kf.innovation_var)
        phi = float(np.corrcoef(y[:-1], y[1:])[0, 1])
        inflate = (1 + phi) / (1 - phi)
        tunings = {k: replace(t, oil_per_day=q) for k, t in HYPOTHESES.items()}
        e, _ = _evidence(cal, train, tunings, inflate)
        w = _last_day(train.minutes, e)
        limit = max(DETECT_FLOOR, 2 * float(np.max(np.maximum(w["sogutma"], w["sensor"]))))
        gap = learn_gap_error(cal.model, train, base)
        quality = StuckCheck.fit(cal.model, train)
        return cls(cal, tunings, inflate, limit, gap, paper, prior, quality)

    def screen(self, obs: Observations) -> tuple[Observations, list[datetime]]:
        """Veri kalitesi ön denetimi: donmuş sayılan ölçümleri ayırır."""
        if self.quality is None:
            return obs, []
        flags = self.quality.flags(self.cal.model, obs)
        return _without(obs, flags), [t for t, f in zip(obs.times, flags, strict=True) if f]

    def assess(self, obs: Observations, draws: int = 200, seed: int = 0) -> Assessment:
        obs, excluded = self.screen(obs)
        e, runs = _evidence(self.cal, obs, self.tunings, self.inflate, self.gap)
        w = _last_day(obs.minutes, e)
        big_c, big_b = self.relevant(runs["sogutma"], runs["sensor"])
        event = ((w["sogutma"] > self.limit) & big_c) | ((w["sensor"] > self.limit) & big_b)
        detected = np.maximum.accumulate(event)
        lead = e["sogutma"] - e["sensor"]
        cooling, sensor = runs["sogutma"], runs["sensor"]
        verdict = _verdicts(detected, lead, sensor.bias, big_c)
        estimates = {
            k: estimate_hot_spot(
                obs, self.cal, self.prior, draws, seed, top_oil=r.top_oil, top_oil_std=r.top_oil_std
            )
            for k, r in (("sogutma", cooling), ("sensor", sensor))
        }
        hs, use_sensor = _safe_side(verdict, estimates["sogutma"], estimates["sensor"])

        def pick(a, b):
            return np.where(use_sensor, a, b)

        return Assessment(
            times=list(obs.times),
            ambient=obs.theta_a,
            measured_top_oil=obs.theta_o,
            top_oil=pick(sensor.top_oil, cooling.top_oil),
            top_oil_std=pick(sensor.top_oil_std, cooling.top_oil_std),
            hot_spot=hs["median"],
            hot_spot_low=hs["low"],
            hot_spot_high=hs["high"],
            aging_rate=np.array([relative_aging_rate(float(t), self.paper) for t in hs["median"]]),
            cooling=pick(sensor.cooling, cooling.cooling),
            bias=pick(sensor.bias, cooling.bias),
            evidence_cooling=w["sogutma"] / self.limit,
            evidence_sensor=w["sensor"] / self.limit,
            balance=lead / DECIDE,
            verdict=verdict,
            excluded=excluded,
        )


def _verdicts(
    detected: np.ndarray, lead: np.ndarray, sensor_bias: np.ndarray, cooling_worse: np.ndarray
) -> np.ndarray:
    """Tespit ve birikimli kanıt farkından karar. Sensör açıklaması, ölçümü aşağı düzeltecekse
    (`sensor_bias` > 0) `SENSOR_LOWERS`, yukarı düzeltecekse `DECIDE` kadar önde olmalıdır.

    Soğutma kararı için kanıtın önde olması yetmez: soğutma filtresinin ısıl direnci de anlamlı
    ölçüde artmış olmalıdır (`cooling_worse`, olay tanımı). Düşük okuyan bir sensörü soğutma filtresi
    "soğutma iyileşti" (c < 1) diye de açıklayabilir; bu bir arıza değildir ve "soğutma bozuluyor"
    denemez. O zaman karar belirsizdir; güvenli taraf kuralı sıcak noktayı yüksek tarafından verir."""
    need = np.where(sensor_bias > 0, SENSOR_LOWERS, DECIDE)
    return np.where(
        ~detected,
        VERDICTS["yok"],
        np.where(
            (lead > DECIDE) & cooling_worse,
            VERDICTS["sogutma"],
            np.where(lead < -need, VERDICTS["sensor"], VERDICTS["belirsiz"]),
        ),
    ).astype(int)


def _safe_side(verdict: np.ndarray, cooling, sensor) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Raporlanacak sıcak nokta ve hangi filtrenin kullanılacağı (True: sensör filtresi).

    Karar soğutma ya da yoksa soğutma filtresi, sensörse sensör filtresi kullanılır. Belirsizken
    (güvenli taraf) iki kestirimden sıcak olanı raporlanır; %90 aralığı ikisini de kapsar.
    """
    undecided = verdict == VERDICTS["belirsiz"]
    use_sensor = (verdict == VERDICTS["sensor"]) | (undecided & (sensor.median > cooling.median))
    hs = {f: np.where(use_sensor, getattr(sensor, f), getattr(cooling, f)) for f in ("median", "low", "high")}
    hs["low"] = np.where(undecided, np.minimum(sensor.low, cooling.low), hs["low"])
    hs["high"] = np.where(undecided, np.maximum(sensor.high, cooling.high), hs["high"])
    return hs, use_sensor


DAY_MINUTES = 1440.0
CONTEXT = timedelta(hours=25)  # kesinti doldurma dünün aynı saatlerine bakar
HOT_SPOT_CONTEXT = timedelta(hours=8)  # sargı gradyanının belleği ≈ τo/k22 = 90 dk; 8 saatte iz kalmaz


def _empty(excluded: list[datetime]) -> Assessment:
    """Yalnızca donmuş sayılan ölçümlerin geldiği bir adım: ikizin kestirdiği bir şey yok."""
    z = np.empty(0)
    return Assessment([], z, z, z, z, z, z, z, z, z, z, z, z, np.empty(0, dtype=int), excluded)


class LiveMonitor:
    """`Monitor.assess` ile aynı hesap, ama yeni ölçümler geldikçe parça parça.

    Kalman filtreleri kaldıkları yerden sürer, kanıt birikimli tutulur, tespit bir kez olunca kalır.
    Sıcak nokta son 8 saatlik pencerede yeniden hesaplanır. Bellekte en çok 25 saatlik ölçüm tutulur,
    bu yüzden her adımın süresi çalışma süresiyle büyümez.
    """

    def __init__(self, monitor: Monitor, rated_current: float, draws: int = 200, seed: int = 0):
        self.monitor = monitor
        self.rated = rated_current
        self.draws, self.seed = draws, seed
        self.raw: dict[datetime, dict[str, float]] = {}  # gelen her tam ölçüm anı (ön denetim için)
        self.rows: dict[datetime, dict[str, float]] = {}  # ön denetimden geçenler (filtreler için)
        self.states: dict[str, FilterState] = {}
        self.ll = {k: 0.0 for k in monitor.tunings}
        self.history: list[tuple[datetime, float, float]] = []  # (an, soğutma kanıtı, sensör kanıtı)
        self.detected = False
        self.trail: dict[str, dict[datetime, tuple[float, float]]] = {"sogutma": {}, "sensor": {}}

    @property
    def last_time(self) -> datetime | None:
        return max(self.raw) if self.raw else None

    def _windowed(self, at: datetime, e: tuple[float, float]) -> tuple[float, float]:
        """Son 24 saatin kanıtı: `at − 24 saat`ten önceki son değerden fark (yoksa baştan)."""
        i = bisect.bisect_left(self.history, (at - timedelta(minutes=DAY_MINUTES),)) - 1
        base = self.history[i][1:] if i >= 0 else (0.0, 0.0)
        return e[0] - base[0], e[1] - base[1]

    def update(self, samples: list[Sample]) -> Assessment | None:
        """Yeni telemetriyi işler; yalnızca yeni ölçüm anlarının değerlendirmesini döndürür."""
        last = self.last_time
        arrived = {t: r for t, r in complete_rows(samples).items() if last is None or t > last}
        if not arrived:
            return None
        self.raw.update(arrived)
        m = self.monitor
        excluded: list[datetime] = []
        if m.quality is not None and len(self.raw) >= 2:
            raw = from_rows(self.raw, self.rated)
            flags = m.quality.flags(m.cal.model, raw)
            flagged = {t for t, f in zip(raw.times, flags, strict=True) if f}
            excluded = sorted(t for t in arrived if t in flagged)
        new = {t: r for t, r in arrived.items() if t not in excluded}
        self.rows.update(new)
        if not new or len(self.rows) < 2:
            self._trim(max(arrived))
            return _empty(excluded) if excluded else None
        obs = from_rows(self.rows, self.rated)
        k = len(new)
        start = len(obs) - k if self.states else 0
        runs = {}
        for name, tuning in m.tunings.items():
            r = run_filter(m.cal.model, obs, tuning, m.gap, self.states.get(name), start)
            self.states[name] = r.state
            runs[name] = r
        lls = {name: log_likelihood(r) for name, r in runs.items()}
        times = obs.times[start:]
        n = len(times)
        out = {f: np.empty(n) for f in ("ec", "es", "lead", "detected")}
        big_c, big_b = m.relevant(runs["sogutma"], runs["sensor"])
        for j, at in enumerate(times):
            for name in self.ll:
                self.ll[name] += lls[name][j]
            e = tuple((self.ll[h] - self.ll["saglikli"]) / m.inflate for h in ("sogutma", "sensor"))
            self.history.append((at, *e))
            wc, ws = self._windowed(at, e)
            self.detected = self.detected or bool((wc > m.limit and big_c[j]) or (ws > m.limit and big_b[j]))
            lead = e[0] - e[1]
            out["ec"][j], out["es"][j], out["lead"][j] = wc / m.limit, ws / m.limit, lead
            out["detected"][j] = self.detected
        for name in self.trail:
            r = runs[name]
            self.trail[name].update(zip(times, zip(r.top_oil, r.top_oil_std, strict=True), strict=True))

        # Sıcak nokta: son 8 saat bağlamıyla, iki açıklamanın üst yağı üstüne.
        ctx_start = times[-1] - HOT_SPOT_CONTEXT
        ctx = from_rows({t: r for t, r in self.rows.items() if t >= min(ctx_start, times[0])}, self.rated)
        tail = slice(len(ctx) - n, None)
        estimates = {}
        for name in ("sogutma", "sensor"):
            arr = np.array([self.trail[name][t] for t in ctx.times])
            estimates[name] = estimate_hot_spot(
                ctx, m.cal, m.prior, self.draws, self.seed, top_oil=arr[:, 0], top_oil_std=arr[:, 1]
            )
        cooling, sensor = runs["sogutma"], runs["sensor"]
        verdict = _verdicts(out["detected"].astype(bool), out["lead"], sensor.bias, big_c)
        tails = {
            k: replace(e, median=e.median[tail], low=e.low[tail], high=e.high[tail])
            for k, e in estimates.items()
        }
        hs, use_sensor = _safe_side(verdict, tails["sogutma"], tails["sensor"])

        def pick(a, b):
            return np.where(use_sensor, a, b)

        result = Assessment(
            times=list(times),
            ambient=obs.theta_a[start:],
            measured_top_oil=obs.theta_o[start:],
            top_oil=pick(sensor.top_oil, cooling.top_oil),
            top_oil_std=pick(sensor.top_oil_std, cooling.top_oil_std),
            hot_spot=hs["median"],
            hot_spot_low=hs["low"],
            hot_spot_high=hs["high"],
            aging_rate=np.array([relative_aging_rate(float(t), m.paper) for t in hs["median"]]),
            cooling=pick(sensor.cooling, cooling.cooling),
            bias=pick(sensor.bias, cooling.bias),
            evidence_cooling=out["ec"],
            evidence_sensor=out["es"],
            balance=out["lead"] / DECIDE,
            verdict=verdict,
            excluded=excluded,
        )
        self._trim(times[-1])
        return result

    def _trim(self, now: datetime) -> None:
        keep = now - CONTEXT
        if min(self.raw) >= keep:
            return
        # Filtre durumu son ölçüme bağlıdır; bağlam kırpılınca da `start` yeni uzunluktan hesaplanır.
        self.raw = {t: r for t, r in self.raw.items() if t >= keep}
        self.rows = {t: r for t, r in self.rows.items() if t >= keep}
        for trail in self.trail.values():
            for t in [t for t in trail if t < keep]:
                del trail[t]
        cutoff = now - timedelta(minutes=DAY_MINUTES)
        older = [i for i, (t, _, _) in enumerate(self.history) if t < cutoff]
        if len(older) > 1:
            del self.history[: older[-1]]  # 24 saatten önceki son değer taban olarak kalır


# İkizin SWAPP'a gönderdiği türetilmiş sinyaller: ad, birim, Assessment alanı, Türkçe ve İngilizce açıklama.
OUTPUTS = (
    ("twin_top_oil_temperature", "°C", "top_oil", "İkizin üst yağ kestirimi (sensör hatası ayıklanmış)",
     "Twin top-oil estimate (sensor error removed)"),
    ("hot_spot_temperature", "°C", "hot_spot", "Sıcak nokta kestirimi, medyan",
     "Hot-spot estimate, median"),
    ("hot_spot_temperature_p05", "°C", "hot_spot_low", "Sıcak nokta, %90 aralığın alt ucu",
     "Hot spot, lower end of the 90% interval"),
    ("hot_spot_temperature_p95", "°C", "hot_spot_high", "Sıcak nokta, %90 aralığın üst ucu",
     "Hot spot, upper end of the 90% interval"),
    ("relative_aging_rate", "pu", "aging_rate", "Bağıl yaşlanma hızı (1: anma koşulu)",
     "Relative aging rate (1: rated condition)"),
    ("cooling_resistance_factor", "pu", "cooling", "Isıl direnç çarpanı (1: kalibrasyondaki soğutma)",
     "Thermal resistance factor (1: cooling as calibrated)"),
    ("oil_sensor_bias", "K", "bias", "Üst yağ sensörünün kestirilen sapması",
     "Estimated top-oil sensor bias"),
    ("change_evidence_cooling", "pu", "evidence_cooling", "Son 24 saatte soğutma açıklamasının kanıtı / tespit eşiği",
     "Last-24-hour evidence for a cooling change / detection threshold"),
    ("change_evidence_sensor", "pu", "evidence_sensor", "Son 24 saatte sensör açıklamasının kanıtı / tespit eşiği",
     "Last-24-hour evidence for a sensor change / detection threshold"),
    ("change_balance", "pu", "balance",
     "Açıklamaların dengesi: birikimli kanıt farkı (soğutma − sensör) / 10:1 karar eşiği; >1 soğutma, <−1 sensör",
     "Balance of explanations: cumulative evidence difference (cooling − sensor) / 10:1 decision threshold"),
)  # fmt: skip
VERDICT_SIGNAL = "change_verdict"
STUCK_SIGNAL = "oil_sensor_stuck"
DERIVATION = "Trafo ikizi: kalibrasyon, Kalman filtresi ve sıcak nokta (twin/trf/monitor.py)"


def catalog() -> list[SignalSpec]:
    specs = [
        SignalSpec(EQUIPMENT, n, u, "derived", tr, en, derivation=DERIVATION) for n, u, _, tr, en in OUTPUTS
    ]
    specs.append(
        SignalSpec(
            EQUIPMENT,
            VERDICT_SIGNAL,
            "state",
            "state",
            "Ne değişti? 0 yok, 1 belirsiz, 2 soğutma, 3 sensör",
            "What changed? 0 none, 1 undecided, 2 cooling, 3 sensor",
            states=dict(VERDICTS),
        )
    )
    specs.append(
        SignalSpec(
            EQUIPMENT,
            STUCK_SIGNAL,
            "state",
            "state",
            "Üst yağ sensörü donmuş görünüyor mu? 0 hayır, 1 evet (o ölçüm ikize verilmedi)",
            "Does the top-oil sensor look stuck? 0 no, 1 yes (the sample was withheld from the twin)",
            states={"saglam": 0, "donmus": 1},
        )
    )
    return specs + summary_catalog()


def samples(site_id: str, a: Assessment) -> list[Sample]:
    """Değerlendirmeyi SWAPP'a gidecek türetilmiş ölçümlere çevirir. Donmuş sayılan anlarda yalnızca
    sensör durumu gönderilir; ikiz o anlar için bir şey kestirmez."""
    out = []
    for i, at in enumerate(a.times):
        for name, unit, attr, _, _ in OUTPUTS:
            out.append(Sample(site_id, EQUIPMENT, name, at, float(getattr(a, attr)[i]), unit, derived=True))
        out.append(Sample(site_id, EQUIPMENT, VERDICT_SIGNAL, at, float(a.verdict[i]), "state", derived=True))
        out.append(Sample(site_id, EQUIPMENT, STUCK_SIGNAL, at, 0.0, "state", derived=True))
    for at in a.excluded:
        out.append(Sample(site_id, EQUIPMENT, STUCK_SIGNAL, at, 1.0, "state", derived=True))
    return out


# 15 dakikalık özetler. SWAPP'ın Artifact köprüsü sinyal başına en son 100 ölçümü verir; 1 dakikalık
# adımda bu 100 dakikadır. Özetlerle panel son 25 saati, yani bir günlük yük döngüsünü gösterir.
# Ad, birim, Assessment alanı, toplama, Türkçe ve İngilizce açıklama. Sıcak noktada pencerenin en
# yükseği alınır: sınır ve yaşlanma tepeye bağlıdır. Yaşlanma hızının ortalaması, pencerede biriken
# yaşlanmayı verir. Aralığın uçları pencerenin tamamını kapsar.
SUMMARY_WINDOW = timedelta(minutes=15)
SUMMARIES = (
    ("top_oil_temperature_15m", "°C", "measured_top_oil", "mean", "Ölçülen üst yağ, 15 dk ortalaması",
     "Measured top oil, 15-min mean"),
    ("twin_top_oil_temperature_15m", "°C", "top_oil", "mean", "İkizin üst yağ kestirimi, 15 dk ortalaması",
     "Twin top-oil estimate, 15-min mean"),
    ("hot_spot_temperature_15m", "°C", "hot_spot", "max", "Sıcak nokta medyanı, 15 dk içindeki en yüksek",
     "Hot-spot median, 15-min maximum"),
    ("hot_spot_temperature_p05_15m", "°C", "hot_spot_low", "min", "Sıcak nokta %90 aralığının alt ucu, 15 dk içindeki en düşük",
     "Hot spot, lower end of the 90% interval, 15-min minimum"),
    ("hot_spot_temperature_p95_15m", "°C", "hot_spot_high", "max", "Sıcak nokta %90 aralığının üst ucu, 15 dk içindeki en yüksek",
     "Hot spot, upper end of the 90% interval, 15-min maximum"),
    ("relative_aging_rate_15m", "pu", "aging_rate", "mean", "Bağıl yaşlanma hızı, 15 dk ortalaması",
     "Relative aging rate, 15-min mean"),
    ("ambient_temperature_15m", "°C", "ambient", "mean", "İkizin kullandığı dış hava (ambient-1), 15 dk ortalaması",
     "Outdoor air used by the twin (ambient-1), 15-min mean"),
)  # fmt: skip
_REDUCE = {"mean": np.mean, "max": np.max, "min": np.min}


def summary_catalog() -> list[SignalSpec]:
    return [
        SignalSpec(EQUIPMENT, n, u, "derived", tr, en, derivation=DERIVATION + "; 15 dk özet")
        for n, u, _, _, tr, en in SUMMARIES
    ]


def window_end(at: datetime, window: timedelta = SUMMARY_WINDOW) -> datetime:
    """`at`'in düştüğü pencerenin sonu; pencere (son − süre, son] ve saat başına hizalı."""
    size = int(window.total_seconds())
    return datetime.fromtimestamp(-(-int(at.timestamp()) // size) * size, UTC)


class Summarizer:
    """Değerlendirmeleri pencere pencere toplar; biten pencerenin özetini bir kez verir.

    Pencere (son − 15 dk, son] aralığıdır ve sonunun zamanıyla damgalanır (dönem sonu, sayaçlardaki
    gibi). Sonundaki ya da sonrasındaki ilk ölçüm gelince kapanır. Toplu değerlendirmede son, yarım
    kalan pencere gönderilmez; canlı kipte aynı nesne sürdürülürse sonradan tamamlanır. Donmuş sayılan
    ölçümler değerlendirmede olmadığı için özete de girmez.
    """

    def __init__(self, site_id: str, window: timedelta = SUMMARY_WINDOW):
        self.site_id, self.window = site_id, window
        self.open: dict[datetime, dict[str, list[float]]] = {}
        self.latest: datetime | None = None

    def add(self, a: Assessment) -> list[Sample]:
        for i, at in enumerate(a.times):
            bucket = self.open.setdefault(window_end(at, self.window), {n: [] for n, *_ in SUMMARIES})
            for name, _, attr, _, _, _ in SUMMARIES:
                bucket[name].append(float(getattr(a, attr)[i]))
            self.latest = at if self.latest is None else max(self.latest, at)
        out = []
        for end in sorted(e for e in self.open if self.latest is not None and e <= self.latest):
            bucket = self.open.pop(end)
            for name, unit, _, how, _, _ in SUMMARIES:
                value = float(_REDUCE[how](bucket[name]))
                out.append(Sample(self.site_id, EQUIPMENT, name, end, value, unit, derived=True))
        return out
