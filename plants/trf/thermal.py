"""Yağlı trafonun ısıl modeli: IEC 60076-7 fark denklemleri.

Model üç birinci dereceden denklemdir. Değişkenler:

- θo  üst yağ sıcaklığı (°C, mutlak),
- Δθh1, Δθh2  sıcak nokta artışının iki bileşeni (K); Δθh = Δθh1 − Δθh2.

Her zaman adımında (Dt, dakika):

    Dθo   = Dt / (k11·τo)     · [ ((1 + K²R) / (1 + R))^x · Δθor − (θo − θa) ]
    DΔθh1 = Dt / (k22·τw)     · [ k21 · Hgr · K^y − Δθh1 ]
    DΔθh2 = Dt / (τo / k22)   · [ (k21 − 1) · Hgr · K^y − Δθh2 ]
    θh    = θo + Δθh1 − Δθh2

K yük faktörü (akım / anma akımı), R anma yükteki yük kaybının boşta kayba oranı, θa ortam sıcaklığı.
İki bileşenli sıcak nokta terimi, yük ani arttığında sargının yağdan hızlı ısınmasını ve yağın
sonradan yetişmesini (aşma) temsil eder. k21 = 1 olduğunda ikinci bileşen sıfırdır.

Ortam sıcaklığı θo denkleminin içindedir: üst yağ, ortamdaki değişimi τo gecikmesiyle izler.
Tarayıcıdaki sayfa artışı ortamdan bağımsız hesaplayıp ortamı sonradan ekliyor; fark
`docs/dogrulama/01-termal-model.md` içinde ölçülmüştür.
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ThermalParams:
    delta_theta_or: float  # K, anma yükte üst yağ artışı (ısınma deneyinden)
    hgr: float  # K, anma yükte sıcak nokta ile üst yağ farkı, H·gr
    R: float  # anma yükte yük kaybı / boşta kayıp
    x: float  # yağ üssü
    y: float  # sargı üssü
    k11: float
    k21: float
    k22: float
    tau_o: float  # dk, yağ zaman sabiti
    tau_w: float  # dk, sargı zaman sabiti

    def __post_init__(self):
        for name in ("delta_theta_or", "hgr", "R", "x", "y", "k11", "k22", "tau_o", "tau_w"):
            if not getattr(self, name) > 0:
                raise ValueError(f"{name} pozitif olmalı")
        if self.k21 < 1:
            raise ValueError("k21 en az 1 olmalı")

    def time_constants(self) -> tuple[float, float, float]:
        """Üç denklemin etkin zaman sabitleri (dk): yağ, sargı, yağın sıcak noktaya etkisi."""
        return self.k11 * self.tau_o, self.k22 * self.tau_w, self.tau_o / self.k22

    def top_oil_rise(self, K: float) -> float:
        """K yükünde, sürekli durumda üst yağ artışı (K)."""
        return ((1 + K * K * self.R) / (1 + self.R)) ** self.x * self.delta_theta_or

    def hot_spot_gradient(self, K: float) -> float:
        """K yükünde, sürekli durumda sıcak nokta ile üst yağ farkı (K)."""
        return self.hgr * K**self.y


def onan_defaults(
    kva: float, p0: float, pk: float, delta_theta_or: float | None = None, hgr: float | None = None
) -> ThermalParams:
    """ONAN soğutmalı trafo için IEC 60076-7'nin önerdiği ısıl katsayılar.

    2500 kVA'ya kadar dağıtım trafosu, üstü orta güç trafosu sayılır. Δθor ve Hgr standardın değil
    bu projenin varsayımıdır; gerçek değerler trafonun ısınma deneyinden gelir.
    """
    if kva <= 0 or p0 <= 0 or pk <= 0:
        raise ValueError("Güç ve kayıplar pozitif olmalı")
    if kva <= 2500:
        coeffs = dict(x=0.8, y=1.6, k11=1.0, k21=1.0, k22=2.0, tau_o=180.0, tau_w=4.0)
        rises = (55.0, 23.0)
    else:
        coeffs = dict(x=0.8, y=1.3, k11=0.5, k21=2.0, k22=2.0, tau_o=210.0, tau_w=10.0)
        rises = (52.0, 26.0)
    return ThermalParams(
        delta_theta_or=rises[0] if delta_theta_or is None else delta_theta_or,
        hgr=rises[1] if hgr is None else hgr,
        R=pk / p0,
        **coeffs,
    )


def steady_state(p: ThermalParams, K: float, theta_a: float) -> tuple[float, float]:
    """Sabit yük ve ortamda ulaşılan (üst yağ, sıcak nokta) sıcaklıkları, °C."""
    theta_o = theta_a + p.top_oil_rise(K)
    return theta_o, theta_o + p.hot_spot_gradient(K)


@dataclass
class OilThermal:
    """Isıl durum ve onu ilerleten açık Euler adımı."""

    p: ThermalParams
    theta_o: float
    dh1: float
    dh2: float
    max_substep: float = 1.0  # dk

    def __post_init__(self):
        # Standart, adımın en küçük zaman sabitinin yarısını aşmamasını ister; aşarsa çözüm salınır.
        limit = min(self.p.time_constants()) / 2
        if not 0 < self.max_substep <= limit:
            raise ValueError(f"Alt adım 0 ile {limit:.2f} dk arasında olmalı")

    @classmethod
    def steady(cls, p: ThermalParams, K: float, theta_a: float, max_substep: float = 1.0) -> "OilThermal":
        """K yükünde ve θa ortamda uzun süredir çalışan trafo."""
        g = p.hot_spot_gradient(K)
        return cls(p, theta_a + p.top_oil_rise(K), p.k21 * g, (p.k21 - 1) * g, max_substep)

    @property
    def theta_h(self) -> float:
        return self.theta_o + self.dh1 - self.dh2

    def step(self, K: float, theta_a: float, dt: float) -> None:
        """Durumu `dt` dakika ilerletir; yük ve ortam bu süre boyunca sabit kabul edilir."""
        if dt <= 0:
            raise ValueError("Adım pozitif olmalı")
        p = self.p
        n = math.ceil(dt / self.max_substep - 1e-12)
        h = dt / n
        target_o = p.top_oil_rise(K)
        g = p.hot_spot_gradient(K)
        for _ in range(n):
            self.theta_o += h / (p.k11 * p.tau_o) * (target_o - (self.theta_o - theta_a))
            self.dh1 += h / (p.k22 * p.tau_w) * (p.k21 * g - self.dh1)
            self.dh2 += h / (p.tau_o / p.k22) * ((p.k21 - 1) * g - self.dh2)


def step_response(p: ThermalParams, K0: float, K1: float, theta_a: float, t: float) -> tuple[float, float]:
    """Analitik çözüm: K0'da dengedeki trafo t=0'da K1'e geçer; t dakika sonra (θo, θh), °C.

    Fark denklemlerinin sürekli zamandaki karşılığı doğrusal ve birbirinden bağımsız üç denklemdir;
    her biri üstel olarak yeni dengesine gider. Sayısal çözüm bununla karşılaştırılarak doğrulanır.
    """
    t_o, t_1, t_2 = p.time_constants()
    o0 = p.top_oil_rise(K0)
    o1 = p.top_oil_rise(K1)
    g0, g1 = p.hot_spot_gradient(K0), p.hot_spot_gradient(K1)
    theta_o = theta_a + o1 + (o0 - o1) * math.exp(-t / t_o)
    dh1 = p.k21 * (g1 + (g0 - g1) * math.exp(-t / t_1))
    dh2 = (p.k21 - 1) * (g1 + (g0 - g1) * math.exp(-t / t_2))
    return theta_o, theta_o + dh1 - dh2
