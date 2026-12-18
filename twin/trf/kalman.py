"""Durum kestirimi: üst yağ modeli üzerinde genişletilmiş Kalman filtresi.

Kalibrasyon geçmiş bir pencereye bakıp parametreleri bir kez ayarlar. Filtre ise her yeni ölçümde
iki adım atar:

1. **Tahmin:** model durumu bir sonraki ölçüm anına ilerletir; belirsizlik (P) süreç gürültüsüyle büyür.
2. **Düzeltme:** ölçüm ile tahmin arasındaki fark (yenilik, innovation) iki belirsizliğe göre tartılır;
   durum o kadar kaydırılır, belirsizlik küçülür.

**Durum** x = [θo, c, ċ, b, ḃ]:

- θo  modelin üst yağı (kalibrasyondaki gibi ölçüm çerçevesinde: sensörün kalibrasyon anındaki sabit
  hatası içinde),
- c   ısıl direnç çarpanı (soğutma): Δθor = P·Rth ve τo = C·Rth olduğu için ikisi de c katına çıkar;
  kalibrasyon anında 1; ċ onun değişim hızı, 1/gün,
- b   sensörün kalibrasyondan bu yana kayması, K; kalibrasyon anında 0; ḃ onun değişim hızı, K/gün.

Soğutmanın bozulması da sensörün kayması da günler içinde, yumuşak gelişir. Bu yüzden c ve b'nin
kendisi değil, değişim hızları rastgele yürür (integrated random walk): neden değişeceklerini bilmiyoruz,
yalnızca hızlarının ne kadar çabuk değişebileceğini varsayıyoruz (`KalmanTuning`). Hızın kendisi
rastgele yürüseydi c, saatlik model hatalarını da izleyebilir ve sensör kaymasını taklit edebilirdi.

İki değişim ölçümde farklı iz bırakır: b ölçümü hemen ve her yükte aynı kaydırır; c ise üst yağı τo
gecikmesiyle ve yükle büyüyerek değiştirir. Ayrılabilmeleri yükün ve havanın değişmesine bağlıdır.

**Ölçüm:** z = θo + b + v. v, sensör gürültüsü ve çözünürlükten gelir.

Sıcak nokta durumda yoktur: ölçümden öğrenilemez (02. rapor, Bulgu 2); yükle belirlenen bir fark olarak
modelden hesaplanır ve belirsizliği önselden gelir (`hotspot.py`).

Model c ve θo'nun çarpımını içerdiği için doğrusal değildir. Genişletilmiş Kalman filtresi (EKF) her
adımda modeli o anki tahmin etrafında doğrusallaştırır (Jacobian F).
"""

import math
from dataclasses import dataclass

import numpy as np

from .model import TwinModel, loss_scale
from .observe import Observations

MINUTES_PER_DAY = 1440.0

H = np.array([1.0, 0.0, 0.0, 1.0, 0.0])  # ölçüm = θo + b
N = 5


@dataclass(frozen=True)
class KalmanTuning:
    """Filtrenin varsayımları.

    - `oil_per_day`: modelin açıklayamadığı üst yağ değişimi (model hatası), K/√gün. Sağlıklı veride
      yeniliklerin tutarlı olacağı değere ayarlanır (`tune_oil_noise`).
    - `cooling_trend_per_day`: ısıl direnç çarpanının değişim hızının bir günde tipik değişimi, (1/gün)/√gün.
      0: soğutma değişmez.
    - `bias_trend_per_day`: sensör kayma hızının bir günde tipik değişimi, (K/gün)/√gün. 0: sensör kaymaz.
    - `measurement_std`: sensör gürültüsü ve çözünürlüğü, K (föyden: 0,1 K gürültü, 0,1 K çözünürlük).
    """

    oil_per_day: float = 0.3
    cooling_trend_per_day: float = 0.0
    bias_trend_per_day: float = 0.0
    measurement_std: float = math.hypot(0.1, 0.1 / math.sqrt(12))
    initial_cooling_std: float = 0.0
    initial_bias_std: float = 0.0

    def q_per_minute(self) -> np.ndarray:
        sigma = [self.oil_per_day, 0.0, self.cooling_trend_per_day, 0.0, self.bias_trend_per_day]
        return np.diag(sigma) ** 2 / MINUTES_PER_DAY


# Ölçümü açıklayan yarışan varsayımlar. Hızlar, beklenen olayların ölçeğinde seçilir: birkaç günde
# %5–10'luk soğutma bozulması (günde 0,05'e varan hız) ve günde 0,5 K'e varan sensör kayması.
HYPOTHESES = {
    "saglikli": KalmanTuning(),
    "sogutma": KalmanTuning(cooling_trend_per_day=0.05, initial_cooling_std=0.005),
    "sensor": KalmanTuning(bias_trend_per_day=0.5, initial_bias_std=0.05),
}


@dataclass
class KalmanResult:
    times: list
    x: np.ndarray  # (n, 5) düzeltmeden sonra durum: θo, c, ċ, b, ḃ
    std: np.ndarray  # (n, 5) düzeltmeden sonra standart sapma
    innovation: np.ndarray  # ölçüm − tahmin (düzeltmeden önce)
    innovation_var: np.ndarray  # S = H P Hᵀ + R
    gradient: np.ndarray  # sıcak nokta − üst yağ, modelden (c'den bağımsız)
    state: "FilterState | None" = None  # son ölçümden sonraki durum: filtreyi kaldığı yerden sürdürmek için

    @property
    def nis(self) -> np.ndarray:
        """Normalleştirilmiş yenilik karesi: filtre tutarlıysa ortalaması 1'dir (χ², 1 serbestlik)."""
        return self.innovation**2 / self.innovation_var

    @property
    def top_oil(self) -> np.ndarray:
        """Sensör kayması ayıklanmış üst yağ (kalibrasyon çerçevesinde)."""
        return self.x[:, 0]

    @property
    def top_oil_std(self) -> np.ndarray:
        return self.std[:, 0]

    @property
    def cooling(self) -> np.ndarray:
        return self.x[:, 1]

    @property
    def bias(self) -> np.ndarray:
        return self.x[:, 3]


@dataclass(frozen=True)
class GapError:
    """Veri kesintisinin sonunda üst yağ tahmininin tipik hatası, kesinti süresine göre (ölçümden öğrenilir).

    Kesinti sırasında yük ve hava da bilinmez; filtre onları dünün aynı saatleriyle doldurur (önceki gün
    yoksa doğrusal ara değerler). Bu girdi hatası
    süreç gürültüsünde yoktur; ondan gelen belirsizlik, kesintinin sonunda P'ye eklenir.
    """

    minutes: tuple[float, ...]
    rms: tuple[float, ...]  # K

    def variance(self, span: float) -> float:
        return float(np.interp(span, (0.0, *self.minutes), (0.0, *(e * e for e in self.rms))))


@dataclass(frozen=True)
class FilterState:
    """Filtrenin bir ölçümden sonraki durumu. `run_filter(..., state=, start=)` ile sürdürülür."""

    x: np.ndarray
    P: np.ndarray
    dh1: float
    dh2: float


def run_filter(
    model: TwinModel,
    obs: Observations,
    tuning: KalmanTuning = KalmanTuning(),
    gap: GapError | None = None,
    state: FilterState | None = None,
    start: int = 0,
) -> KalmanResult:
    """Filtreyi `obs` üzerinde koşar. Canlı kullanım için kaldığı yerden sürdürülebilir: `state`, `obs`
    içindeki `start - 1`. ölçümden sonraki durumdur; sonuç yalnızca `start` ve sonrasını içerir. Önceki
    ölçümler kesinti doldurma (dünün aynı saatleri) için bağlam olarak kalır."""
    if (state is None) != (start == 0):
        raise ValueError("Sürdürmek için hem durum hem başlangıç sırası gerekli")
    p = model.params
    a_o = 1 / (p.k11 * p.tau_o)
    a_1 = 1 / (p.k22 * p.tau_w)
    a_2 = 1 / (p.tau_o / p.k22)
    q = tuning.q_per_minute()
    r = tuning.measurement_std**2
    n = len(obs)
    usual = float(np.median(np.diff(obs.minutes))) if n > 1 else 0.0
    count = n - start

    xs = np.empty((count, N))
    stds = np.empty((count, N))
    innov = np.empty(count)
    svar = np.empty(count)
    grad = np.empty(count)

    sb, sc = tuning.initial_bias_std, tuning.initial_cooling_std
    x = np.array([obs.theta_o[0], 1.0, 0.0, 0.0, 0.0])
    # İlk ölçüm θo + b'yi verir: θo'nun belirsizliği ölçümünkü artı b'ninki, ikisi ters ilişkili.
    P = np.zeros((N, N))
    P[0, 0], P[1, 1], P[3, 3] = r + sb * sb, sc * sc, sb * sb
    P[0, 3] = P[3, 0] = -sb * sb
    F = np.eye(N)
    g0 = p.hgr * obs.K[0] ** p.y
    dh1, dh2 = p.k21 * g0, (p.k21 - 1) * g0
    if state is not None:
        x, P, dh1, dh2 = state.x.copy(), state.P.copy(), state.dh1, state.dh2

    for i in range(start, n):
        if i > 0:
            span = obs.minutes[i] - obs.minutes[i - 1]
            steps = max(1, math.ceil(span / model.substep - 1e-9))
            h = span / steps
            K0, t0 = obs.K[i - 1], obs.theta_a[i - 1]
            # Kesintide yük ve hava bilinmez: dünün aynı saatleri, iki uçtaki ölçüme uyacak biçimde kaydırılır.
            daily = span > 1.5 * usual and obs.minutes[i - 1] - MINUTES_PER_DAY >= obs.minutes[0]
            if daily:
                m0, m1 = obs.minutes[i - 1] - MINUTES_PER_DAY, obs.minutes[i] - MINUTES_PER_DAY
                dK0 = K0 - np.interp(m0, obs.minutes, obs.K)
                dK1 = obs.K[i] - np.interp(m1, obs.minutes, obs.K)
                da0 = t0 - np.interp(m0, obs.minutes, obs.theta_a)
                da1 = obs.theta_a[i] - np.interp(m1, obs.minutes, obs.theta_a)
            for k in range(1, steps + 1):
                f = k / steps
                if daily:
                    m = m0 + (m1 - m0) * f
                    Kk = float(np.interp(m, obs.minutes, obs.K)) + dK0 + (dK1 - dK0) * f
                    tak = float(np.interp(m, obs.minutes, obs.theta_a)) + da0 + (da1 - da0) * f
                else:
                    Kk = K0 + (obs.K[i] - K0) * f
                    tak = t0 + (obs.theta_a[i] - t0) * f
                theta_o, c = x[0], x[1]
                # Günlük biçimle ara değer kestirimi, yükün sıfıra indiği saatlerde (güneş, gece) eksiye
                # inebilir; akım eksi olamaz ve eksi yük kesirli üste NaN verir.
                Kk = max(0.0, Kk) * loss_scale(model, theta_o + (dh1 - dh2) / 2)
                rise = ((1 + Kk * Kk * p.R) / (1 + p.R)) ** p.x * p.delta_theta_or
                g = p.hgr * Kk**p.y
                # c ısıl direnç çarpanı: Δθor = P·Rth ve τo = C·Rth, ikisi de c katına çıkar.
                # dθo/dt = (c·artış − (θo − θa)) / (k11·τo·c) = (artış − (θo − θa)/c) / (k11·τo)
                x[0] = theta_o + h * a_o * (rise - (theta_o - tak) / c)
                x[1] += h / MINUTES_PER_DAY * x[2]
                x[3] += h / MINUTES_PER_DAY * x[4]
                dh1 += h * a_1 * (p.k21 * g - dh1)
                dh2 += h * a_2 * ((p.k21 - 1) * g - dh2)
                # Jacobian: direnç düzeltmesinin θo'ya küçük etkisi ihmal edilir.
                F[0, 0] = 1 - h * a_o / c
                F[0, 1] = h * a_o * (theta_o - tak) / (c * c)
                F[1, 2] = F[3, 4] = h / MINUTES_PER_DAY
                P = F @ P @ F.T + q * h
            if gap is not None and span > 1.5 * usual:
                P[0, 0] += gap.variance(span)
        # Düzeltme
        y = obs.theta_o[i] - (x[0] + x[3])
        s = float(H @ P @ H) + r
        gain = P @ H / s
        x = x + gain * y
        IKH = np.eye(N) - np.outer(gain, H)
        P = IKH @ P @ IKH.T + r * np.outer(gain, gain)  # Joseph biçimi: sayısal olarak simetrik kalır

        j = i - start
        xs[j] = x
        stds[j] = np.sqrt(np.diag(P))
        innov[j] = y
        svar[j] = s
        grad[j] = dh1 - dh2
    return KalmanResult(
        list(obs.times[start:]), xs, stds, innov, svar, grad, FilterState(x.copy(), P.copy(), dh1, dh2)
    )


def log_likelihood(result: KalmanResult) -> np.ndarray:
    """Her ölçümün, filtrenin tahminine göre log-olabilirliği. Toplamı, varsayımın veriyi ne kadar iyi
    açıkladığıdır; iki varsayımın farkı log Bayes çarpanıdır (eşit önsel olasılıkla)."""
    return -0.5 * (np.log(2 * math.pi * result.innovation_var) + result.nis)


def compare(model: TwinModel, obs: Observations, hypotheses: dict = HYPOTHESES) -> dict[str, np.ndarray]:
    """Her varsayım için birikimli log-olabilirlik dizisi."""
    return {name: np.cumsum(log_likelihood(run_filter(model, obs, t))) for name, t in hypotheses.items()}


def tune_oil_noise(model: TwinModel, obs: Observations, low: float = 0.01, high: float = 10.0) -> float:
    """Sağlıklı bir pencerede ortalama NIS'i 1 yapan model hatası (K/√gün), ikiye bölmeyle.

    Yalnızca ölçülebilen yeniliklere dayanır; cevap anahtarını kullanmaz. Q büyüdükçe S büyür, NIS küçülür.
    """
    for _ in range(30):
        mid = math.sqrt(low * high)
        nis = run_filter(model, obs, KalmanTuning(oil_per_day=mid)).nis.mean()
        low, high = (mid, high) if nis > 1 else (low, mid)
    return math.sqrt(low * high)


def _without(obs: Observations, drop: np.ndarray) -> Observations:
    keep = ~drop
    return Observations(
        [t for t, k in zip(obs.times, keep, strict=True) if k],
        obs.minutes[keep],
        obs.K[keep],
        obs.theta_a[keep],
        obs.theta_o[keep],
        obs.segment[keep],
    )


def learn_gap_error(
    model: TwinModel,
    obs: Observations,
    tuning: KalmanTuning,
    hours: tuple[float, ...] = (1, 2, 3, 6, 12),
    every_hours: float = 3,
    lead_hours: float = 25,
) -> GapError:
    """Sağlıklı bir pencerede yapay kesintiler açar: her biri için kesintiden sonraki ilk ölçümdeki
    yeniliğin karesel ortalamasını (ölçüm gürültüsü çıkarılarak) kaydeder. Yalnızca telemetri kullanılır."""
    rms = []
    for length in hours:
        errors = []
        start = lead_hours * 60
        while start + length * 60 < obs.minutes[-1]:
            end = start + length * 60
            near = (obs.minutes >= start - lead_hours * 60) & (obs.minutes <= end + 1e-9)
            piece = _without(obs, ~near | ((obs.minutes > start) & (obs.minutes < end)))
            if len(piece) > 2 and piece.minutes[-1] >= end - 1e-9:
                errors.append(run_filter(model, piece, tuning).innovation[-1])
            start += every_hours * 60
        mse = float(np.mean(np.square(errors))) - tuning.measurement_std**2
        rms.append(math.sqrt(max(mse, 0.0)))
    return GapError(tuple(h * 60 for h in hours), tuple(rms))
