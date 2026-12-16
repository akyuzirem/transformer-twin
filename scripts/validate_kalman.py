"""Kalman filtresi raporunun (docs/dogrulama/04-kalman.md) sayılarını üretir. Birkaç dakika sürer.

    uv run python -m scripts.validate_kalman

İkiz yalnızca telemetriyi görür; cevap anahtarı burada yalnızca değerlendirme için okunur.
"""

import math
from datetime import timedelta

import numpy as np

from plants.core import DataGap, SensorDrift, StuckSensor
from plants.trf import CoolingDegradation, TransformerPlant, simulate
from twin.trf import (
    HYPOTHESES,
    HotSpotPrior,
    KalmanTuning,
    calibrate,
    estimate_hot_spot,
    learn_gap_error,
    log_likelihood,
    observations,
    run_filter,
    tune_oil_noise,
)

from .validate_calibration import DAY, REALISM, START, TRAIN

HOUR = timedelta(hours=1)
STEP = timedelta(minutes=10)
SEEDS = range(10)
EVENT = START + 11 * DAY
WATCH = (START + 10 * DAY, START + 19 * DAY)
DETECT_FLOOR = math.log(100)  # tespit eşiği en az 100:1; trafoya göre eğitim penceresinden büyütülür
DECIDE = math.log(10)  # iki açıklama arasında 10:1
OIL = ("transformer-1", "top_oil_temperature")

CASES = {
    "Sağlıklı": ((), ()),
    "Soğutma %10 (2 günde)": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.10, hold=6 * DAY),), ()),
    "Soğutma %5 (2 günde)": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.05, hold=6 * DAY),), ()),
    "Sensör kayması +0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=0.5),)),
    "Sensör kayması −0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 8 * DAY, rate_per_day=-0.5),)),
    "Sensör donması 6 saat": ((), (StuckSensor(*OIL, EVENT + 6 * HOUR, 6 * HOUR),)),
}


def world(seed, faults=(), scenarios=(), days=20):
    plant = TransformerPlant.preset("trf-a", START, seed=seed, realism=REALISM, faults=faults)
    r = simulate(plant, START, START + days * DAY, STEP, scenarios)
    return plant, r, observations(r.samples, plant.rating.lv_current)


def setup(seed, faults=(), scenarios=()):
    """Sağlıklı pencerede kalibrasyon ve model hatası ayarı; yalnızca telemetriyle."""
    # Senaryo nesneleri durum taşıyabilir (donan sensörün tuttuğu değer): her dünya için yenisi.
    scenarios = tuple(
        type(s)(**{k: getattr(s, k) for k in s.__dataclass_fields__ if not k.startswith("_")})
        for s in scenarios
    )
    plant, r, obs = world(seed, faults, scenarios)
    train = obs.window(*TRAIN)
    cal = calibrate(train, plant.nominal_params)
    q = tune_oil_noise(cal.model, train)
    kf = run_filter(cal.model, train, KalmanTuning(oil_per_day=q))
    y = kf.innovation / np.sqrt(kf.innovation_var)
    phi = float(np.corrcoef(y[:-1], y[1:])[0, 1])
    inflate = (1 + phi) / (1 - phi)
    return plant, r, obs, cal, q, inflate


def hypotheses_for(q):
    return {name: KalmanTuning(**{**t.__dict__, "oil_per_day": q}) for name, t in HYPOTHESES.items()}


def days_since(times, at):
    return np.array([(t - at).total_seconds() / 86400 for t in times])


def consistency():
    print("## 1. Sağlıklı veride filtre tutarlı mı? (eğitim 2.–10. gün, sınama 10.–19. gün)\n")
    print(
        "| Tohum | Model hatası (K/√gün) | Sınamada NIS ort. | NIS > χ²₉₀ oranı | Yeniliklerin ardışık ilintisi |"
    )
    print("|---|---|---|---|---|")
    for seed in SEEDS:
        plant, r, obs, cal, q, _ = setup(seed)
        kf = run_filter(cal.model, obs.window(*WATCH), KalmanTuning(oil_per_day=q))
        y = kf.innovation / np.sqrt(kf.innovation_var)
        print(
            f"| {seed} | {q:.2f} | {kf.nis.mean():.2f} | %{100 * (kf.nis > 2.706).mean():.0f} | "
            f"{np.corrcoef(y[:-1], y[1:])[0, 1]:.2f} |"
        )
    print()


def evidence(cal, obs, q, inflate):
    """Her varsayımın sağlıklıya göre birikimli kanıtı (log olabilirlik oranı), ilintiye göre küçültülmüş."""
    ll = {k: np.cumsum(log_likelihood(run_filter(cal.model, obs, t))) for k, t in hypotheses_for(q).items()}
    return {k: (ll[k] - ll["saglikli"]) / inflate for k in ("sogutma", "sensor")}


def last_day(minutes, e):
    """Son 24 saatin kanıtı: birikimli kanıtın 24 saat önceki değerinden farkı."""
    j = np.searchsorted(minutes, minutes - 1440)
    return {k: v - np.where(j > 0, v[np.maximum(j - 1, 0)], 0.0) for k, v in e.items()}


def threshold(cal, obs, q, inflate):
    """Sağlıklı eğitim penceresinde görülen en büyük 24 saatlik kanıtın iki katı (en az 100:1)."""
    train = obs.window(*TRAIN)
    w = last_day(train.minutes, evidence(cal, train, q, inflate))
    return max(DETECT_FLOOR, 2 * float(np.max(np.maximum(w["sogutma"], w["sensor"]))))


def watch(cal, obs, q, inflate):
    window = obs.window(*WATCH)
    e = evidence(cal, window, q, inflate)
    w = last_day(window.minutes, e)
    top = np.maximum(w["sogutma"], w["sensor"])
    return days_since(window.times, EVENT), e, top


def decide(days, e, alarm, at_day):
    i = min(int(np.searchsorted(days, at_day)), len(days) - 1)
    if not alarm[: i + 1].any():
        return "yok"
    d = e["sogutma"][i] - e["sensor"][i]
    return "soğutma" if d > DECIDE else "sensör" if d < -DECIDE else "belirsiz"


def hypotheses():
    print("## 2. Ne değişti? Üç varsayımın yarışı (10 tohum, olay 11. günde başlar)\n")
    print(
        "| Durum | Tespit | Tespit gecikmesi, medyan (saat) | Olaydan önce yanlış alarm | "
        "+2 gün: soğutma / sensör / belirsiz / yok | +5 gün: soğutma / sensör / belirsiz / yok |"
    )
    print("|---|---|---|---|---|---|")
    for name, (faults, scenarios) in CASES.items():
        detected, delays, false_alarm = 0, [], 0
        verdicts = {2: [], 5: []}
        for seed in SEEDS:
            _, _, obs, cal, q, inflate = setup(seed, faults, scenarios)
            limit = threshold(cal, obs, q, inflate)
            days, e, top = watch(cal, obs, q, inflate)
            alarm = top > limit
            if np.any(alarm[days < 0]):
                false_alarm += 1
            after = np.where((days >= 0) & alarm)[0]
            if len(after):
                detected += 1
                delays.append(days[after[0]] * 24)
            for k in verdicts:
                verdicts[k].append(decide(days, e, alarm, k))
        delay = f"{np.median(delays):.0f}" if delays else "–"
        cells = [
            " / ".join(str(v.count(c)) for c in ("soğutma", "sensör", "belirsiz", "yok"))
            for v in verdicts.values()
        ]
        print(f"| {name} | {detected}/10 | {delay} | {false_alarm}/10 | {cells[0]} | {cells[1]} |")
    print()


def hot_spot():
    print("## 3. Sıcak nokta: hangi açıklamaya göre? (olaydan 3–5 gün sonra, 10 tohum)\n")
    print(
        "| Durum | Sıcak noktanın kurulduğu üst yağ | Medyan hatası ort. (K) | en büyük (K) | %90 kapsama |"
    )
    print("|---|---|---|---|---|")
    cases = {k: CASES[k] for k in ("Soğutma %10 (2 günde)", "Sensör kayması +0,5 K/gün")}
    for name, (faults, scenarios) in cases.items():
        rows = {"Ölçülen": [], "Filtre: soğutma varsayımı": [], "Filtre: sensör varsayımı": []}
        for seed in SEEDS:
            _, r, obs, cal, q, _ = setup(seed, faults, scenarios)
            window = obs.window(*WATCH)
            tuning = hypotheses_for(q)
            truth = {row.at: row.hot_spot for row in r.truth}
            days = days_since(window.times, EVENT)
            mask = (days >= 3) & (days < 5)
            th = np.array([truth[t] for t in window.times])[mask]
            for label, key in (
                ("Ölçülen", None),
                ("Filtre: soğutma varsayımı", "sogutma"),
                ("Filtre: sensör varsayımı", "sensor"),
            ):
                if key is None:
                    est = estimate_hot_spot(window, cal, HotSpotPrior(), draws=60, seed=seed)
                else:
                    kf = run_filter(cal.model, window, tuning[key])
                    est = estimate_hot_spot(
                        window,
                        cal,
                        HotSpotPrior(),
                        draws=60,
                        seed=seed,
                        top_oil=kf.top_oil,
                        top_oil_std=kf.top_oil_std,
                    )
                err = est.median[mask] - th
                inside = (th >= est.low[mask]) & (th <= est.high[mask])
                rows[label].append((err.mean(), np.abs(err).max(), inside.mean()))
        for label, v in rows.items():
            v = np.array(v)
            print(
                f"| {name} | {label} | {v[:, 0].mean():+.2f} | {v[:, 1].max():.2f} | %{100 * v[:, 2].mean():.0f} |"
            )
    print()


def gap():
    print("## 4. Veri kesintisi: 6 saat hiç ölçüm yok (12. gün, 10 tohum)\n")
    print(
        "| Tohum | Belirsizlik, öğrenilmeden (K) | Gerçek hata (K) | Belirsizlik, öğrenilen kesinti hatasıyla (K) | "
        "Hata / belirsizlik: önce | sonra |"
    )
    print("|---|---|---|---|---|---|")
    zs = ([], [])
    for seed in SEEDS:
        _, r, obs, cal, q, _ = setup(seed, (), (DataGap(START + 12 * DAY, 6 * HOUR),))
        tuning = KalmanTuning(oil_per_day=q)
        learned = learn_gap_error(cal.model, obs.window(*TRAIN), tuning)
        window = obs.window(*WATCH)
        i = int(np.argmax(np.diff(window.minutes))) + 1  # kesintiden sonraki ilk ölçüm
        row = [f"{seed}"]
        for g in (None, learned):
            kf = run_filter(cal.model, window, tuning, gap=g)
            s = math.sqrt(kf.innovation_var[i])
            zs[g is not None].append(kf.innovation[i] / s)
            row.append(f"{s:.2f}")
        row.insert(2, f"{kf.innovation[i]:+.2f}")
        print("| " + " | ".join(row) + f" | {zs[0][-1]:+.1f} | {zs[1][-1]:+.1f} |")
    for k, label in enumerate(("öğrenilmeden", "öğrenilen kesinti hatasıyla")):
        inside = sum(abs(z) < 1.645 for z in zs[k])
        print(f"\n{label}: |hata/belirsizlik| < 1,645 olan {inside}/10 (beklenen ≈ 9/10)")
    print(
        f"\nÖğrenilen kesinti hatası (son tohum), saat → K: {dict(zip((1, 2, 3, 6, 12), learned.rms, strict=True))}\n"
    )


if __name__ == "__main__":
    consistency()
    hypotheses()
    hot_spot()
    gap()
