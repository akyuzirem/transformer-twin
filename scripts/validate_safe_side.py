"""Güvenli taraf kuralının (6b) sayılarını üretir; docs/dogrulama/06-guvenli-taraf.md. Birkaç dakika sürer.

    uv run python -m scripts.validate_safe_side

İkiz yalnızca telemetriyi görür; cevap anahtarı (`Run.truth`) burada yalnızca değerlendirme için okunur.
"Önce" sütunları eski kuralı yeniden kurar: sensör kararı her yönde 10:1, belirsizken soğutma filtresi.
"""

import argparse
import contextlib
from datetime import timedelta

import numpy as np

from plants.core import SensorDrift
from plants.trf import CoolingDegradation
from twin.trf import monitor as mon
from twin.trf.monitor import VERDICTS, Monitor

from .validate_calibration import DAY, TRAIN
from .validate_quality import EVENT, OIL, world

WATCH = (EVENT - DAY, EVENT + 6 * DAY)
NAMES = {v: k for k, v in VERDICTS.items()}
UNDER = 2.0  # K: sıcak nokta bundan çok düşük görünüyorsa "tehlikeli taraf"


def cases():
    return {
        "Sağlıklı": ((), ()),
        "Soğutma %10 (2 günde)": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.10, hold=6 * DAY),), ()),
        "Soğutma %5 (2 günde)": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.05, hold=6 * DAY),), ()),
        "Sensör kayması +0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=0.5),)),
        "Sensör kayması −0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=-0.5),)),
    }


def _old_safe_side(verdict, cooling, sensor):
    use_sensor = verdict == VERDICTS["sensor"]
    hs = {f: np.where(use_sensor, getattr(sensor, f), getattr(cooling, f)) for f in ("median", "low", "high")}
    return hs, use_sensor


@contextlib.contextmanager
def old_rule():
    saved = mon.SENSOR_LOWERS, mon._safe_side
    mon.SENSOR_LOWERS, mon._safe_side = mon.DECIDE, _old_safe_side
    try:
        yield
    finally:
        mon.SENSOR_LOWERS, mon._safe_side = saved


def verdict_at(a, at):
    i = int(np.searchsorted(np.array(a.times), at, side="right")) - 1
    return NAMES[int(a.verdict[i])]


def evaluate(seed, faults, scenarios):
    plant, r, obs = world(seed, timedelta(minutes=10), faults, scenarios, days=17)
    m = Monitor.fit(obs.window(*TRAIN), plant.nominal_params)
    window = obs.window(*WATCH)
    truth = {row.at: row.hot_spot for row in r.truth}
    out = {}
    for label in ("önce", "sonra"):
        with old_rule() if label == "önce" else contextlib.nullcontext():
            a = m.assess(window, draws=60, seed=seed)
        t = np.array(a.times)
        after = (t >= EVENT) & (t < EVENT + 5 * DAY)
        th = np.array([truth[x] for x in t[after]])
        err = a.hot_spot[after] - th
        out[label] = {
            "+2": verdict_at(a, EVENT + 2 * DAY),
            "+5": verdict_at(a, EVENT + 5 * DAY),
            "undecided": float(np.mean(a.verdict[after] == VERDICTS["belirsiz"])),
            "mean": float(err.mean()),
            "under": float(np.mean(err < -UNDER)),
            "p05": float(np.percentile(err, 5)),
            "cover": float(np.mean((a.hot_spot_low[after] <= th) & (th <= a.hot_spot_high[after]))),
            "false": bool(a.verdict[t < EVENT].any()),
        }
    return out


def counts(values, keys=("yok", "belirsiz", "sogutma", "sensor")):
    return " / ".join(str(values.count(k)) for k in keys)


def report(seeds):
    print(f"## 10 dakikalık adım, {len(seeds)} tohum (olay 11. günde; değerlendirme olaydan sonraki 5 gün)\n")
    print(
        "| Durum | Kural | +2 gün karar | +5 gün karar | Belirsiz geçen süre | Sıcak nokta hatası ort. (K) | "
        f"%5'lik hata, en kötü tohum (K) | {UNDER:.0f} K'den çok düşük görünen süre | %90 kapsama |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for name in cases():
        rows = [evaluate(seed, *cases()[name]) for seed in seeds]
        for label in ("önce", "sonra"):
            v = [r[label] for r in rows]
            print(
                f"| {name} | {label} | {counts([x['+2'] for x in v])} | {counts([x['+5'] for x in v])} | "
                f"%{100 * np.mean([x['undecided'] for x in v]):.0f} | {np.mean([x['mean'] for x in v]):+.2f} | "
                f"{min(x['p05'] for x in v):+.2f} | %{100 * np.mean([x['under'] for x in v]):.1f} | "
                f"%{100 * np.mean([x['cover'] for x in v]):.0f} |"
            )
        false = sum(r["sonra"]["false"] for r in rows)
        if false:
            print(f"<!-- {name}: olaydan önce alarm {false}/{len(rows)} -->")
    print()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tohum", type=int, default=10)
    a = p.parse_args()
    report(range(a.tohum))


if __name__ == "__main__":
    main()
