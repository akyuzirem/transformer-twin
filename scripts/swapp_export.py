"""SWAPP'ın sentetik filosundaki Konya GES istasyon trafoları için kayıt: ölçümler ve ikizin sonuçları.

SWAPP'ın demo filosunda bir gün 30 dakikadır ve her 15 saniyede bir ölçüm gönderilir. Isıl model gerçek
zamanla çalışır (yağ zaman sabiti saatlerdir); bu yüzden trafolar burada gerçek zamanda benzetilir ve
ikiz gerçek zamanda hesaplar. SWAPP kaydı 48 kat hızlı oynatır: filonun 15 saniyesi benzetimin 12
dakikasıdır. Yük ve hava, SWAPP'ın Konya GES için kullandığı formüllerdir (`ops/demo/serve.py`,
`solar.py`); trafonun yükü santralin gücüyle aynı biçimde değişir. Üstüne benzeticinin dalgalanması,
sapmış parametreleri ve sensör hataları eklenir.

Her trafo aynı senaryo sırasını oynatır (sağlıklı, soğutma bozulması, sensör kayması, donan sensör);
trafolar sıra içinde birbirinden kaydırılmıştır. İkiz her trafoda ilk sağlıklı günlerde ayarlanır ve
SWAPP'a giden günleri cevap anahtarını görmeden değerlendirir. Kayıttaki ikiz sonuçları ikizin bu
günlerdeki gerçek çıktısıdır; SWAPP'ta yeniden hesaplanmaz.

    uv run python -m scripts.swapp_export <SWAPP>/ops/demo/transformer_traces.json
    uv run python -m scripts.swapp_export swapp/ges_kaydi.js    # sayfanın saha izleme görünümü için
"""

import argparse
import json
import math
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from plants.core import SensorDrift, StuckSensor
from plants.trf import CoolingDegradation, Rating, Realism, TransformerPlant, simulate
from twin.trf import observations
from twin.trf.monitor import OUTPUTS, STUCK_SIGNAL, VERDICT_SIGNAL, Monitor

CYCLE_S = 1800  # filonun bir günü, s
STEP_S = 15  # filonun ölçüm aralığı, s
STEP = timedelta(days=1) * STEP_S / CYCLE_S  # benzetimin bir adımı: 12 dakika
STEPS_A_DAY = CYCLE_S // STEP_S
START = datetime(2026, 6, 1, tzinfo=UTC)  # benzetimin başı; SWAPP'ta zamanın anlamı yoktur
DAY = timedelta(days=1)
TRAIN = (START + 2 * DAY, START + 10 * DAY)
WATCH = START + 10 * DAY  # SWAPP'a giden her senaryo burada başlar
EVENT = START + 11 * DAY
OIL = ("transformer-1", "top_oil_temperature")

RATING = Rating.standard(2500, lv_voltage=690)  # inverter istasyonu trafosu
PLANT_MW, STATIONS = 40.0, 16  # Konya GES: 40 MW, 16 istasyon; bir trafo santral gücünün 1/16'sını taşır
TRANSFORMERS = ("transformer-1", "transformer-2", "transformer-3")
SEED = 20  # trafolar SEED, SEED+1, ... tohumlarıyla: aynı tasarım, farklı gerçek parametreler

# Senaryo sırası, gün: (ad, ölçüm senaryosu, kaç gün oynatılır)
SCHEDULE = (
    ("saglikli", 2),
    ("sogutma", 7),
    ("saglikli", 2),
    ("sensor", 7),
    ("saglikli", 2),
    ("donma", 2),
)
CASES = {
    "saglikli": "Sağlıklı",
    "sogutma": "Soğutma bozuluyor: ısıl direnç 1 günde %15 artıyor (radyatörler tozla tıkanıyor)",
    "sensor": "Üst yağ sensörü günde 0,6 K düşük okumaya kayıyor",
    "donma": "Üst yağ sensörü 12 saat aynı değeri tekrarlıyor",
}
TELEMETRY = (
    ("transformer-1", "load_current", "load_current", "A"),
    ("transformer-1", "top_oil_temperature", "top_oil_temperature", "°C"),
    ("ambient-1", "air_temperature", "ambient_temperature", "°C"),
)


def fleet_phase(at: datetime) -> float:
    """Filonun günündeki evre: 0 güneşin doğuşu, π/2 öğle, π batışı (`serve.py`, `readings`)."""
    return math.tau * ((at - START) % DAY) / DAY


def fleet_load(phase: float) -> float:
    """Santralin gücü, kurulu gücün oranı (`serve.py`: güneş için `factors["solar"]`)."""
    return max(0.0, math.sin(phase)) * (0.87 + 0.07 * math.cos(phase * 5))


def fleet_ambient(phase: float) -> float:
    """Santralin ölçtüğü dış hava, °C (`solar.py`, `solar_readings`)."""
    return 21 + 7 * math.sin(phase - 0.65)


class StationTransformer(TransformerPlant):
    """Yükü ve havası SWAPP'taki santralinkiyle aynı biçimde değişen istasyon trafosu."""

    def profile_inputs(self, at: datetime) -> tuple[float, float]:
        phase = fleet_phase(at)
        mw = PLANT_MW / STATIONS * fleet_load(phase)
        return mw * 1000 / self.rating.kva, fleet_ambient(phase)  # güç katsayısı 1 (`solar.py`)


def world(seed: int, case: str):
    faults, scenarios = (), ()
    if case == "sogutma":
        faults = (CoolingDegradation(EVENT, ramp=DAY, factor=1.15, hold=10 * DAY),)
    elif case == "sensor":
        scenarios = (SensorDrift(*OIL, EVENT, 10 * DAY, rate_per_day=-0.6),)
    elif case == "donma":
        scenarios = (StuckSensor(*OIL, EVENT, timedelta(hours=12)),)
    plant = StationTransformer(
        "konya-ges", START, RATING, "flat", 1.0, 0.0, seed=seed, realism=Realism(), faults=faults
    )
    days = max(days for name, days in SCHEDULE if name == case)
    r = simulate(plant, START, WATCH + days * DAY, STEP, scenarios)
    return plant, r


def segment(plant, r, monitor: Monitor, days: int) -> dict[str, list]:
    """SWAPP'a giden `days` gün: her adım için ölçümler ve ikizin sonuçları (yoksa None)."""
    end = WATCH + days * DAY
    times = [WATCH + i * STEP for i in range(days * STEPS_A_DAY)]
    index = {t: i for i, t in enumerate(times)}
    out: dict[str, list] = {}
    for equipment, signal, name, _ in TELEMETRY:
        values = [None] * len(times)
        for s in r.samples:
            if s.equipment_id == equipment and s.signal == signal and s.source_time in index:
                values[index[s.source_time]] = s.value
        out[name] = values
    obs = observations(r.samples, plant.rating.lv_current)
    a = monitor.assess(obs.window(WATCH, end), draws=40, seed=0)
    for name, _, attr, *_ in OUTPUTS:
        values = [None] * len(times)
        for t, v in zip(a.times, getattr(a, attr), strict=True):
            if t in index:
                values[index[t]] = float(v)
        out[name] = values
    verdict, stuck = [None] * len(times), [None] * len(times)
    for t, v in zip(a.times, a.verdict, strict=True):
        if t in index:
            verdict[index[t]], stuck[index[t]] = int(v), 0
    for t in a.excluded:
        if t in index:
            stuck[index[t]] = 1
    out[VERDICT_SIGNAL], out[STUCK_SIGNAL] = verdict, stuck
    return out


def rounded(values: list, digits: int) -> list:
    return [None if v is None else round(v, digits) for v in values]


def transformer(seed: int) -> dict:
    healthy_plant, healthy = world(seed, "saglikli")
    obs = observations(healthy.samples, healthy_plant.rating.lv_current)
    monitor = Monitor.fit(obs.window(*TRAIN), healthy_plant.nominal_params, paper=healthy_plant.paper)
    runs = {"saglikli": (healthy_plant, healthy)}
    for case in CASES:
        if case not in runs:
            runs[case] = world(seed, case)
    joined: dict[str, list] = {}
    for case, days in SCHEDULE:
        part = segment(*runs[case], monitor, days)
        for name, values in part.items():
            joined.setdefault(name, []).extend(values)
    return joined


def signals() -> list[dict]:
    out = [{"name": name, "unit": unit, "kind": "measured"} for *_, name, unit in TELEMETRY]
    out += [{"name": name, "unit": unit, "kind": "twin"} for name, unit, *_ in OUTPUTS]
    out += [
        {"name": VERDICT_SIGNAL, "unit": "state", "kind": "twin"},
        {"name": STUCK_SIGNAL, "unit": "state", "kind": "twin"},
    ]
    return out


def digits(signal: dict) -> int:
    return 0 if signal["unit"] == "state" else 2 if signal["unit"] in ("°C", "K", "A") else 4


def commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
    except OSError:
        return ""


def export() -> dict:
    spec = signals()
    units = []
    for k, unit in enumerate(TRANSFORMERS):
        data = transformer(SEED + k)
        units.append({"id": unit, "traces": [rounded(data[s["name"]], digits(s)) for s in spec]})
    total_days = sum(days for _, days in SCHEDULE)
    length = total_days * STEPS_A_DAY
    assert all(len(trace) == length for u in units for trace in u["traces"])
    return {
        "about": __doc__.split("\n\n")[0],
        "source": {"repository": "github.com/akyuzirem/transformer-twin", "script": "scripts/swapp_export.py", "commit": commit()},
        "cycleS": CYCLE_S,
        "stepS": STEP_S,
        "simulatedMinutesPerStep": STEP / timedelta(minutes=1),
        "rating": {"kva": RATING.kva, "lvVoltage": RATING.lv_voltage, "p0": RATING.p0, "pk": RATING.pk, "cooling": "ONAN"},
        "load": {"plantMW": PLANT_MW, "stations": STATIONS},
        "cases": CASES,
        "schedule": [{"case": name, "days": days} for name, days in SCHEDULE],
        # Trafolar sırayı birbirinden bu kadar adım kaydırılmış oynatır.
        "offsets": [round(k * total_days / len(TRANSFORMERS)) * STEPS_A_DAY for k in range(len(TRANSFORMERS))],
        "signals": spec,
        "transformers": units,
    }  # fmt: skip


def write(data: dict, path: Path) -> None:
    """Kaydı yazar: `.json` SWAPP için; `.js` sayfa (index.html) için, `window.GES_KAYDI` olarak.

    Sayfa kaydı bir betik olarak yükler; böylece dosyadan (`file://`) açılan sayfada da çalışır.
    """
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if path.suffix == ".js":
        text = f"window.GES_KAYDI={text};\n"
    path.write_text(text, encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dosya", type=Path)
    a = p.parse_args()
    data = export()
    write(data, a.dosya)
    steps = len(data["transformers"][0]["traces"][0])
    print(f"{a.dosya}: {a.dosya.stat().st_size // 1024} KiB, {len(data['transformers'])} trafo, {steps} adım")
    for u in data["transformers"]:
        verdict = np.array(
            [
                np.nan if v is None else v
                for v in u["traces"][[s["name"] for s in data["signals"]].index(VERDICT_SIGNAL)]
            ]
        )
        print(u["id"], "karar adımları:", {k: int(np.sum(verdict == k)) for k in range(4)})


if __name__ == "__main__":
    main()
