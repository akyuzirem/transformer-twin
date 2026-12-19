"""Günlük yük biçimleri ve ortam sıcaklığı. `bess` dışındakiler sayfadaki (`index.html`) tanımların aynısıdır.

Bunlar ölçülmüş profiller değil, temsilî biçimlerdir: konut akşam tepesi, sanayi vardiyası,
GES bağlantısı, şarj istasyonu, düz yük ve batarya bloğu. Her biri günün en yüksek değeri 1 olacak şekilde
ölçeklenir.

`bess`, SWAPP'taki depolama tesisinin bir bloğunu besleyen trafonun yüküdür. Blok gündüz şarj, gece deşarj
olur; gücü güneşin doğuşundan (06:00) başlayan tam bir sinüstür. Trafo akımın yönünü değil büyüklüğünü
gördüğü için yük |güç|'tür: günde iki tepe (12:00 ve 24:00) ve iki kısa dinlenme (06:00 ve 18:00). Dinlenmede
yalnızca yardımcı yük kalır (soğutma, PCS boşta): tepenin %2'si. Sayfada yoktur; yalnızca ikizin
doğrulamasında ve SWAPP kaydında kullanılır.
"""

import math


def _g(h: float, c: float, w: float) -> float:
    return math.exp(-(((h - c) / w) ** 2))


SHAPES = {
    "home": lambda h: (
        0.42 + 0.25 * _g(h, 8, 1.6) + 0.58 * _g(h, 20, 2.2) + 0.58 * _g(h - 24, 20, 2.2) + 0.15 * _g(h, 13, 3)
    ),
    "ind": lambda h: (
        0.32 + 0.66 * (1 if 6.5 <= h < 22.5 else 0) - 0.18 * _g(h, 12.5, 0.5) - 0.1 * _g(h, 14.5, 0.4)
    ),
    "pv": lambda h: 0.04 + 0.96 * max(0.0, math.sin(math.pi * (h - 6) / 13)) ** 1.3,
    "ev": lambda h: 0.22 + 0.75 * _g(h, 8.5, 1.3) + 0.78 * _g(h, 18.5, 1.8),
    "flat": lambda h: 1.0,
    "bess": lambda h: 0.02 + 0.98 * abs(math.sin(2 * math.pi * (h - 6) / 24)),
}
_PEAKS = {name: max(f(i / 4) for i in range(96)) for name, f in SHAPES.items()}


def shape(profile: str, hour: float) -> float:
    """Günün `hour` saatinde (0–24) profilin değeri, günlük tepeye göre (0–1)."""
    if profile not in SHAPES:
        raise ValueError(f"Bilinmeyen profil: {profile}; seçenekler {sorted(SHAPES)}")
    return SHAPES[profile](hour) / _PEAKS[profile]


def ambient(hour: float, mean: float, swing: float = 5.0) -> float:
    """Günlük ortam sıcaklığı, °C: ortalama ± `swing`, en sıcak an 15:00."""
    return mean + swing * math.cos(2 * math.pi * (hour - 15) / 24)
