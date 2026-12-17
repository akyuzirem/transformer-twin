"""Veri kalitesi ön denetimi: donan üst yağ sensörü.

Donan bir kanal son değerini tekrarlar; zaman damgası ilerler, kalite "good" görünür
(`plants/core/scenarios.py`, `StuckSensor`). Ama sağlam bir sensör de 0,1 K çözünürlükte, sıcaklık
yavaş değişirken aynı değeri tekrarlayabilir. Bu yüzden sabit bir "N kez aynı" kuralı ya yanlış alarm
verir ya geç kalır. Bunun yerine:

1. **Beklenen değişim.** Her adımda üst yağın ne kadar değişmesi gerektiği yalnızca yük ve havadan,
   ölçülen sıcaklığa bakmadan hesaplanır (kalibre edilmiş modelin açık döngü tahmini).
2. **Tekrar olasılığı.** Okuma = yuvarla((θ + gürültü) / q)·q ise ardışık iki okumanın aynı çıkma
   olasılığı, fark Δ ~ N(d, s²) için E[max(0, 1 − |Δ|/q)]'dur. Bu üçgen ile normal dağılımın
   evrişimidir ve kapalı biçimde hesaplanır. Etkin yayılım s, sağlıklı eğitim penceresinde en
   büyük olabilirlikle öğrenilir; sensör gürültüsünün zaman ilintisini de içine alır.
3. **Kanıt.** Bir tekrar dizisi boyunca "donmuş" açıklamasının sağlama karşı kanıtı −Σ log p'dir;
   donmuş bir kanal için tekrar olasılığı 1'dir. Değer değişince dizi biter. Kanıt eşiği aşınca o
   andan sonraki tekrarlar ikize verilmez. Karar nedenseldir: her an yalnızca o ana kadarki veriye bakar.

Eşik, trafoya özgüdür. Sağlıklı eğitim penceresinde görülen en büyük dizi kanıtının iki katı alınır,
en az 1000:1. Ardışık tekrarlar birbirinden bağımsız değildir; bu yüzden olasılık modeline değil,
eğitimde görülen en büyük değere dayanılır.
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import norm

from .model import TwinModel, predict_top_oil
from .observe import Observations

FLOOR = math.log(1000)
P_MIN = 1e-9


def repeat_probability(d: np.ndarray, spread: float, resolution: float) -> np.ndarray:
    """Ardışık iki okumanın aynı çıkma olasılığı: E[max(0, 1 − |Δ|/q)], Δ ~ N(d, s²)."""
    q, s = resolution, spread

    def ramp(c):  # E[(Δ + c)⁺]
        z = (d + c) / s
        return (d + c) * norm.cdf(z) + s * norm.pdf(z)

    p = (ramp(q) - 2 * ramp(0.0) + ramp(-q)) / q
    return np.clip(p, P_MIN, 1 - P_MIN)


def expected_change(model: TwinModel, obs: Observations) -> np.ndarray:
    """Her ölçümde, bir önceki ölçüme göre beklenen üst yağ değişimi; ilk ölçümde ve kesintiden sonra 0."""
    oil, _ = predict_top_oil(model, obs)
    d = np.diff(oil, prepend=oil[0])
    d[np.r_[True, obs.segment[1:] != obs.segment[:-1]]] = 0.0
    return d


def _repeats(obs: Observations) -> np.ndarray:
    r = np.r_[False, obs.theta_o[1:] == obs.theta_o[:-1]]
    r[np.r_[True, obs.segment[1:] != obs.segment[:-1]]] = False
    return r


def _run_evidence(repeats: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Her an, o ana kadar süren tekrar dizisinin kanıtı (dizi yoksa 0)."""
    out = np.zeros(len(p))
    acc = 0.0
    for i, (rep, pi) in enumerate(zip(repeats, p, strict=True)):
        acc = acc - math.log(pi) if rep else 0.0
        out[i] = acc
    return out


@dataclass(frozen=True)
class StuckCheck:
    spread: float  # ardışık okuma farkının etkin yayılımı s, K
    limit: float  # dizi kanıtı eşiği
    resolution: float = 0.1  # föyden, K

    @classmethod
    def fit(cls, model: TwinModel, train: Observations, resolution: float = 0.1) -> "StuckCheck":
        """Sağlıklı pencerede yayılımı en büyük olabilirlikle, eşiği görülen en büyük dizi kanıtından öğrenir."""
        return cls.from_changes(expected_change(model, train), train, resolution)

    @classmethod
    def from_changes(cls, d: np.ndarray, train: Observations, resolution: float = 0.1) -> "StuckCheck":
        """`fit` ile aynı; beklenen değişim `d` dışarıdan verilir."""
        r = _repeats(train)
        valid = np.r_[False, train.segment[1:] == train.segment[:-1]]

        def nll(log_s):
            p = repeat_probability(d[valid], math.exp(log_s), resolution)
            return -float(np.sum(np.where(r[valid], np.log(p), np.log1p(-p))))

        log_s = minimize_scalar(nll, bounds=(math.log(1e-3), math.log(5.0)), method="bounded").x
        spread = math.exp(log_s)
        seen = _run_evidence(r, repeat_probability(d, spread, resolution))
        return cls(spread, max(FLOOR, 2 * float(seen.max())), resolution)

    def evidence(self, model: TwinModel, obs: Observations) -> np.ndarray:
        d = expected_change(model, obs)
        return _run_evidence(_repeats(obs), repeat_probability(d, self.spread, self.resolution))

    def flags(self, model: TwinModel, obs: Observations) -> np.ndarray:
        """Donmuş sayılıp ikize verilmeyecek ölçümler (nedensel: eşik aşıldıktan sonraki tekrarlar)."""
        return self.evidence(model, obs) > self.limit
