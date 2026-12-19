"""Genel trafo raporunun (docs/dogrulama/08-genel-trafo.md) sayılarını üretir.

Aynı ikiz, ayarına dokunmadan, farklı boy, yük biçimi ve mevsimdeki trafolarda denenir. Her trafo
yalnızca etiketiyle tanıtılır: güç ve AG gerilimi; kayıplar standart tablodan (`Rating.standard`).
İkiz ilk sağlıklı günlerde kendini ayarlar, sonra izler.

    uv run python -m scripts.validate_general --tohum 3          # hızlı tarama
    uv run python -m scripts.validate_general --tohum 10 --is 12  # tam tablo, çok çekirdekli makinede

Denemeler birbirinden bağımsızdır ve `--is` kadar süreçte paralel koşar. İkiz yalnızca telemetriyi
görür; cevap anahtarı (gerçek sıcak nokta) burada yalnızca değerlendirme için okunur.
"""

import argparse
import itertools
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from plants.core import SensorDrift
from plants.trf import CoolingDegradation, Rating, Realism, TransformerPlant, simulate
from twin.trf import observations, predict_top_oil
from twin.trf.monitor import VERDICTS, Monitor

from .validate_calibration import DAY, START, STEP, TRAIN

EVENT = START + 11 * DAY
WATCH = (START + 10 * DAY, START + 17 * DAY)
OIL = ("transformer-1", "top_oil_temperature")
NAMES = {v: k for k, v in VERDICTS.items()}

SIZES = (400, 1000, 2500, 3150)  # kVA; 3150 standartta orta güç trafosu katsayılarını kullanır
PROFILES = {"home": "Konut", "ind": "Sanayi", "pv": "Güneş", "flat": "Düz", "bess": "Batarya"}
SEASONS = {"Yaz": 25.0, "Kış": 2.0}
PEAKS = (1.0,)  # günün en yüksek yükü, anma yükünün katı; --tepe ile değişir
CASES = ("saglikli", "sogutma", "sensor")


def world(kva, profile, ambient, seed, case, peak=1.0):
    faults, scenarios = (), ()
    if case == "sogutma":
        faults = (CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.10, hold=6 * DAY),)
    if case == "sensor":
        scenarios = (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=-0.5),)
    plant = TransformerPlant(
        f"trf-{kva}", START, Rating.standard(kva), profile, peak, ambient,
        seed=seed, realism=Realism(), faults=faults,
    )  # fmt: skip
    r = simulate(plant, START, START + 17 * DAY, STEP, scenarios)
    return plant, r, observations(r.samples, plant.rating.lv_current)


def verdict_at(a, at):
    i = int(np.searchsorted(np.array(a.times), at, side="right")) - 1
    return NAMES[int(a.verdict[i])]


def one(task):
    """Bir deneme: bir trafo, bir mevsim, bir tohum, bir durum."""
    kva, profile, season, peak, seed, case = task
    try:
        plant, r, obs = world(kva, profile, SEASONS[season], seed, case, peak)
        monitor = Monitor.fit(obs.window(*TRAIN), plant.nominal_params, paper=plant.paper)
        watch = obs.window(*WATCH)
        a = monitor.assess(watch, draws=30 if case == "saglikli" else 10, seed=seed)
        t = np.array(a.times)
        out = {"task": task}
        if case == "saglikli":
            pred, _ = predict_top_oil(monitor.cal.model, watch)
            truth = {row.at: row.hot_spot for row in r.truth}
            th = np.array([truth[x] for x in a.times])
            out |= {
                "alarm": bool(a.verdict.any()),
                "oil_rms": float(np.sqrt(np.mean((watch.theta_o - pred) ** 2))),
                "cover": float(np.mean((a.hot_spot_low <= th) & (th <= a.hot_spot_high))),
                "hs_err": float(np.mean(np.abs(a.hot_spot - th))),
            }
        else:
            alarm = a.verdict > 0
            after = np.flatnonzero(alarm & (t >= EVENT))
            out |= {
                "early": bool(alarm[t < EVENT].any()),
                "delay": (t[after[0]] - EVENT).total_seconds() / 3600 if len(after) else None,
                "final": verdict_at(a, EVENT + 5 * DAY),
            }
        return out
    except Exception as e:  # bir denemenin hatası tabloyu durdurmasın; tabloda görünür
        return {"task": task, "error": f"{type(e).__name__}: {e}"}


def table(results, seeds):
    by = {}
    for r in results:
        kva, profile, season, peak, _, case = r["task"]
        by.setdefault((kva, profile, season, peak), {}).setdefault(case, []).append(r)
    n = len(seeds)
    print(f"## Genel trafo taraması: {n} tohum\n")
    print(
        "| Trafo | Yük | Tepe (pu) | Mevsim | Sağlıklıda alarm | Üst yağ hatası (K, RMS) | Sıcak nokta hatası (K) | "
        "%90 aralık kapsama | Soğutma %10: tespit, gecikme (sa) | +5 gün soğutma | Sensör −0,5 K/gün: +5 gün sensör | Hata |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (kva, profile, season, peak), cases in sorted(
        by.items(), key=lambda x: (x[0][0], list(PROFILES).index(x[0][1]), x[0][3], x[0][2])
    ):
        errors = sum("error" in r for v in cases.values() for r in v)
        h = [r for r in cases.get("saglikli", []) if "error" not in r]
        c = [r for r in cases.get("sogutma", []) if "error" not in r]
        s = [r for r in cases.get("sensor", []) if "error" not in r]
        delays = [r["delay"] for r in c if r["delay"] is not None]
        early = sum(r["early"] for r in c + s)
        print(
            f"| {kva} kVA | {PROFILES[profile]} | {peak:g} | {season} | {sum(r['alarm'] for r in h)}/{len(h)} | "
            f"{np.mean([r['oil_rms'] for r in h]):.2f} | {np.mean([r['hs_err'] for r in h]):.2f} | "
            f"%{100 * np.mean([r['cover'] for r in h]):.0f} | {len(delays)}/{len(c)}, "
            f"{np.median(delays) if delays else float('nan'):.0f} | {sum(r['final'] == 'sogutma' for r in c)}/{len(c)} | "
            f"{sum(r['final'] == 'sensor' for r in s)}/{len(s)} | {errors or ''}{f' (+{early} erken)' if early else ''} |"
        )
    print(
        "\nSağlıklıda alarm: izlenen 7 günde herhangi bir karar. Erken: arızalı denemede olaydan önce alarm. "
        "Hata: koşmayan deneme sayısı.\n"
    )
    for r in results:
        if "error" in r:
            print(f"- hata {r['task']}: {r['error']}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tohum", type=int, default=3)
    p.add_argument("--is", dest="jobs", type=int, default=os.cpu_count())
    p.add_argument("--boy", type=int, nargs="*", default=list(SIZES))
    # Batarya profili 9. raporun taramasıdır; varsayılan tarama 8. raporunki olarak kalır.
    p.add_argument("--yuk", nargs="*", default=[k for k in PROFILES if k != "bess"], choices=list(PROFILES))
    p.add_argument("--tepe", type=float, nargs="*", default=list(PEAKS))
    p.add_argument("--mevsim", nargs="*", default=list(SEASONS), choices=list(SEASONS))
    a = p.parse_args()
    seeds = range(a.tohum)
    tasks = list(itertools.product(a.boy, a.yuk, a.mevsim, a.tepe, seeds, CASES))
    t0 = time.time()
    with ProcessPoolExecutor(a.jobs) as pool:
        results = list(pool.map(one, tasks, chunksize=1))
    table(results, seeds)
    print(f"{len(tasks)} deneme, {a.jobs} süreç, {(time.time() - t0) / 60:.1f} dakika.")


if __name__ == "__main__":
    main()
