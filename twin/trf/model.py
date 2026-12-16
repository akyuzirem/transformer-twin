"""İkizin üst yağ modeli: IEC 60076-7 ve yük kaybının sıcaklık düzeltmesi.

Benzeticiden bağımsız bir yazımdır; aynı standardın denklemlerini ölçüm dizisi üzerinde çalıştırır:

- Ölçümler arasında yük ve hava doğrusal olarak ara değerlenir; fizik 1 dakikalık adımla ilerler.
- Her parçanın başında üst yağ durumu ölçümden alınır (ölçülen değer, sensör sapması düzeltilerek).
- Yük kaybı sargı sıcaklığıyla artar: K²R terimi (T + θw)/(T + 75) katına çıkar. İkiz kaçak kayıpları
  ayırmaz, bütün yük kaybını direnç kaybı sayar; benzetici ayırır. Bu bilinçli bir model farkıdır.
"""

import math
from dataclasses import dataclass

import numpy as np

from plants.trf.thermal import ThermalParams

from .observe import Observations

RESISTANCE_T = {"copper": 235.0, "aluminium": 225.0}
REFERENCE_C = 75.0


@dataclass(frozen=True)
class TwinModel:
    params: ThermalParams
    offset: float = 0.0  # ölçülen − model üst yağı, K (varsayılan kalibrasyonda kullanılmaz)
    resistance: bool = True
    winding: str = "copper"
    substep: float = 1.0  # dk


def predict_top_oil(model: TwinModel, obs: Observations) -> tuple[np.ndarray, np.ndarray]:
    """Ölçüm anlarında üst yağ ve sıcak nokta artışı (θh − θo) tahmini, °C ve K.

    Üst yağ, ölçülen değer cinsinden verilir (sapma eklenmiş); ölçümle doğrudan karşılaştırılır.
    """
    p = model.params
    T = RESISTANCE_T[model.winding]
    a_o = 1 / (p.k11 * p.tau_o)
    a_1 = 1 / (p.k22 * p.tau_w)
    a_2 = 1 / (p.tau_o / p.k22)
    out_o = np.empty(len(obs))
    out_g = np.empty(len(obs))
    for i in range(len(obs)):
        K, ta = obs.K[i], obs.theta_a[i]
        if i == 0 or obs.segment[i] != obs.segment[i - 1]:
            theta_o = obs.theta_o[i] - model.offset
            g = p.hgr * K**p.y
            dh1, dh2 = p.k21 * g, (p.k21 - 1) * g
        else:
            span = obs.minutes[i] - obs.minutes[i - 1]
            n = max(1, math.ceil(span / model.substep - 1e-9))
            h = span / n
            K0, t0 = obs.K[i - 1], obs.theta_a[i - 1]
            for k in range(1, n + 1):
                f = k / n
                Kk = K0 + (K - K0) * f
                tak = t0 + (ta - t0) * f
                if model.resistance:
                    theta_w = theta_o + (dh1 - dh2) / 2
                    Kk *= math.sqrt((T + theta_w) / (T + REFERENCE_C))
                rise = ((1 + Kk * Kk * p.R) / (1 + p.R)) ** p.x * p.delta_theta_or
                g = p.hgr * Kk**p.y
                theta_o += h * a_o * (rise - (theta_o - tak))
                dh1 += h * a_1 * (p.k21 * g - dh1)
                dh2 += h * a_2 * ((p.k21 - 1) * g - dh2)
        out_o[i] = theta_o + model.offset
        out_g[i] = dh1 - dh2
    return out_o, out_g
