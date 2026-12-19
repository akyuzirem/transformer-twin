"""Veri kalitesi raporunun (docs/dogrulama/05-veri-kalitesi.md) sayılarını üretir. Birkaç dakika sürer.

    uv run python -m scripts.validate_quality
    uv run python -m scripts.validate_quality --adim-dk 1 --tohum 3
    uv run python -m scripts.validate_quality --boy 3150 --yuk bess --tepe 0.8   # batarya bloğu trafosu

İkiz yalnızca telemetriyi görür; cevap anahtarı (`Run.truth`) burada yalnızca değerlendirme için okunur.
"Önce" sütunları aynı ikizin ön denetimsiz hâlidir (`quality=None`).
"""

import argparse
import dataclasses
from datetime import timedelta

import numpy as np

from plants.core import SensorDrift, StuckSensor
from plants.trf import CoolingDegradation, Rating, TransformerPlant, simulate
from twin.trf import observations
from twin.trf.monitor import VERDICTS, Monitor

from .validate_calibration import DAY, REALISM, START, TRAIN

HOUR = timedelta(hours=1)
EVENT = START + 11 * DAY
WATCH = (START + 10 * DAY, START + 16 * DAY)
OIL = ("transformer-1", "top_oil_temperature")
NAMES = {v: k for k, v in VERDICTS.items()}


def cases():
    """Ad → (arıza, senaryo, donma aralığı ya da None). Senaryo nesneleri durum taşır: her çağrıda yenisi."""
    night, noon = EVENT + 3 * HOUR, EVENT + 14 * HOUR
    return {
        "Sağlıklı": ((), (), None),
        "Donma, gece 03:00, 6 saat": ((), (StuckSensor(*OIL, night, 6 * HOUR),), (night, 6 * HOUR)),
        "Donma, öğleden sonra 14:00, 6 saat": ((), (StuckSensor(*OIL, noon, 6 * HOUR),), (noon, 6 * HOUR)),
        "Donma, gece 03:00, 24 saat": ((), (StuckSensor(*OIL, night, 24 * HOUR),), (night, 24 * HOUR)),
        "Soğutma %10 (2 günde)": (
            (CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.10, hold=6 * DAY),),
            (),
            None,
        ),
        "Sensör kayması +0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=0.5),), None),
    } | (rest() if PLANT and PLANT[1] == "bess" else {})


def rest():
    """Batarya trafosunda yükün durduğu an (18:00) donan sensör: sıcaklık en yavaş burada değişir."""
    at = EVENT + 17 * HOUR
    return {"Donma, dinlenmede 17:00, 6 saat": ((), (StuckSensor(*OIL, at, 6 * HOUR),), (at, 6 * HOUR))}


# Hangi trafo: None, 1–7. raporların trafosu (`trf-a`); yoksa (kVA, yük biçimi, tepe pu), yaz ortamında.
PLANT = None


def world(seed, step, faults, scenarios, days=16):
    if PLANT is None:
        plant = TransformerPlant.preset("trf-a", START, seed=seed, realism=REALISM, faults=faults)
    else:
        kva, profile, peak = PLANT
        plant = TransformerPlant(
            f"trf-{kva}", START, Rating.standard(kva), profile, peak, 25.0,
            seed=seed, realism=REALISM, faults=faults,
        )  # fmt: skip
    r = simulate(plant, START, START + days * DAY, step, scenarios)
    return plant, r, observations(r.samples, plant.rating.lv_current)


def verdict_at(a, at):
    i = int(np.searchsorted(np.array(a.times), at, side="right")) - 1
    return NAMES[int(a.verdict[i])] if i >= 0 else "yok"


def evaluate(seed, step, faults, scenarios, freeze):
    plant, r, obs = world(seed, step, faults, scenarios)
    after = Monitor.fit(obs.window(*TRAIN), plant.nominal_params)
    before = dataclasses.replace(after, quality=None)
    window = obs.window(*WATCH)
    truth = {row.at: row.hot_spot for row in r.truth}
    out = {"spread": after.quality.spread, "limit": after.quality.limit}
    for label, m in (("önce", before), ("sonra", after)):
        a = m.assess(window, draws=20, seed=seed)
        res = {
            "excluded": a.excluded,
            "alarm": bool(a.verdict.any()),
            "first": NAMES[int(a.verdict[np.flatnonzero(a.verdict)[0]])] if a.verdict.any() else "yok",
            "+2": verdict_at(a, EVENT + 2 * DAY),
            "+5": verdict_at(a, EVENT + 5 * DAY),
        }
        if freeze:
            at, span = freeze
            times = np.array(a.times)
            during = (times >= at) & (times < at + span + 2 * HOUR)
            err = np.array([a.hot_spot[i] - truth[t] for i, t in enumerate(a.times)])
            res["hot_err"] = float(np.max(np.abs(err[during])))
            res["false_alarm"] = bool(a.verdict[times >= at].any())
        out[label] = res
    if freeze:
        at, span = freeze
        frozen = [t for t in window.times if at <= t < at + span]
        hits = out["sonra"]["excluded"]
        inside = [t for t in hits if at <= t < at + span]
        out["delay_h"] = (inside[0] - at).total_seconds() / 3600 if inside else None
        out["share"] = len(inside) / max(1, len(frozen))
        out["outside"] = len(hits) - len(inside)
    else:
        out["outside"] = len(out["sonra"]["excluded"])
    return out


def fmt_counts(values, keys=("yok", "belirsiz", "sogutma", "sensor")):
    return " / ".join(str(values.count(k)) for k in keys)


def report(seeds, step):
    minutes = int(step.total_seconds() // 60)
    print(f"## {minutes} dakikalık adım, {len(seeds)} tohum (olay 11. günde, izleme 10.–16. gün)\n")
    print(
        "| Durum | Yayılım s (K) | Eşik (log) | Donmanın ayrılan payı | İlk ayırma (saat) | "
        "Donma dışında ayrılan ölçüm | İlk karar önce → sonra (yok / belirsiz / soğutma / sensör) | "
        "+2 gün karar önce → sonra | Donmada sıcak nokta hatası en büyük, önce → sonra (K) |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for name, (*_, freeze) in cases().items():
        rows = []
        for seed in seeds:
            # Senaryo nesneleri durum taşır: her tohum için yeniden kur.
            f, s, fr = cases()[name]
            rows.append(evaluate(seed, step, f, s, fr))
        spread = f"{min(r['spread'] for r in rows):.3f}–{max(r['spread'] for r in rows):.3f}"
        limit = f"{min(r['limit'] for r in rows):.1f}–{max(r['limit'] for r in rows):.1f}"
        outside = sum(r["outside"] for r in rows)
        first = f"{fmt_counts([r['önce']['first'] for r in rows])} → {fmt_counts([r['sonra']['first'] for r in rows])}"
        plus2 = (
            f"{fmt_counts([r['önce']['+2'] for r in rows])} → {fmt_counts([r['sonra']['+2'] for r in rows])}"
        )
        if freeze:
            share = f"%{100 * min(r['share'] for r in rows):.0f}–{100 * max(r['share'] for r in rows):.0f}"
            delays = [r["delay_h"] for r in rows if r["delay_h"] is not None]
            delay = f"{min(delays):.1f}–{max(delays):.1f}" if delays else "–"
            if len(delays) < len(rows):
                delay += f" ({len(rows) - len(delays)} kaçtı)"
            err = f"{max(r['önce']['hot_err'] for r in rows):.1f} → {max(r['sonra']['hot_err'] for r in rows):.1f}"
        else:
            share = delay = err = "–"
        print(f"| {name} | {spread} | {limit} | {share} | {delay} | {outside} | {first} | {plus2} | {err} |")
    print()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--adim-dk", type=int, default=10)
    p.add_argument("--tohum", type=int, default=10)
    p.add_argument("--boy", type=int, help="kVA; verilmezse raporların trafosu")
    p.add_argument("--yuk", default="home")
    p.add_argument("--tepe", type=float, default=1.0)
    a = p.parse_args()
    global PLANT
    if a.boy:
        PLANT = (a.boy, a.yuk, a.tepe)
        print(f"Trafo: {a.boy} kVA, yük biçimi {a.yuk}, tepe {a.tepe:g} pu, yaz\n")
    report(range(a.tohum), timedelta(minutes=a.adim_dk))


if __name__ == "__main__":
    main()
