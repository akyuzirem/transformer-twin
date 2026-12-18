"""Mevsim raporunun (docs/dogrulama/07-mevsim.md) sayılarını üretir. Yaklaşık 30 dakika sürer.

    uv run python -m scripts.validate_season

İkiz yalnızca telemetriyi görür; cevap anahtarı (gerçek parametreler, kaçak kayıp payı, sıcak nokta)
burada yalnızca değerlendirme için okunur. Üç ikiz karşılaştırılır:

- **önce:** kaçak kayıp ayrımı yok (bütün yük kaybı direnç kaybı), olay tanımı yok;
- **kaçak:** kaçak kayıp payı %10 (deney raporu yok varsayımı), olay tanımı yok;
- **kaçak + olay:** ek olarak değişiklik ancak pratikte önemliyse olay sayılır.
"""

import argparse
import dataclasses

import numpy as np

from plants.core import SensorDrift
from plants.trf import CoolingDegradation, Realism, TransformerPlant, simulate
from plants.trf.model import PRESETS
from twin.trf import calibrate, observations, predict_top_oil
from twin.trf.monitor import VERDICTS, Monitor

from .validate_calibration import DAY, START, STEP, TRAIN

EVENT = START + 11 * DAY
WATCH = (START + 10 * DAY, START + 17 * DAY)
TEST = (START + 10 * DAY, START + 20 * DAY)
OIL = ("transformer-1", "top_oil_temperature")
NAMES = {v: k for k, v in VERDICTS.items()}
SUMMER, WINTER = 25.0, 2.0
OFF = float("-inf")


def world(seed, ambient=SUMMER, faults=(), scenarios=(), days=17):
    options = dict(PRESETS["trf-a"])
    options["ambient_mean"] = ambient
    plant = TransformerPlant("trf-a", START, **options, seed=seed, realism=Realism(), faults=faults)
    r = simulate(plant, START, START + days * DAY, STEP, scenarios)
    return plant, r, observations(r.samples, plant.rating.lv_current)


def twins(plant, obs):
    """Aynı eğitim penceresinde üç ikiz."""
    train = obs.window(*TRAIN)
    before = Monitor.fit(train, plant.nominal_params, stray=0.0)
    stray = Monitor.fit(train, plant.nominal_params)
    return {
        "önce": dataclasses.replace(before, min_rise=OFF, min_bias=OFF),
        "kaçak": dataclasses.replace(stray, min_rise=OFF, min_bias=OFF),
        "kaçak + olay": stray,
    }


def cases():
    return {
        "Sağlıklı": ((), ()),
        "Soğutma %10 (2 günde)": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.10, hold=6 * DAY),), ()),
        "Soğutma %5 (2 günde)": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.05, hold=6 * DAY),), ()),
        "Sensör kayması +0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=0.5),)),
        "Sensör kayması −0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=-0.5),)),
    }


def verdict_at(a, at):
    i = int(np.searchsorted(np.array(a.times), at, side="right")) - 1
    return NAMES[int(a.verdict[i])]


def counts(values, keys=("yok", "belirsiz", "sogutma", "sensor")):
    return " / ".join(str(values.count(k)) for k in keys)


def faults_table(seeds):
    print(f"## 3. Yaz, {len(seeds)} tohum: arızalar ve sağlıklı veri (olay 11. günde)\n")
    print(
        "| Durum | İkiz | Olaydan önce alarm | Tespit | Tespit gecikmesi, medyan (saat) | "
        "+2 gün karar | +5 gün karar |"
    )
    print("|---|---|---|---|---|---|---|")
    for name in cases():
        rows = {k: [] for k in ("önce", "kaçak", "kaçak + olay")}
        for seed in seeds:
            plant, _, obs = world(seed, SUMMER, *cases()[name])
            for label, m in twins(plant, obs).items():
                a = m.assess(obs.window(*WATCH), draws=10, seed=seed)
                t = np.array(a.times)
                alarm = a.verdict > 0
                after = np.flatnonzero(alarm & (t >= EVENT))
                rows[label].append(
                    {
                        "false": bool(alarm[t < EVENT].any()),
                        "delay": (t[after[0]] - EVENT).total_seconds() / 3600 if len(after) else None,
                        "+2": verdict_at(a, EVENT + 2 * DAY),
                        "+5": verdict_at(a, EVENT + 5 * DAY),
                    }
                )
        for label, v in rows.items():
            delays = [x["delay"] for x in v if x["delay"] is not None]
            print(
                f"| {name} | {label} | {sum(x['false'] for x in v)}/{len(v)} | {len(delays)}/{len(v)} | "
                f"{np.median(delays) if delays else float('nan'):.0f} | {counts([x['+2'] for x in v])} | "
                f"{counts([x['+5'] for x in v])} |"
            )
    print("\nKarar sayıları: yok / belirsiz / soğutma / sensör.\n")


def season_table(seeds):
    print(f"## 2. Yazın kalibre edilen ikiz kışın, {len(seeds)} tohum (sağlıklı, 10 gün)\n")
    print(
        "| Tohum | Gerçek kaçak payı | Δθor yaz/kış kestirimi oranı: önce → kaçak | "
        "Üst yağ artığı ort. (K): önce → kaçak | Alarm: önce / kaçak / kaçak + olay | "
        "Kışın kalibre edilen ikiz: sıcak nokta %90 kapsama, önce → kaçak |"
    )
    print("|---|---|---|---|---|---|")
    total = {k: 0 for k in ("önce", "kaçak", "kaçak + olay")}
    for seed in seeds:
        plant, _, obs = world(seed, SUMMER, days=20)
        wplant, wr, wobs = world(seed, WINTER, days=20)
        summer = twins(plant, obs)
        winter = twins(wplant, wobs)
        test = wobs.window(*TEST)
        ratio, resid, alarm, cover = [], [], [], []
        truth = {row.at: row.hot_spot for row in wr.truth}
        th = np.array([truth[t] for t in test.times])
        for label in ("önce", "kaçak"):
            ratio.append(summer[label].cal.values[0] / winter[label].cal.values[0])
            pred, _ = predict_top_oil(summer[label].cal.model, test)
            resid.append(float(np.mean(test.theta_o - pred)))
            hs = winter[label].assess(test, draws=60, seed=seed)
            cover.append(float(np.mean((hs.hot_spot_low <= th) & (th <= hs.hot_spot_high))))
        for label, m in summer.items():
            a = m.assess(test, draws=10, seed=seed)
            hit = bool(a.verdict.any())
            total[label] += hit
            alarm.append("var" if hit else "yok")
        print(
            f"| {seed} | %{100 * plant.stray_fraction:.1f} | {ratio[0]:.3f} → {ratio[1]:.3f} | "
            f"{resid[0]:+.2f} → {resid[1]:+.2f} | {' / '.join(alarm)} | %{100 * cover[0]:.0f} → %{100 * cover[1]:.0f} |"
        )
    print(
        f"\nToplam alarm: önce {total['önce']}, kaçak {total['kaçak']}, kaçak + olay {total['kaçak + olay']}.\n"
    )


def interval_table(seeds):
    print(f"## 1. Parametre aralıkları: gerçeği kapsıyor mu? ({len(seeds)} tohum, 8 gün eğitim)\n")
    print(
        "| Mevsim | Parametre | Yalnız gürültü: kapsama | yarı genişlik | Sistematik dahil: kapsama | yarı genişlik |"
    )
    print("|---|---|---|---|---|---|")
    for label, ambient in (("Yaz", SUMMER), ("Kış", WINTER)):
        rows = {n: [] for n in ("delta_theta_or", "tau_o")}
        for seed in seeds:
            plant, _, obs = world(seed, ambient, days=10)
            cal = calibrate(obs.window(*TRAIN), plant.nominal_params)
            for name in rows:
                true, value = getattr(plant.true_params, name), cal.values[cal.names.index(name)]
                cells = []
                for systematic in (False, True):
                    lo, hi = cal.interval(name, systematic=systematic)
                    cells.append((lo <= true <= hi, (hi - lo) / 2 / value))
                rows[name].append(cells)
        for name, v in rows.items():
            a = np.array(v, dtype=float)
            print(
                f"| {label} | {'Δθor' if name == 'delta_theta_or' else 'τo'} | {int(a[:, 0, 0].sum())}/{len(seeds)} | "
                f"±%{100 * a[:, 0, 1].mean():.2f} | {int(a[:, 1, 0].sum())}/{len(seeds)} | ±%{100 * a[:, 1, 1].mean():.2f} |"
            )
    print()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tohum", type=int, default=10)
    p.add_argument("--bolum", choices=("hepsi", "aralik"), default="hepsi")
    a = p.parse_args()
    seeds = range(a.tohum)
    interval_table(seeds)
    if a.bolum == "hepsi":
        season_table(seeds)
        faults_table(seeds)


if __name__ == "__main__":
    main()
