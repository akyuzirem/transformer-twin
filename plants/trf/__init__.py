"""Trafo benzeticisi: yağlı trafonun ısıl modeli ve yaşlanması (IEC 60076-7)."""

from .aging import loss_of_life_hours, relative_aging_rate
from .faults import CoolingDegradation, Overload
from .model import PRESETS, Rating, Realism, Run, TransformerPlant, TruthRow, simulate
from .thermal import OilThermal, ThermalParams, onan_defaults, steady_state, step_response

__all__ = [
    "PRESETS",
    "CoolingDegradation",
    "OilThermal",
    "Overload",
    "Rating",
    "Realism",
    "Run",
    "ThermalParams",
    "TransformerPlant",
    "TruthRow",
    "loss_of_life_hours",
    "onan_defaults",
    "relative_aging_rate",
    "simulate",
    "steady_state",
    "step_response",
]
