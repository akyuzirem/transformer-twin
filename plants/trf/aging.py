"""Kâğıt yalıtımın bağıl yaşlanma hızı ve ömür kaybı (IEC 60076-7).

Bağıl yaşlanma hızı V, sıcak noktanın anma sıcaklıktaki yaşlanmaya göre kaç kat hızlı yaşlandığıdır:

- normal kraft kâğıt:          V = 2^((θh − 98) / 6)   → her 6 K artış yaşlanmayı ikiye katlar,
- ısıl iyileştirilmiş kâğıt:   V = exp(15000/(110 + 273) − 15000/(θh + 273))   (Arrhenius).

Bir süredeki ömür kaybı, V'nin zamana göre integralidir: L = ∫ V dt.
"""

import math

PAPERS = ("kraft", "upgraded")


def relative_aging_rate(theta_h: float, paper: str = "kraft") -> float:
    if paper == "kraft":
        return 2 ** ((theta_h - 98.0) / 6.0)
    if paper == "upgraded":
        return math.exp(15000.0 / (110.0 + 273.0) - 15000.0 / (theta_h + 273.0))
    raise ValueError(f"Bilinmeyen kâğıt: {paper}; seçenekler {PAPERS}")


def loss_of_life_hours(rates: list[float], dt_minutes: float) -> float:
    """Eşit aralıklı V değerlerinden ömür kaybı, anma koşullarındaki saat cinsinden."""
    return sum(rates) * dt_minutes / 60.0
