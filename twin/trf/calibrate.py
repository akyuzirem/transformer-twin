"""Üst yağ modelinin kalibrasyonu: çıktı hatası yöntemiyle en küçük kareler.

Model, ölçülen akım ve havayla bütün pencere boyunca çalıştırılır; ölçülen ile tahmin edilen üst yağ
arasındaki farkların kareler toplamı en küçüklenir. Serbest parametreler anma değerinin çarpanı
olarak, logaritmik ölçekte aranır: hep pozitif kalırlar ve aynı göreli adımla ilerlerler.

**Güven aralıkları.** En küçük karelerin kovaryansı s²·(JᵀJ)⁻¹ hataların bağımsız olduğunu varsayar.
Artıklar ilişkiliyse (birinci dereceden özbağlanım, φ) bilgi azdır: kovaryans (1 + φ)/(1 − φ)
katıyla büyütülür. Bu bir yaklaşıklamadır; ikisi de raporlanır.

Bu iki aralık yalnızca gürültüden gelen belirsizliği gösterir. Veri ne kadar uzun olursa olsun
daralmayan iki sistematik kaynak daha vardır ve aralığa eklenir (docs/dogrulama/07-mevsim.md):

- Sensörün sabit hatası: föydeki sınıf bandının içinde, bilinmeyen bir yerde (düzgün). Sabit bir
  kayma Δθor'a karışır.
- Kaçak kayıp payı: deney raporu yoksa yalnızca tipik aralığı bilinir.

Etkileri doğrusal duyarlılıkla hesaplanır: artık Δr kadar değişirse parametre −(JᵀJ)⁻¹JᵀΔr kadar kayar.
"""

from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import least_squares

from plants.trf.sensors import PT100_CLASSES
from plants.trf.thermal import ThermalParams

from .model import DEFAULT_STRAY, TwinModel, predict_top_oil
from .observe import Observations

# Veri yalnızca bu ikisini birbirinden ayırabiliyor (docs/dogrulama/03-kalibrasyon.md, Bulgu 1).
# R fabrika test raporundaki ölçülmüş kayıplardan gelir; sensör sapması Δθor'un içinde kalır.
FREE = ("delta_theta_or", "tau_o")
# Deney raporu yokken kaçak kayıp payının belirsizliği: tipik %5–15 aralığında düzgün, std = 0,1/√12.
STRAY_STD = 0.1 / 12**0.5


@dataclass
class Calibration:
    names: tuple[str, ...]  # serbest parametreler; sonuncusu "offset" olabilir
    values: np.ndarray
    std_naive: np.ndarray
    std: np.ndarray  # ilişkiye göre düzeltilmiş
    std_systematic: np.ndarray  # sensör sınıf bandı ve kaçak kayıp payından; veriyle daralmaz
    correlation: np.ndarray
    model: TwinModel
    rmse: float
    phi: float  # artıkların bir adım gecikmeli ilintisi
    n: int
    n_effective: float
    success: bool

    @property
    def std_total(self) -> np.ndarray:
        return np.hypot(self.std, self.std_systematic)

    def interval(
        self, name: str, z: float = 1.645, naive: bool = False, systematic: bool = True
    ) -> tuple[float, float]:
        """Yaklaşık güven aralığı; varsayılan %90, sistematik kaynaklar dahil. `systematic=False`
        yalnızca gürültüden gelen aralığı, `naive=True` ayrıca ilintisiz varsayımı verir.
        Log ölçekli parametrelerde aralık da log ölçekte kurulur."""
        i = self.names.index(name)
        s = (self.std_naive if naive else self.std_total if systematic else self.std)[i]
        v = self.values[i]
        if name == "offset":
            return v - z * s, v + z * s
        return v * float(np.exp(-z * s / v)), v * float(np.exp(z * s / v))

    def table(self) -> list[tuple[str, float, float, float]]:
        return [(n, float(v), *self.interval(n)) for n, v in zip(self.names, self.values, strict=True)]


def _lag1(r: np.ndarray, segment: np.ndarray) -> float:
    same = segment[1:] == segment[:-1]
    a, b = r[:-1][same], r[1:][same]
    a, b = a - r.mean(), b - r.mean()
    return float(np.sum(a * b) / np.sum((r - r.mean()) ** 2))


def calibrate(
    obs: Observations,
    nominal: ThermalParams,
    free: tuple[str, ...] = FREE,
    offset: bool = False,
    resistance: bool = True,
    stray: float = DEFAULT_STRAY,
    stray_std: float = STRAY_STD,
    sensor_class: str = "B",
) -> Calibration:
    """Sağlıklı olduğu bilinen bir pencerede üst yağ parametrelerini kestirir."""

    def build(u: np.ndarray) -> TwinModel:
        scale = dict(zip(free, np.exp(u[: len(free)]), strict=True))
        params = replace(nominal, **{k: getattr(nominal, k) * m for k, m in scale.items()})
        return TwinModel(params, offset=float(u[-1]) if offset else 0.0, resistance=resistance, stray=stray)

    def residual(u: np.ndarray) -> np.ndarray:
        predicted, _ = predict_top_oil(build(u), obs)
        return obs.theta_o - predicted

    u0 = np.zeros(len(free) + (1 if offset else 0))
    fit = least_squares(residual, u0, method="trf", x_scale=1.0, diff_step=1e-4)
    r = fit.fun
    n, k = len(r), len(u0)
    s2 = float(r @ r) / max(1, n - k)
    jtj = fit.jac.T @ fit.jac
    cov_u = s2 * np.linalg.pinv(jtj)
    phi = _lag1(r, obs.segment)
    inflate = (1 + phi) / (1 - phi) if -1 < phi < 1 else float("inf")
    model = build(fit.x)
    names = tuple(free) + (("offset",) if offset else ())
    values = np.array([getattr(model.params, f) for f in free] + ([model.offset] if offset else []))
    # Log ölçekte σu, değer ölçeğinde yaklaşık değer·σu'dur (delta yöntemi); sapma doğrudan ölçektedir.
    to_value = np.array([v for v in values[: len(free)]] + ([1.0] if offset else []))
    std_naive = to_value * np.sqrt(np.diag(cov_u))
    d = np.sqrt(np.diag(cov_u))
    corr = cov_u / np.outer(d, d)
    # Sistematik: artık Δr kadar değişirse u, −(JᵀJ)⁻¹JᵀΔr kadar kayar.
    gain = np.linalg.pinv(jtj) @ fit.jac.T
    tolerance = float(np.mean([PT100_CLASSES[sensor_class](t) for t in obs.theta_o]))
    du_sensor = gain @ np.ones(n) * tolerance / 3**0.5  # band içinde düzgün
    eps = 0.01
    shifted, _ = predict_top_oil(replace(model, stray=stray + eps), obs)
    du_stray = gain @ (-(shifted - (obs.theta_o - r)) / eps) * stray_std
    std_systematic = to_value * np.hypot(du_sensor, du_stray)
    return Calibration(
        names=names,
        values=values,
        std_naive=std_naive,
        std=std_naive * np.sqrt(inflate),
        std_systematic=std_systematic,
        correlation=corr,
        model=model,
        rmse=float(np.sqrt(np.mean(r**2))),
        phi=phi,
        n=n,
        n_effective=n / inflate,
        success=bool(fit.success),
    )
