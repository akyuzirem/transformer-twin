"""Günlük yük döngüsü: sayfadaki "Isıl model" sekmesinin hesabı.

Aynı gün üç kez art arda çalıştırılır; ilk iki gün başlangıç koşulunun izini siler, üçüncü gün
dönemsel (her gün kendini tekrarlayan) durumdur. Adım 1 dakikadır.
"""

from dataclasses import dataclass

from .aging import loss_of_life_hours, relative_aging_rate
from .profiles import ambient, shape
from .thermal import OilThermal, ThermalParams

MINUTES = 1440


@dataclass
class Day:
    K: list[float]
    theta_a: list[float]
    theta_o: list[float]
    theta_h: list[float]
    V: list[float]

    @property
    def max_h(self) -> float:
        return max(self.theta_h)

    @property
    def max_o(self) -> float:
        return max(self.theta_o)

    @property
    def loss_of_life_h(self) -> float:
        return loss_of_life_hours(self.V, 1.0)


def periodic_day(
    p: ThermalParams,
    profile: str,
    peak: float,
    ambient_mean: float,
    swing: float = 5.0,
    paper: str = "kraft",
    days: int = 3,
) -> Day:
    """`peak` yük faktörü (1 = anma), dakika adımlı son günün sonuçları."""
    load = [peak * shape(profile, i / 60) for i in range(MINUTES)]
    air = [ambient(i / 60, ambient_mean, swing) for i in range(MINUTES)]
    model = OilThermal.steady(p, load[0], air[0])
    day = Day([], [], [], [], [])
    for d in range(days):
        for i in range(MINUTES):
            model.step(load[i], air[i], 1.0)
            if d == days - 1:
                th = model.theta_h
                day.K.append(load[i])
                day.theta_a.append(air[i])
                day.theta_o.append(model.theta_o)
                day.theta_h.append(th)
                day.V.append(relative_aging_rate(th, paper))
    return day
