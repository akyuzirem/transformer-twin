"""İlişkili gürültü. Gerçek ölçüm hataları örnekten örneğe bağımsız değildir, yavaş kayar."""

import math
import random


class AR1:
    """Durağan, birinci dereceden özbağlanımlı süreç; standart sapması sabittir.

    `phi_ref`, `ref_seconds` aralıkla ölçülen bir adım gecikmeli özilinti. Farklı bir `dt` ile
    adım atılınca phi_ref ** (dt / ref_seconds) olarak ölçeklenir; böylece süreç 1 sn'de de 10 dk'da
    da aynı fiziksel belleği taşır. Arayüzü SWAPP'ın `plants/core/noise.py` ile aynıdır.
    """

    def __init__(self, rng: random.Random, sigma: float, phi_ref: float, ref_seconds: float = 600.0):
        if sigma < 0 or not 0 <= phi_ref < 1 or ref_seconds <= 0:
            raise ValueError("sigma >= 0, 0 <= phi_ref < 1 ve ref_seconds > 0 olmalı")
        self.rng = rng
        self.sigma = sigma
        self.phi_ref = phi_ref
        self.ref_seconds = ref_seconds
        self.value = rng.gauss(0.0, sigma)
        self._dt = None
        self._phi = self._scale = 0.0

    def step(self, dt: float) -> float:
        if dt != self._dt:
            self._phi = self.phi_ref ** (dt / self.ref_seconds)
            self._scale = math.sqrt(1.0 - self._phi * self._phi)
            self._dt = dt
        self.value = self._phi * self.value + self._scale * self.rng.gauss(0.0, self.sigma)
        return self.value
