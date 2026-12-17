"""Sıcak noktanın kestirimi ve belirsizliği.

Üst yağ ölçüldüğünde IEC 60076-7 sıcak noktayı ölçülen üst yağın üstüne kurmayı önerir:
θh = θo(ölçülen) + Δθh. Δθh'yi belirleyen Hgr, y ve τw üst yağ ölçümünden öğrenilemez
(docs/dogrulama/02-benzetici.md, Bulgu 2). Bu yüzden onlar için bir **önsel** (prior) gerekir:

- fabrika ısınma deneyi raporunda Hgr varsa dar bir aralık,
- yoksa anma değeri etrafında geniş bir aralık.

Kestirim Monte Carlo ile yapılır: önselden ve sensör toleransından örnekler çekilir, her biri için
sıcak nokta dizisi hesaplanır, her anın yüzdelikleri alınır.
"""

import random
from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np

from plants.trf.sensors import PT100_CLASSES

from .calibrate import Calibration
from .model import predict_top_oil
from .observe import Observations


@dataclass(frozen=True)
class HotSpotPrior:
    """Ölçümden öğrenilemeyen parametreler için önsel: anma değerinin ±yayılımı (düzgün)."""

    hgr_spread: float = 0.20
    tau_w_spread: float = 0.30
    sensor_class: str = "B"  # üst yağ sensörünün föydeki sınıfı
    source: str = "Isınma deneyi raporu yok: anma değeri etrafında varsayılan aralık"


@dataclass
class HotSpotEstimate:
    times: list[datetime]
    median: np.ndarray
    low: np.ndarray  # %5
    high: np.ndarray  # %95


def estimate_hot_spot(
    obs: Observations,
    cal: Calibration,
    prior: HotSpotPrior = HotSpotPrior(),
    draws: int = 200,
    seed: int = 0,
    top_oil: np.ndarray | None = None,
    top_oil_std: np.ndarray | None = None,
) -> HotSpotEstimate:
    """Varsayılan: sıcak nokta ölçülen üst yağın üstüne kurulur. Kalman filtresinin üst yağı
    (`top_oil`, `top_oil_std`; sensör kayması ayıklanmış) verilirse onun üstüne kurulur."""
    rng = random.Random(seed)
    base_oil = obs.theta_o if top_oil is None else top_oil
    base = cal.model
    samples = np.empty((draws, len(obs)))
    for j in range(draws):
        p = replace(
            base.params,
            hgr=base.params.hgr * (1 + rng.uniform(-prior.hgr_spread, prior.hgr_spread)),
            tau_w=base.params.tau_w * (1 + rng.uniform(-prior.tau_w_spread, prior.tau_w_spread)),
        )
        _, gradient = predict_top_oil(replace(base, params=p), obs)
        # Sensörün sabit hatası föydeki bant içinde herhangi bir yerde olabilir.
        position = rng.uniform(-1, 1)
        bias = position * np.array([PT100_CLASSES[prior.sensor_class](t) for t in base_oil])
        oil = base_oil if top_oil_std is None else base_oil + rng.gauss(0, 1) * top_oil_std
        samples[j] = oil - bias + gradient
    low, median, high = np.percentile(samples, [5, 50, 95], axis=0)
    return HotSpotEstimate(list(obs.times), median, low, high)
