"""Öğrenme defterini (notebooks/04-kalman-filtresi.ipynb) kurar ve çalıştırır.

uv run --group notebook python -m scripts.build_notebook_04
"""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks" / "04-kalman-filtresi.ipynb"

md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell

cells = [
    md(
        """# 4. Kalman filtresi: durum kestirimi ve "ne değişti?"

Bu defter `twin/trf/kalman.py` dosyasının arkasındaki fikirleri kurar. Rapor: `docs/dogrulama/04-kalman.md`.
Yardımcı kaynak: R. Labbe, *Kalman and Bayesian Filters in Python* (ücretsiz), 1–8. bölümler.

**Bölümler**
1. Tek sayılık Kalman filtresi, elle
2. Filtre trafoda: tutarlılık (NIS)
3. İki açıklamanın yarışı: soğutma mı, sensör mü?
4. Yanlış açıklamanın bedeli: sıcak nokta
5. Veri kesintisi: belirsizliği ölçümden öğrenmek
6. Öğrendiklerim"""
    ),
    code(
        """import math
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.cwd().parent))

import matplotlib.pyplot as plt
import numpy as np

from plants.core import DataGap, SensorDrift
from plants.trf import CoolingDegradation, TransformerPlant, simulate
from twin.trf import (
    HYPOTHESES, HotSpotPrior, KalmanTuning, calibrate, estimate_hot_spot, learn_gap_error,
    log_likelihood, observations, run_filter, tune_oil_noise,
)

plt.rcParams.update({"figure.figsize": (8, 3.6), "figure.dpi": 72, "axes.grid": True, "grid.alpha": 0.3})
START = datetime(2026, 7, 1, tzinfo=UTC)
DAY = timedelta(days=1)
TRAIN = (START + 2 * DAY, START + 10 * DAY)
EVENT = START + 11 * DAY
OIL = ("transformer-1", "top_oil_temperature")


def world(faults=(), scenarios=(), seed=2, days=16):
    plant = TransformerPlant.preset("trf-a", START, seed=seed, faults=faults)
    r = simulate(plant, START, START + days * DAY, timedelta(minutes=10), scenarios)
    return plant, r, observations(r.samples, plant.rating.lv_current)


def day(times):
    return np.array([(t - START).total_seconds() / 86400 for t in times])"""
    ),
    md(
        """## 1. Tek sayılık Kalman filtresi, elle

Bir sıcaklığı ($x$) gürültülü bir sensörle ölçüyoruz. Sıcaklık yavaşça, bilinmeyen bir yöne kayabiliyor
(rastgele yürüyüş). Her adımda iki iş yapılır:

**Tahmin:** $\\hat x^- = \\hat x$, $\\;P^- = P + Q$ (belirsizlik büyür)

**Düzeltme:** yenilik $y = z - \\hat x^-$, $\\;S = P^- + R$, kazanç $K = P^-/S$

$$\\hat x = \\hat x^- + K\\,y, \\qquad P = (1-K)\\,P^-$$

Kazanç $K$, iki belirsizliğin oranıdır. Model belirsizse ($P^-$ büyük) $K \\to 1$ olur ve ölçüme
güvenilir; ölçüm gürültülüyse ($R$ büyük) $K \\to 0$ olur ve modele güvenilir. Aşağıda ilk üç adım
sayılarla yazdırılıyor; birini elle hesaplayıp karşılaştır."""
    ),
    code(
        """rng = np.random.default_rng(0)
Q, R = 0.01, 0.25          # süreç ve ölçüm varyansı, K²
truth = 60 + np.cumsum(rng.normal(0, math.sqrt(Q), 60))
z = truth + rng.normal(0, math.sqrt(R), 60)

x, P = z[0], R              # ilk ölçümle başla
xs, ps = [x], [P]
for k in range(1, 60):
    P_prior = P + Q
    S = P_prior + R
    K = P_prior / S
    y = z[k] - x
    x, P = x + K * y, (1 - K) * P_prior
    xs.append(x); ps.append(P)
    if k <= 3:
        print(f"adım {k}: P⁻={P_prior:.4f}  K={K:.3f}  y={y:+.3f}  x̂={x:.3f}  P={P:.4f}")

# Kararlı durumda P⁻, P⁻ = P⁻·R/(P⁻+R) + Q denkleminin çözümüdür (Riccati):
p_inf = (Q + math.sqrt(Q * Q + 4 * Q * R)) / 2
print(f"kararlı P⁻ (formül) = {p_inf:.4f},  filtrede son P⁻ = {ps[-2] + Q:.4f}")

xs, sd = np.array(xs), np.sqrt(ps)
fig, ax = plt.subplots()
ax.plot(z, ".", ms=3, label="ölçüm")
ax.plot(truth, label="gerçek")
ax.plot(xs, label="filtre")
ax.fill_between(range(60), xs - 2 * sd, xs + 2 * sd, alpha=0.2, label="±2σ")
ax.set_xlabel("adım"); ax.set_ylabel("°C"); ax.legend()
plt.show()"""
    ),
    md(
        """**Alıştırma 1.** `Q`'yu 10 kat büyüt, sonra 10 kat küçült. Kazanç ve filtrenin gürültüyü
bastırması nasıl değişiyor? Hangi durumda filtre gerçeğin gerisinde kalıyor?"""
    ),
    code("# Alıştırma 1\n"),
    md(
        """## 2. Filtre trafoda: tutarlılık (NIS)

İkizin filtresinde durum yalnızca bir sayı değil: üst yağ $\\theta_o$, soğutma çarpanı $c$ ve sensör kayması
$b$ (ve ikisinin değişim hızları). Model doğrusal olmadığı için her adımda doğrusallaştırılır
(**genişletilmiş** Kalman filtresi, EKF).

Model hatası ($Q$) ne kadar büyük seçilmeli? Bunu ölçümden öğrenebiliriz. Filtre tutarlıysa
**normalleştirilmiş yenilik karesi** $\\text{NIS} = y^2/S$, 1 serbestlik dereceli $\\chi^2$ dağılımına
uyar ve ortalaması 1'dir. `tune_oil_noise`, sağlıklı bir pencerede ortalama NIS'i 1 yapan $Q$'yu arar.
Bu ayar cevap anahtarına bakmaz, yalnızca yeniliklere bakar."""
    ),
    code(
        """plant, r, obs = world()
cal = calibrate(obs.window(*TRAIN), plant.nominal_params)
q = tune_oil_noise(cal.model, obs.window(*TRAIN))
print(f"öğrenilen model hatası: {q:.2f} K/√gün")

test = obs.window(START + 10 * DAY, START + 16 * DAY)
kf = run_filter(cal.model, test, KalmanTuning(oil_per_day=q))
y = kf.innovation / np.sqrt(kf.innovation_var)
print(f"sınamada NIS ortalaması {kf.nis.mean():.2f} (hedef 1)")
print(f"NIS > 2,71 oranı %{100 * (kf.nis > 2.706).mean():.0f} (hedef %10)")
print(f"ardışık yeniliklerin ilintisi {np.corrcoef(y[:-1], y[1:])[0, 1]:.2f} (hedef 0)")"""
    ),
    md(
        """Ortalama tutuyor, ama ardışık yenilikler birbirine benziyor. Filtrenin varsaydığı gibi bağımsız
değiller: sensör gürültüsü ilişkili ve modelin açıklayamadığı küçük farklar saatlerce sürüyor. Bunun
sonucu şu: aşağıdaki olabilirlik hesapları kanıtı abartır. Raporda kanıt, ilintiden hesaplanan
$(1+\\varphi)/(1-\\varphi)$ katsayısına bölünüyor (3. defterdeki güven aralığı düzeltmesinin aynısı)."""
    ),
    code("# Alıştırma 2: q'yu 3 kat büyütüp küçült; NIS ortalaması nasıl değişiyor?\n"),
    md(
        """## 3. İki açıklamanın yarışı: soğutma mı, sensör mü?

Ölçülen üst yağ beklenenden yüksekse iki açıklama vardır:

- **soğutma bozuldu:** ısıl direnç arttı. Hem ısınma ($\\Delta\\theta_{or}$) hem zaman sabiti ($\\tau_o$)
  aynı oranda büyür. Fark yükle büyür ve gecikmeyle gelir.
- **sensör kaydı:** gerçek yağ değişmedi, okuma kaydı. Fark yükten bağımsızdır ve hemen görünür.

Her açıklama için ayrı bir filtre çalışır. Her filtre, gelen ölçümü ne kadar iyi öngördüğüyle puan alır
(log olabilirlik). İki puanın farkı, verinin hangi açıklamayı ne kadar desteklediğidir: **log Bayes
çarpanı**."""
    ),
    code(
        """events = {
    "soğutma %10": ((CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.1, hold=3 * DAY),), ()),
    "sensör +0,5 K/gün": ((), (SensorDrift(*OIL, EVENT, 5 * DAY, rate_per_day=0.5),)),
}
fig, axes = plt.subplots(2, 2, figsize=(10, 6), sharex=True)
for col, (name, (faults, scenarios)) in enumerate(events.items()):
    ax, bx = axes[0, col], axes[1, col]
    plant, r, obs = world(faults, scenarios)
    cal = calibrate(obs.window(*TRAIN), plant.nominal_params)
    q = tune_oil_noise(cal.model, obs.window(*TRAIN))
    watch = obs.window(START + 10 * DAY, START + 16 * DAY)
    ll = {}
    for k, t in HYPOTHESES.items():
        t = KalmanTuning(**{**t.__dict__, "oil_per_day": q})
        ll[k] = np.cumsum(log_likelihood(run_filter(cal.model, watch, t)))
    d = day(watch.times)
    ax.plot(d, ll["sogutma"] - ll["saglikli"], label="soğutma − sağlıklı")
    ax.plot(d, ll["sensor"] - ll["saglikli"], label="sensör − sağlıklı")
    ax.axvline(11, color="gray", ls=":")
    ax.set_yscale("symlog"); ax.set_title(f"gerçekte: {name}")
    bx.plot(d, ll["sogutma"] - ll["sensor"], color="C2")
    bx.axhline(0, color="k", lw=0.8); bx.axvline(11, color="gray", ls=":")
    bx.set_yscale("symlog"); bx.set_xlabel("gün")
axes[0, 0].set_ylabel("açıklama − sağlıklı"); axes[0, 0].legend()
axes[1, 0].set_ylabel("soğutma − sensör\\n(> 0: soğutma)")
plt.tight_layout()
plt.show()"""
    ),
    md(
        """Üst satırda iki eğri de olaydan sonra hızla, binlerce birime yükselir: **bir şey değişti** demek kolay.
Hangisinin değiştiğini söylemek daha zordur. Alt satırdaki fark, üst satırın yanında küçük kalır ve
günler içinde birikir. Ayrım, yükün ve havanın gün içindeki değişiminden gelir.

**Neden "yumuşak" değişim?** İlk denemede $c$ ve $b$'nin kendisi rastgele yürüyordu. Bu durumda $c$,
saatlik küçük model hatalarını da izleyebiliyordu ve gürültüsüz veride sensör kaymasını soğutma diye
açıklıyordu. Gerçekte ikisi de günler içinde gelişir. Bu yüzden filtrede yalnızca **değişim hızları**
rastgele yürür (*integrated random walk*); $c$ ve $b$ düzgün eğriler çizer."""
    ),
    code(
        "# Alıştırma 3: HYPOTHESES['sogutma'] içindeki cooling_trend_per_day'i 0.01 ve 0.2 yap; sonuç değişiyor mu?\n"
    ),
    md(
        """## 4. Yanlış açıklamanın bedeli: sıcak nokta

Sıcak nokta, üst yağın üstüne kurulur. Sensör kaydıysa ölçülen yağ yanlıştır ve filtrenin
**ayıkladığı** yağ kullanılmalıdır. Soğutma bozulduysa ölçüm doğrudur. Arıza sensör kayması sanılırsa
filtre gerçek ısınmayı "sensör hatası" diye çıkarır ve sıcak nokta **düşük** görünür."""
    ),
    code(
        """faults = (CoolingDegradation(EVENT, ramp=2 * DAY, factor=1.1, hold=3 * DAY),)
plant, r, obs = world(faults)
cal = calibrate(obs.window(*TRAIN), plant.nominal_params)
q = tune_oil_noise(cal.model, obs.window(*TRAIN))
watch = obs.window(START + 10 * DAY, START + 16 * DAY)
truth = {row.at: row.hot_spot for row in r.truth}  # yalnızca değerlendirme için
th = np.array([truth[t] for t in watch.times])
d = day(watch.times)

fig, ax = plt.subplots()
ax.plot(d, th, color="k", lw=1, label="gerçek (cevap anahtarı)")
for key, label in (("sogutma", "soğutma varsayımı"), ("sensor", "sensör varsayımı")):
    kf = run_filter(cal.model, watch, KalmanTuning(**{**HYPOTHESES[key].__dict__, "oil_per_day": q}))
    est = estimate_hot_spot(watch, cal, HotSpotPrior(), draws=60, top_oil=kf.top_oil, top_oil_std=kf.top_oil_std)
    ax.plot(d, est.median, lw=1, label=label)
ax.axvline(11, color="gray", ls=":")
ax.set_xlabel("gün"); ax.set_ylabel("sıcak nokta, °C"); ax.legend(); ax.set_title("Gerçekte soğutma arızası")
plt.show()"""
    ),
    md(
        """**Alıştırma 4.** Emin olunamayan durumda hangi sıcak noktayı raporlardın? Bir trafo işletmecisi
için "yanlış alarm" ile "kaçırılan aşırı ısınma"nın bedeli aynı mı?"""
    ),
    code("# Alıştırma 4\n"),
    md(
        """## 5. Veri kesintisi: belirsizliği ölçümden öğrenmek

Kesinti sırasında yalnızca yağ değil, yük ve hava da bilinmez. Filtrenin $Q$'su yalnızca modelin
hatasını içerir, girdinin bilinmemesini içermez. Bu yüzden kesintiden sonra kendini olduğundan emin
sanır. `learn_gap_error`, sağlıklı veride yapay kesintiler açıp kesinti sonundaki gerçek hatayı ölçer.
Filtre bu hatayı, kesinti süresine göre belirsizliğine ekler. Kesinti sırasında yük ve hava, bir önceki
günün aynı saatleriyle doldurulur."""
    ),
    code(
        """plant, r, obs = world(scenarios=(DataGap(START + 12 * DAY, timedelta(hours=6)),))
cal = calibrate(obs.window(*TRAIN), plant.nominal_params)
tuning = KalmanTuning(oil_per_day=tune_oil_noise(cal.model, obs.window(*TRAIN)))
gap = learn_gap_error(cal.model, obs.window(*TRAIN), tuning)
for h, e in zip((1, 2, 3, 6, 12), gap.rms):
    print(f"{h:2d} saatlik kesintide tipik hata {e:.2f} K")
watch = obs.window(START + 10 * DAY, START + 16 * DAY)
i = int(np.argmax(np.diff(watch.minutes))) + 1
for g, label in ((None, "öğrenilmeden"), (gap, "öğrenilen kesinti hatasıyla")):
    kf = run_filter(cal.model, watch, tuning, gap=g)
    print(f"{label:28s}: hata {kf.innovation[i]:+.2f} K, filtrenin belirsizliği {math.sqrt(kf.innovation_var[i]):.2f} K")"""
    ),
    md(
        """## 6. Öğrendiklerim

Bu bölüm senin. Kendi cümlelerinle kısaca yaz:

- Kalman kazancı neyi tartar?
- Bir filtrenin tutarlı olduğunu nasıl sınarız? NIS neyi gösterir?
- "Bir şey değişti" demek ile "ne değiştiğini" söylemek neden farklı zorlukta?
- Yanlış açıklamanın bedeli neden simetrik değil?
- Filtrenin bilmediği belirsizlik (kesinti) nasıl öğrenilebilir?
- Aklında kalan soru:"""
    ),
]

nb = nbformat.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
NotebookClient(
    nb, timeout=900, kernel_name="python3", resources={"metadata": {"path": str(OUT.parent)}}
).execute()
nbformat.write(nb, OUT)
print(f"Yazıldı: {OUT.relative_to(ROOT)}")
