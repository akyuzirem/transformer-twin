"""Benzetici raporunun (docs/dogrulama/02-benzetici.md) sayılarını üretir.

uv run python -m scripts.validate_simulator
"""

import statistics
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from plants.trf import Realism, TransformerPlant, simulate
from plants.trf.demo import demo_faults
from plants.trf.faults import Overload
from plants.trf.thermal import OilThermal

START = datetime(2026, 7, 1, tzinfo=UTC)
STEP = timedelta(minutes=10)


def series(r):
    """Ölçümleri zamana göre dizer: {zaman: {sinyal: değer}}."""
    out = {}
    for s in r.samples:
        out.setdefault(s.source_time, {})[s.signal] = s.value
    return out


def nominal_twin(plant, r, params=None):
    """Kalibre edilmemiş ikiz: anma parametreleri, ölçülen akım ve hava ile üst yağ ve sıcak nokta tahmini."""
    data = series(r)
    times = sorted(data)
    first = data[times[0]]
    i_r = plant.rating.lv_current
    m = OilThermal.steady(
        params or plant.nominal_params, first["load_current"] / i_r, first["air_temperature"]
    )
    rows = []
    for t in times:
        d = data[t]
        if t != times[0]:
            m.step(d["load_current"] / i_r, d["air_temperature"], STEP.total_seconds() / 60)
        rows.append((t, d["top_oil_temperature"], m.theta_o, m.theta_h))
    return rows


def describe(xs):
    return statistics.fmean(xs), statistics.pstdev(xs), max(abs(x) for x in xs)


def twin_gap():
    print("## Kalibre edilmemiş ikizin hatası (30 gün, 10 tohum, arızasız)\n")
    print(
        "| Tohum | Δθor gerçek/anma | Hgr gerçek/anma | R gerçek/anma | Üst yağ farkı ort. (K) | std (K) "
        "| en büyük (K) | Sıcak nokta hatası ort. (K) | en büyük (K) |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for seed in range(10):
        plant = TransformerPlant.preset("trf-a", START, seed=seed)
        r = simulate(plant, START, START + timedelta(days=30), STEP)
        truth = {t.at: t for t in r.truth}
        rows = [
            x for x in nominal_twin(plant, r) if x[0] >= START + timedelta(days=2)
        ]  # başlangıç izi silinsin
        oil = [measured - predicted for _, measured, predicted, _ in rows]
        hot = [truth[t].hot_spot - h for t, _, _, h in rows]
        n, p = plant.nominal_params, plant.true_params
        mo, so, xo = describe(oil)
        mh, _, xh = describe(hot)
        print(
            f"| {seed} | {p.delta_theta_or / n.delta_theta_or:.3f} | {p.hgr / n.hgr:.3f} | {p.R / n.R:.3f} "
            f"| {mo:+.2f} | {so:.2f} | {xo:.2f} | {mh:+.2f} | {xh:.2f} |"
        )
    print()


def cooling_signature():
    print("## Soğutma arızasının izi (gösterim senaryosu, tohum 1)\n")
    plant = TransformerPlant.preset("trf-a", START, seed=1, faults=demo_faults(START))
    r = simulate(plant, START, START + timedelta(days=8), STEP)
    rows = nominal_twin(plant, r)
    fault = plant.faults[1]
    overload = plant.faults[0]

    def window(a, b):
        return [
            m - p
            for t, m, p, _ in rows
            if a <= t < b and not overload.start <= t < overload.end + timedelta(hours=6)
        ]

    healthy = window(START + timedelta(days=2), fault.start)
    full = window(fault.start + fault.ramp, fault.end)
    print("| Dönem | Üst yağ farkı ort. (K) | std (K) |")
    print("|---|---|---|")
    print(f"| Arızasız (2.–3. gün) | {statistics.fmean(healthy):+.2f} | {statistics.pstdev(healthy):.2f} |")
    print(f"| Arıza tam etkide (5.–7. gün) | {statistics.fmean(full):+.2f} | {statistics.pstdev(full):.2f} |")
    shift = statistics.fmean(full) - statistics.fmean(healthy)
    print(
        f"\nKayma {shift:+.2f} K; arızasız dönemin standart sapmasının {shift / statistics.pstdev(healthy):.1f} katı.\n"
    )


def residual_sources():
    print("## Arızasız artığın kaynakları (tohum 1, 3 gün, 2. gün akşamı 3 saat %135 yük)\n")
    print(
        "| İkizin parametreleri | Sargı direnci etkisi | Artık ort. (K) | std (K) | Aşırı yükte en büyük (K) |"
    )
    print("|---|---|---|---|---|")
    overload = Overload(START + timedelta(days=1, hours=16), timedelta(hours=3), 1.35)
    for which in ("gerçek", "anma"):
        for resistance in (False, True):
            plant = TransformerPlant.preset(
                "trf-a",
                START,
                seed=1,
                faults=(overload,),
                realism=replace(Realism(), resistance_correction=resistance),
            )
            r = simulate(plant, START, START + timedelta(days=3), STEP)
            params = plant.true_params if which == "gerçek" else plant.nominal_params
            rows = [
                (t, m - p)
                for t, m, p, _ in nominal_twin(plant, r, params)
                if t >= START + timedelta(hours=12)
            ]
            res = [v for _, v in rows]
            peak = max(
                (v for t, v in rows if overload.start <= t < overload.end + timedelta(hours=3)), key=abs
            )
            mean, std, _ = describe(res)
            print(f"| {which} | {'var' if resistance else 'yok'} | {mean:+.2f} | {std:.2f} | {peak:+.2f} |")
    print()


if __name__ == "__main__":
    twin_gap()
    cooling_signature()
    residual_sources()
