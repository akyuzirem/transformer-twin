"""Öğrenme defterini (notebooks/03-kalibrasyon-ve-belirsizlik.ipynb) kurar ve çalıştırır.

uv run --group notebook python -m scripts.build_notebook_03
"""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks" / "03-kalibrasyon-ve-belirsizlik.ipynb"

md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell

cells = [
    md(
        """# 3. Kalibrasyon ve belirsizlik

Bu defter `twin/trf` paketinin arkasındaki fikirleri kurar. Rapor: `docs/dogrulama/03-kalibrasyon.md`.

**Bölümler**
1. En küçük kareler: modeli ölçüme oturtmak
2. Güven aralığı ve ilişkili artıklar
3. Ayırt edilebilirlik: iyi tahmin, doğru parametre demek değildir
4. Ölçülemeyeni kestirmek: önsel ve kapsama
5. Yavaş arıza ve yeniden kalibrasyon
6. Öğrendiklerim"""
    ),
    code(
        """import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.cwd().parent))

import matplotlib.pyplot as plt
import numpy as np

from plants.trf import CoolingDegradation, TransformerPlant, simulate
from twin.trf import HotSpotPrior, TwinModel, calibrate, estimate_hot_spot, observations, predict_top_oil

plt.rcParams.update({"figure.figsize": (8, 3.6), "figure.dpi": 72, "axes.grid": True, "grid.alpha": 0.3})
START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)

plant = TransformerPlant.preset("trf-a", START, seed=2)
r = simulate(plant, START, START + 16 * DAY, timedelta(minutes=10))
obs = observations(r.samples, plant.rating.lv_current)  # ikizin gördüğü tek şey: telemetri
train = obs.window(START + 2 * DAY, START + 10 * DAY)
test = obs.window(START + 10 * DAY, START + 16 * DAY)"""
    ),
    md(
        """## 1. En küçük kareler: modeli ölçüme oturtmak

Model, ölçülen akım ve havayla bütün pencere boyunca çalıştırılır ve her an için bir üst yağ tahmini
verir. Ölçüm ile tahmin arasındaki farka **artık** (residual) denir:

$$r_i(\\boldsymbol\\beta) = \\theta_{o,i}^{\\text{ölçülen}} - \\theta_{o,i}^{\\text{model}}(\\boldsymbol\\beta)$$

Kalibrasyon, artıkların kareler toplamını en küçük yapan parametreleri ($\\boldsymbol\\beta$: burada
$\\Delta\\theta_{or}$ ve $\\tau_o$) arar:

$$\\hat{\\boldsymbol\\beta} = \\arg\\min_{\\boldsymbol\\beta} \\sum_i r_i(\\boldsymbol\\beta)^2$$

Model doğrusal olmadığı için çözüm adım adım aranır (`scipy.optimize.least_squares`). Buna **çıktı
hatası** yöntemi denir: model kendi tahminiyle ilerler, ölçülen üst yağı her adımda kullanmaz. Böylece
parametrelerin uzun vadeli davranışı sınanır."""
    ),
    code(
        """cal = calibrate(train, plant.nominal_params)
for name, value, lo, hi in cal.table():
    print(f"{name:15s} kestirim {value:7.2f}   %90 aralık [{lo:7.2f}, {hi:7.2f}]   anma {getattr(plant.nominal_params, name):7.2f}")

hours = [(t - START).total_seconds() / 3600 for t in test.times]
fig, ax = plt.subplots()
ax.plot(hours, test.theta_o - predict_top_oil(TwinModel(plant.nominal_params), test)[0], lw=1, label="kalibrasyondan önce")
ax.plot(hours, test.theta_o - predict_top_oil(cal.model, test)[0], lw=1, label="kalibrasyondan sonra")
ax.set_xlabel("saat"); ax.set_ylabel("ölçülen − ikiz, K"); ax.legend(); ax.set_title("Görülmemiş günlerde artık")
plt.show()"""
    ),
    md(
        """**Alıştırma 1.** Eğitim penceresini 8 günden 2 güne indir (`START + 2 * DAY` ile `START + 4 * DAY`).
Kestirimler ve aralıklar nasıl değişiyor? Test artığı ne oluyor?"""
    ),
    code("# Alıştırma 1\n"),
    md(
        """## 2. Güven aralığı ve ilişkili artıklar

Çözümün çevresinde model yaklaşık doğrusaldır. $J$, artıkların parametrelere göre türevleri (Jacobian)
olmak üzere parametrelerin kovaryansı:

$$\\mathrm{Cov}(\\hat{\\boldsymbol\\beta}) \\approx s^2 \\,(J^\\top J)^{-1}, \\qquad s^2 = \\frac{\\sum r_i^2}{n - k}$$

Bu formül artıkların **bağımsız** olduğunu varsayar. Oysa artıklar ilişkili: 2. defterde gördüğümüz gibi
ilişkili $n$ ölçüm, $n(1-\\varphi)/(1+\\varphi)$ bağımsız ölçüm kadar bilgi taşır. Bu yüzden kovaryans
$(1+\\varphi)/(1-\\varphi)$ katıyla büyütülür."""
    ),
    code(
        """print(f"artıkların ilintisi φ = {cal.phi:.2f}; {cal.n} ölçüm ≈ {cal.n_effective:.0f} bağımsız ölçüm")
for name, value, s0, s1 in zip(cal.names, cal.values, cal.std_naive, cal.std):
    print(f"{name:15s} std (bağımsız varsayımı) {s0:.3f}   std (düzeltilmiş) {s1:.3f}")
print("gerçek değerler (yalnızca değerlendirme için):", round(plant.true_params.delta_theta_or, 2), round(plant.true_params.tau_o, 1))"""
    ),
    md(
        """Düzeltilmiş aralık bile gerçek değeri kaçırabilir. Bu aralık yalnızca **gürültüden** gelen
belirsizliği gösterir. İkiz kaçak kayıpları bilmez, sensörün sabit hatasını ayrıca kestirmez; parametreler
bu farkları telafi edecek kadar kayar. Kestirimler fiziksel parametrenin kendisi değil, ikizin modeli
içinde **etkin** değerlerdir."""
    ),
    md(
        """## 3. Ayırt edilebilirlik: iyi tahmin, doğru parametre demek değildir

Dört parametre ($\\Delta\\theta_{or}$, $\\tau_o$, $R$ ve sensör sapması) serbest bırakılınca tahmin
biraz daha iyi olur. Ama parametreler arasındaki ilinti ±1'e yaklaşır: veri onları birbirinden ayıramaz.
Biri artınca öteki azalır ve aynı tahmin elde edilir. Buna ayırt edilemezlik (non-identifiability) denir."""
    ),
    code(
        """wide = calibrate(train, plant.nominal_params, free=("delta_theta_or", "tau_o", "R"), offset=True)
print("4 parametre:", wide.names)
print(np.round(wide.correlation, 2))
print("\\n2 parametre:", cal.names)
print(np.round(cal.correlation, 2))
for c in (wide, cal):
    res = test.theta_o - predict_top_oil(c.model, test)[0]
    print(f"{len(c.names)} parametre: test artığı std {res.std():.3f} K")"""
    ),
    md(
        """**Alıştırma 2.** Yukarıdaki ilinti matrisinde hangi parametre çiftleri ±1'e yakın? Fiziksel olarak
neden: $\\Delta\\theta_{or}$ ile $R$ yükselişi nasıl birlikte belirliyor? İpucu: yük dar bir aralıkta
değişiyorsa $((1+K^2R)/(1+R))^x$ terimi neye benzer?"""
    ),
    code("# Alıştırma 2\n"),
    md(
        """## 4. Ölçülemeyeni kestirmek: önsel ve kapsama

Sıcak nokta ölçülmez ve parametreleri (Hgr, τw) üst yağdan öğrenilemez. İkiz onları bir **önselle**
taşır: ısınma deneyi raporu yoksa anma değeri ±%20. Monte Carlo ile önselden örnekler çekilir, her biri
için sıcak nokta hesaplanır, her anın %5 ve %95 yüzdelikleri alınır.

Bir %90 aralığın dürüst olup olmadığını **kapsama** söyler: gerçek değer zamanın ne kadarında aralığın
içinde? %90'dan çok fazlaysa aralık gereğinden geniş, azsa aşırı güvenli."""
    ),
    code(
        """day = test.window(START + 12 * DAY, START + 13 * DAY)
truth = {t.at: t.hot_spot for t in r.truth}
th = np.array([truth[t] for t in day.times])
h = [(t - START).total_seconds() / 3600 for t in day.times]
fig, ax = plt.subplots()
for spread, color in ((0.20, "tab:blue"), (0.05, "tab:red")):
    est = estimate_hot_spot(day, cal, HotSpotPrior(hgr_spread=spread), draws=80)
    inside = np.mean((th >= est.low) & (th <= est.high))
    ax.fill_between(h, est.low, est.high, alpha=0.25, color=color, label=f"önsel ±%{spread*100:.0f}: kapsama %{inside*100:.0f}")
ax.plot(h, th, "k", lw=1, label="gerçek sıcak nokta (cevap anahtarı)")
ax.set_xlabel("saat"); ax.set_ylabel("°C"); ax.legend(fontsize=8); ax.set_title("Sıcak nokta: %90 aralık")
plt.show()
print("Bu trafoda gerçek Hgr / anma =", round(plant.true_params.hgr / plant.nominal_params.hgr, 3))"""
    ),
    md(
        """**Alıştırma 3.** Isınma deneyi raporunda Hgr'nin ölçülmüş olduğunu düşün: önseli gerçek değerin
etrafında ±%5 yap (`replace(cal.model.params, hgr=...)` gerekir mi, yoksa önsel yeter mi?). Aralık ve
kapsama nasıl değişir? Fabrika raporunun ikize ne kazandırdığını bir cümleyle yaz."""
    ),
    code("# Alıştırma 3\n"),
    md(
        """## 5. Yavaş arıza ve yeniden kalibrasyon

Kalibrasyon sağlıklı bir dönemde yapılırsa soğutma arızası artıkta açıkça görünür. Ama ikiz arızanın
içinde yeniden kalibre edilirse, arıza "normal" diye öğrenilir: parametreler kayar, artık küçülür, arıza
görünmez olur. Bu yüzden kalibrasyonun ne zaman ve hangi veriyle yapıldığı kayıt altında tutulmalı,
parametrelerdeki kayma da ayrıca izlenmelidir."""
    ),
    code(
        """fault = CoolingDegradation(START + 11 * DAY, ramp=2 * DAY, factor=1.1, hold=6 * DAY)
p2 = TransformerPlant.preset("trf-a", START, seed=1, faults=(fault,))
r2 = simulate(p2, START, START + 20 * DAY, timedelta(minutes=10))
o2 = observations(r2.samples, p2.rating.lv_current)
fig, ax = plt.subplots()
for name, window in (("sağlıklı dönemde kalibre", (START + 2 * DAY, START + 10 * DAY)), ("arızanın içinde kalibre", (START + 12 * DAY, START + 20 * DAY))):
    c = calibrate(o2.window(*window), p2.nominal_params)
    ax.plot([(t - START).total_seconds() / 86400 for t in o2.times], o2.theta_o - predict_top_oil(c.model, o2)[0], lw=1, label=name)
    print(f"{name}: Δθor = {c.values[0]:.2f}, τo = {c.values[1]:.1f}")
ax.axvspan(11, 19, color="grey", alpha=0.15)
ax.set_xlabel("gün"); ax.set_ylabel("ölçülen − ikiz, K"); ax.legend(); ax.set_title("Gri: soğutma arızası (etiket)")
plt.show()"""
    ),
    md(
        """**Alıştırma 4.** İki kalibrasyonun Δθor değerlerini karşılaştır. Parametredeki bu kayma kendi başına
bir arıza işareti olabilir mi? Bunu izlemek için nasıl bir kural önerirsin?"""
    ),
    code("# Alıştırma 4\n"),
    md(
        """## 6. Öğrendiklerim

Bu bölüm senin. Kendi cümlelerinle kısaca yaz:

- Çıktı hatası yöntemiyle kalibrasyon nasıl çalışır?
- Güven aralığı neyi gösterir, neyi göstermez?
- Ayırt edilemezlik nedir; nasıl fark edilir, nasıl çözülür?
- Bir aralığın dürüst olduğunu nasıl sınarız?
- Yeniden kalibrasyon neden tehlikeli olabilir?
- Aklında kalan soru:"""
    ),
]

nb = nbformat.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
NotebookClient(
    nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(OUT.parent)}}
).execute()
nbformat.write(nb, OUT)
print(f"Yazıldı: {OUT.relative_to(ROOT)}")
