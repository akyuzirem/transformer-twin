"""Sensör modelleri: sabit hata (doğruluk sınıfı), ilişkili gürültü ve çözünürlük.

Bir sensörün okuması üç kusurun toplamıdır:

- **sabit hata:** her sensör, doğruluk sınıfının izin verdiği bant içinde kendine özgü bir yerde
  durur; aynı sensör hep aynı yöne şaşar. Tohumla bir kez çekilir.
- **gürültü:** ölçüm zincirinin (verici, kablo, analog giriş) rastgele hatası; ilişkilidir (`AR1`).
- **çözünürlük:** değer, sistemin gönderdiği en küçük adıma yuvarlanır.

Sayısal değerler bu projenin varsayımıdır; kaynakları ve doğrulama durumu
`docs/dogrulama/02-benzetici.md` içindedir.
"""

import random
from dataclasses import dataclass

from ..core import AR1

# IEC 60751: PT100 toleransı, °C cinsinden, t ölçülen sıcaklık (°C).
PT100_CLASSES = {
    "A": lambda t: 0.15 + 0.002 * abs(t),
    "B": lambda t: 0.30 + 0.005 * abs(t),
}


def _band_position(rng: random.Random) -> float:
    """Sensörün tolerans bandındaki yeri, −1…1. Bant sınırı yaklaşık üç standart sapma kabul edilir."""
    return max(-1.0, min(1.0, rng.gauss(0.0, 1 / 3)))


def _quantize(value: float, resolution: float) -> float:
    return round(round(value / resolution) * resolution, 6) if resolution > 0 else value


@dataclass
class TemperatureSensor:
    """PT100 ve verici. Hata sıcaklıkla büyür: aynı sensör bandın hep aynı oranındaki yerindedir."""

    tolerance_class: str
    position: float  # tolerans bandındaki yeri, −1…1
    noise: AR1 | None
    resolution: float

    @classmethod
    def make(cls, rng, tolerance_class="B", noise_sigma=0.1, noise_phi=0.5, resolution=0.1):
        noise = AR1(rng, noise_sigma, noise_phi) if noise_sigma > 0 else None
        return cls(tolerance_class, _band_position(rng), noise, resolution)

    def bias(self, theta: float) -> float:
        return self.position * PT100_CLASSES[self.tolerance_class](theta)

    def read(self, theta: float, dt: float) -> float:
        n = self.noise.step(dt) if self.noise else 0.0
        return _quantize(theta + self.bias(theta) + n, self.resolution)


@dataclass
class CurrentSensor:
    """Akım trafosu ve ölçü cihazı: oran hatası (kazanç) ve gürültü."""

    gain: float
    noise: AR1 | None  # anma akımına göre bağıl
    rated: float
    resolution: float

    @classmethod
    def make(cls, rng, rated, ratio_error=0.005, noise_sigma=0.002, noise_phi=0.3, resolution=1.0):
        noise = AR1(rng, noise_sigma, noise_phi) if noise_sigma > 0 else None
        return cls(1 + _band_position(rng) * ratio_error, noise, rated, resolution)

    def read(self, current: float, dt: float) -> float:
        n = self.noise.step(dt) * self.rated if self.noise else 0.0
        return max(0.0, _quantize(current * self.gain + n, self.resolution))


class PerfectSensor:
    """Hatasız ölçüm: ideal benzetim ve testler için."""

    def read(self, value: float, dt: float) -> float:
        return value
