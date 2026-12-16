"""Doğrulama raporunun (docs/dogrulama/01-termal-model.md) sayılarını üretir.

uv run python -m scripts.validate_thermal
"""

import json
import math
from pathlib import Path

from plants.trf.daily import periodic_day
from plants.trf.thermal import OilThermal, onan_defaults, step_response

ROOT = Path(__file__).resolve().parents[1]
DIST = ("Dağıtım, 1000 kVA", onan_defaults(1000, 693, 7600))
POWER = ("Orta güç, 6300 kVA", onan_defaults(6300, 3340, 38700))
PAPER = {"kraft": "kraft", "tu": "upgraded"}


def max_error(p, h, K0=0.5, K1=1.3, minutes=600):
    m = OilThermal.steady(p, K0, 25.0, max_substep=h)
    worst = 0.0
    for t in range(1, minutes + 1):
        m.step(K1, 25.0, 1.0)
        o, th = step_response(p, K0, K1, 25.0, t)
        worst = max(worst, abs(m.theta_o - o), abs(m.theta_h - th))
    return worst


def analytic():
    print("## 1. Analitik çözüm (yük 0,5 → 1,3; 10 saat)\n")
    print("| Trafo | Adım (dk) | En büyük hata (K) | Kuramsal tahmin (K) | Oran (önceki adım / bu adım) |")
    print("|---|---|---|---|---|")
    for name, p in (DIST, POWER):
        A = p.k21 * (p.hot_spot_gradient(1.3) - p.hot_spot_gradient(0.5))
        prev = None
        for h in (1.0, 0.5, 0.25):
            e = max_error(p, h)
            est = A * h / (2 * p.k22 * p.tau_w) * math.exp(-1)
            ratio = "" if prev is None else f"{prev / e:.2f}"
            print(f"| {name} | {h:g} | {e:.3f} | {est:.3f} | {ratio} |")
            prev = e
    print()


def page():
    cases = json.loads((ROOT / "tests/fixtures/js_reference.json").read_text())
    step = cases["minutes_per_point"]
    rows_same, rows_diff = [], []
    for c in cases["cases"]:
        p = onan_defaults(c["kva"], c["p0"], c["pk"], c["dor"], c["dhr"])
        d = periodic_day(p, c["prof"], c["peak"] / 100, c["amb"], c["swing"], PAPER[c["paper"]])
        do = max(abs(a - b) for a, b in zip(d.theta_o[::step], c["o"], strict=True))
        dh = max(abs(a - b) for a, b in zip(d.theta_h[::step], c["h"], strict=True))
        name = f"{c['kva']} kVA, {c['prof']}, tepe %{c['peak']}, ortam {c['amb']} °C"
        if c["swing"] == 0:
            rows_same.append(f"| {name} | {do:.1e} | {dh:.1e} | {c['max_h']:.2f} | {d.max_h:.2f} |")
        else:
            dl = (d.loss_of_life_h / c["loss_of_life_h"] - 1) * 100
            rows_diff.append(
                f"| {name}, ±{c['swing']} K | {do:.2f} | {dh:.2f} | {c['max_h']:.2f} | {d.max_h:.2f} | "
                f"{c['loss_of_life_h']:.3f} | {d.loss_of_life_h:.3f} | {dl:+.1f} |"
            )
    print("## 2. Sayfayla karşılaştırma, sabit ortam\n")
    print(
        "| Durum | En büyük fark, üst yağ (K) | En büyük fark, sıcak nokta (K) | Sayfa θh max (°C) | Python θh max (°C) |"
    )
    print("|---|---|---|---|---|")
    print("\n".join(rows_same), "\n")
    print("## 3. Sayfayla karşılaştırma, günlük ortam salınımı\n")
    print(
        "| Durum | En büyük fark, üst yağ (K) | En büyük fark, sıcak nokta (K) | Sayfa θh max (°C) | "
        "Python θh max (°C) | Sayfa ömür kaybı (sa/gün) | Python ömür kaybı (sa/gün) | Fark (%) |"
    )
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(rows_diff), "\n")


if __name__ == "__main__":
    analytic()
    page()
