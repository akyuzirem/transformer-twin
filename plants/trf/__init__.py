"""Trafo benzeticisi: yağlı trafonun ısıl modeli ve yaşlanması (IEC 60076-7)."""

from .aging import loss_of_life_hours, relative_aging_rate
from .model import PRESETS, TransformerPlant
from .thermal import OilThermal, ThermalParams, onan_defaults, steady_state, step_response

__all__ = [
    "PRESETS",
    "OilThermal",
    "ThermalParams",
    "TransformerPlant",
    "loss_of_life_hours",
    "onan_defaults",
    "relative_aging_rate",
    "steady_state",
    "step_response",
]
