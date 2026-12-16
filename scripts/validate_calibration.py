"""Kalibrasyon raporunun (docs/dogrulama/03-kalibrasyon.md) sayılarını üretir. Birkaç dakika sürer.

    uv run python -m scripts.validate_calibration

İkiz yalnızca telemetriyi görür; cevap anahtarı (gerçek parametreler, sıcak nokta) burada yalnızca
değerlendirme için okunur.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import numpy as np

from plants.trf import CoolingDegradation, Realism, TransformerPlant, simulate
from twin.trf import HotSpotPrior, TwinModel, calibrate, estimate_hot_spot, observations, predict_top_oil

START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
STEP = timedelta(minutes=10)
SEEDS = range(10)
TRAIN = (START + 2 * DAY, START + 10 * DAY)
TEST = (START + 10 * DAY, START + 30 * DAY)


REALISM = Realism()


def world(seed, realism=REALISM, faults=(), days=30):
    plant = TransformerPlant.preset("trf-a", START, seed=seed, realism=realism, faults=faults)
    r = simulate(plant, START, START + days * DAY, STEP)
    return plant, r, observations(r.samples, plant.rating.lv_current)


def identifiability():
    print("## 1. Hangi parametreler kestirilebilir? (10 tohum)\n")
    print(
        "| Serbest parametreler | Test artığı std ort. (K) | En büyük |ilinti| | "
        "Δθor aralığı gerçeği içeriyor | τo aralığı gerçeği içeriyor |"
    )
    print("|---|---|---|---|---|")
    configs = [
        (("delta_theta_or", "tau_o", "R"), True),
        (("delta_theta_or", "tau_o", "R"), False),
        (("delta_theta_or", "tau_o"), True),
        (("delta_theta_or", "tau_o"), False),
    ]
    worlds = [world(s) for s in SEEDS]
    for free, offset in configs:
        stds, corr, hit = [], [], {"delta_theta_or": 0, "tau_o": 0}
        for plant, _, obs in worlds:
            cal = calibrate(obs.window(*TRAIN), plant.nominal_params, free=free, offset=offset)
            test = obs.window(*TEST)
            stds.append(np.std(test.theta_o - predict_top_oil(cal.model, test)[0]))
            c = np.abs(cal.correlation - np.eye(len(cal.names)))
            corr.append(c.max())
            for name in hit:
                lo, hi = cal.interval(name)
                hit[name] += lo <= getattr(plant.true_params, name) <= hi
        label = ", ".join(free) + (" + sapma" if offset else "")
        print(
            f"| {label} | {np.mean(stds):.2f} | {np.max(corr):.2f} | "
            f"{hit['delta_theta_or']}/10 | {hit['tau_o']}/10 |"
        )
    print()


def main_table():
    print("## 2. Seçilen kalibrasyon: Δθor ve τo (8 gün eğitim, 20 gün test)\n")
    print(
        "| Tohum | Δθor kestirim/gerçek | τo kestirim/gerçek | Test artığı önce: ort / en büyük (K) | "
        "sonra: ort / std / en büyük (K) | Sıcak nokta medyan hatası en büyük (K) | %90 aralık kapsama | "
        "yüksek yükte kapsama | yüksek yükte genişlik (K) |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for seed in SEEDS:
        plant, r, obs = world(seed)
        cal = calibrate(obs.window(*TRAIN), plant.nominal_params, free=("delta_theta_or", "tau_o"))
        test = obs.window(*TEST)
        before = test.theta_o - predict_top_oil(TwinModel(plant.nominal_params), test)[0]
        after = test.theta_o - predict_top_oil(cal.model, test)[0]
        est = estimate_hot_spot(test, cal, HotSpotPrior(), draws=200)
        truth = {t.at: t.hot_spot for t in r.truth}
        th = np.array([truth[t] for t in test.times])
        inside = (th >= est.low) & (th <= est.high)
        high = test.K >= np.percentile(test.K, 90)
        t = plant.true_params
        print(
            f"| {seed} | {cal.values[0] / t.delta_theta_or:.3f} | {cal.values[1] / t.tau_o:.3f} | "
            f"{before.mean():+.2f} / {np.abs(before).max():.2f} | "
            f"{after.mean():+.2f} / {after.std():.2f} / {np.abs(after).max():.2f} | "
            f"{np.abs(est.median - th).max():.2f} | %{100 * inside.mean():.0f} | %{100 * inside[high].mean():.0f} | "
            f"{np.mean((est.high - est.low)[high]):.1f} |"
        )
    print()


def prior_sensitivity():
    print("## 3. Aralık, önsel kadar dürüsttür (10 tohum, 10 gün test)\n")
    print(
        "| Gerçek Hgr yayılımı (benzetici) | İkizin önseli | Kapsama | Yüksek yükte kapsama | Yüksek yükte genişlik (K) |"
    )
    print("|---|---|---|---|---|")
    for spread, prior in ((0.15, 0.20), (0.15, 0.10), (0.30, 0.20), (0.30, 0.35)):
        inside_all, inside_high, widths = [], [], []
        for seed in SEEDS:
            plant, r, obs = world(seed, realism=replace(Realism(), spread_hgr=spread), days=20)
            cal = calibrate(obs.window(*TRAIN), plant.nominal_params, free=("delta_theta_or", "tau_o"))
            test = obs.window(START + 10 * DAY, START + 20 * DAY)
            est = estimate_hot_spot(test, cal, HotSpotPrior(hgr_spread=prior), draws=100)
            truth = {t.at: t.hot_spot for t in r.truth}
            th = np.array([truth[t] for t in test.times])
            inside = (th >= est.low) & (th <= est.high)
            high = test.K >= np.percentile(test.K, 90)
            inside_all.append(inside.mean())
            inside_high.append(inside[high].mean())
            widths.append(np.mean((est.high - est.low)[high]))
        print(
            f"| ±%{spread * 100:.0f} | ±%{prior * 100:.0f} | %{100 * np.mean(inside_all):.0f} | "
            f"%{100 * np.mean(inside_high):.0f} | {np.mean(widths):.1f} |"
        )
    print()


def fault_after_calibration():
    print("## 4. Kalibrasyondan sonra soğutma arızası (tohum 1, %10, 11. günde başlar, 2 günde gelişir)\n")
    fault = CoolingDegradation(START + 11 * DAY, ramp=2 * DAY, factor=1.1, hold=6 * DAY)
    plant, r, obs = world(1, faults=(fault,), days=20)
    print(
        "| Kalibrasyon penceresi | Arızadan önce artık ort. / std (K) | Arıza tam etkide artık ort. (K) | Kayma / std |"
    )
    print("|---|---|---|---|")
    for name, window in (
        ("2.–10. gün (sağlıklı)", TRAIN),
        ("12.–20. gün (arızayı içeriyor)", (START + 12 * DAY, START + 20 * DAY)),
    ):
        cal = calibrate(obs.window(*window), plant.nominal_params, free=("delta_theta_or", "tau_o"))
        healthy = obs.window(START + 2 * DAY, fault.start)
        full = obs.window(fault.start + fault.ramp, fault.end)
        rh = healthy.theta_o - predict_top_oil(cal.model, healthy)[0]
        rf = full.theta_o - predict_top_oil(cal.model, full)[0]
        shift = rf.mean() - rh.mean()
        print(f"| {name} | {rh.mean():+.2f} / {rh.std():.2f} | {rf.mean():+.2f} | {shift / rh.std():.1f} |")
    print()


if __name__ == "__main__":
    identifiability()
    main_table()
    prior_sensitivity()
    fault_after_calibration()
