"""Öğrenme defterini (notebooks/02-olcum-gurultu-ve-gercek-dunya.ipynb) kurar ve çalıştırır.

uv run --group notebook python -m scripts.build_notebook_02
"""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks" / "02-olcum-gurultu-ve-gercek-dunya.ipynb"

md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell

cells = [
    md(
        """# 2. Ölçüm, gürültü ve "gerçek dünya"

Bu defter, `plants/trf/sensors.py`, `plants/core/noise.py` ve `plants/trf/model.py` içindeki benzeticinin
arkasındaki fikirleri kurar. Rapor: `docs/dogrulama/02-benzetici.md`.

**Bölümler**
1. Ölçüm hatasının iki türü: sabit hata ve rastgele hata
2. İlişkili gürültü: AR(1)
3. Gerçek dünya ikiz değildir
4. Etiketli arıza: cevap anahtarı
5. Gözlenebilirlik: ölçümün taşımadığı bilgi
6. Öğrendiklerim"""
    ),
    code(
        """import random
import statistics
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.cwd().parent))

import matplotlib.pyplot as plt

from plants.core import AR1
from plants.trf import TransformerPlant, simulate
from plants.trf.demo import demo_faults
from plants.trf.sensors import PT100_CLASSES, TemperatureSensor
from plants.trf.thermal import OilThermal

plt.rcParams.update({"figure.figsize": (8, 3.6), "figure.dpi": 72, "axes.grid": True, "grid.alpha": 0.3})
START = datetime(2026, 7, 1, tzinfo=UTC)"""
    ),
    md(
        """## 1. Ölçüm hatasının iki türü

- **Sabit hata (doğruluk, *accuracy*):** sensör hep aynı yöne şaşar. Çok ölçüm alıp ortalamak onu
  azaltmaz. Kaynağı kalibrasyon, sensörün kendi toleransıdır.
- **Rastgele hata (kesinlik, *precision*):** her okumada farklıdır. Ortalama almak onu azaltır, ama
  bir sonraki bölümde göreceğimiz gibi sanıldığı kadar hızlı değil.

PT100 sıcaklık sensörlerinin toleransı IEC 60751'de sınıflarla verilir ve sıcaklıkla büyür:

| Sınıf | Tolerans (°C) |
|---|---|
| A | ±(0,15 + 0,002·\\|t\\|) |
| B | ±(0,30 + 0,005·\\|t\\|) |

Benzeticide her sensör bu bant içinde kendine özgü bir yerde durur (−1…1); aynı sensör bandın hep aynı
oranında şaşar."""
    ),
    code(
        """temps = list(range(0, 131, 5))
fig, ax = plt.subplots()
for cls, color in (("A", "tab:blue"), ("B", "tab:orange")):
    tol = [PT100_CLASSES[cls](t) for t in temps]
    ax.fill_between(temps, [-x for x in tol], tol, alpha=0.2, color=color, label=f"{cls} sınıfı bandı")
rng = random.Random(0)
for _ in range(4):
    s = TemperatureSensor.make(rng, "B", noise_sigma=0)
    ax.plot(temps, [s.bias(t) for t in temps], lw=1)
ax.set_xlabel("ölçülen sıcaklık, °C"); ax.set_ylabel("sabit hata, K"); ax.legend(); ax.set_title("PT100 toleransı ve dört B sınıfı sensör")
plt.show()"""
    ),
    md("""**Alıştırma 1.** B sınıfı bir PT100'ün 80 °C'deki toleransını elle hesapla. Bu, üst yağ için
koyduğumuz ±2 K hedefinin ne kadarını tek başına harcar?"""),
    code("# Alıştırma 1\n"),
    md(
        """## 2. İlişkili gürültü: AR(1)

Gerçek ölçüm hataları örnekten örneğe bağımsız değildir: verici ısınır, kablo parazit toplar, hata bir
süre aynı yönde kalır. En basit modeli birinci dereceden özbağlanımlı süreçtir:

$$e_{n+1} = \\varphi\\, e_n + \\sqrt{1 - \\varphi^2}\\;\\sigma\\, w_n, \\qquad w_n \\sim N(0, 1)$$

$\\varphi$ bir adım önceki hatanın ne kadarının kaldığıdır (0: bağımsız, 1'e yakın: çok yavaş kayan).
Karekök terimi, sürecin standart sapmasını $\\sigma$'da sabit tutar.

**Adım boyu.** Aynı fiziksel bellek, adım boyu değişince korunmalı: 10 dakikada $\\varphi$ ise 1 dakikada
$\\varphi^{1/10}$ olur. `AR1` bunu kendisi yapar.

**Neden önemli?** Bağımsız $n$ ölçümün ortalamasının hatası $\\sigma/\\sqrt{n}$'dir. İlişkili ölçümlerde
"etkin" ölçüm sayısı çok daha azdır, yaklaşık $n\\,(1-\\varphi)/(1+\\varphi)$. Ortalama almak, sanıldığı
kadar hızlı iyileşmez."""
    ),
    code(
        """fig, ax = plt.subplots()
for phi in (0.0, 0.9):
    noise = AR1(random.Random(1), 1.0, phi)
    ax.plot([noise.step(600) for _ in range(200)], lw=1, label=f"φ = {phi}")
ax.set_xlabel("örnek (10 dk)"); ax.legend(); ax.set_title("Aynı σ, farklı bellek")
plt.show()

def spread_of_mean(phi, n=100, trials=2000):
    rng = random.Random(2)
    means = []
    for _ in range(trials):
        noise = AR1(rng, 1.0, phi)
        means.append(statistics.fmean(noise.step(600) for _ in range(n)))
    return statistics.pstdev(means)

for phi in (0.0, 0.5, 0.9):
    print(f"φ = {phi}: 100 ölçümün ortalamasının sapması {spread_of_mean(phi):.3f}  (bağımsız olsaydı 0.100)")"""
    ),
    md("""**Alıştırma 2.** φ = 0,9 iken 100 ölçüm, kaç bağımsız ölçüm kadar bilgi taşır? Formülle hesapla ve
yukarıdaki sonuçla karşılaştır: σ/√n_etkin ne çıkıyor?"""),
    code("# Alıştırma 2\n"),
    md(
        """## 3. Gerçek dünya ikiz değildir

Benzetici, ikizin bilmediği bir trafoyu oynar: ısıl parametreleri anma değerinden sapar, kayıplar
beyandan düşüktür, sargı direnci sıcaklıkla artar, yük ve hava dalgalanır, sensörler kusurludur.

Aşağıda **kalibre edilmemiş ikiz** (anma parametreleri, ölçülen akım ve hava) ile ölçülen üst yağ
karşılaştırılıyor. Aradaki fark, 5. adımda kalibrasyonun kapatması gereken boşluk."""
    ),
    code(
        """def nominal_twin(plant, r, step_min=10):
    data = {}
    for s in r.samples:
        data.setdefault(s.source_time, {})[s.signal] = s.value
    times = sorted(data)
    i_r = plant.rating.lv_current
    m = OilThermal.steady(plant.nominal_params, data[times[0]]["load_current"] / i_r, data[times[0]]["air_temperature"])
    out = []
    for t in times:
        d = data[t]
        if t != times[0]:
            m.step(d["load_current"] / i_r, d["air_temperature"], step_min)
        out.append((t, d["top_oil_temperature"], m.theta_o))
    return out

plant = TransformerPlant.preset("trf-a", START, seed=2)
r = simulate(plant, START, START + timedelta(days=5), timedelta(minutes=10))
rows = nominal_twin(plant, r)
hrs = [(t - START).total_seconds() / 3600 for t, _, _ in rows]
fig, ax = plt.subplots()
ax.plot(hrs, [m for _, m, _ in rows], label="ölçülen üst yağ")
ax.plot(hrs, [p for _, _, p in rows], label="kalibre edilmemiş ikiz")
ax.set_xlabel("saat"); ax.set_ylabel("°C"); ax.legend(); ax.set_title("Tohum 2")
plt.show()
print("Anma :", plant.nominal_params)
print("Gerçek:", plant.true_params)"""
    ),
    md("""**Alıştırma 3.** Tohumu değiştir (0, 5, 8). Ölçüm ile ikiz arasındaki ortalama fark nasıl değişiyor?
Gerçek ve anma Δθor oranıyla karşılaştır. Sence fark neden çoğu tohumda eksi yönde?"""),
    code("# Alıştırma 3\n"),
    md(
        """## 4. Etiketli arıza: cevap anahtarı

Gösterim senaryosunda radyatörler iki günde kirlenir; ısıl direnç %10 artar. Arıza fiziğin içindedir:
yağ daha zor soğur. Etiket, arızanın tam olarak ne zaman başladığını söyler ama telemetriyle gitmez:
bir tespit yönteminin başarısı, etiketle karşılaştırılarak ölçülür.

Grafikte ölçüm ile kalibre edilmemiş ikiz arasındaki fark (artık, *residual*) ve gri bantlarla etiketler var."""
    ),
    code(
        """plant = TransformerPlant.preset("trf-a", START, seed=1, faults=demo_faults(START))
r = simulate(plant, START, START + timedelta(days=8), timedelta(minutes=10))
rows = nominal_twin(plant, r)
fig, ax = plt.subplots()
ax.plot([(t - START).total_seconds() / 86400 for t, _, _ in rows], [m - p for _, m, p in rows], lw=1)
for label in r.labels:
    a = (datetime.fromisoformat(label["start"]) - START).total_seconds() / 86400
    b = (datetime.fromisoformat(label["end"]) - START).total_seconds() / 86400
    ax.axvspan(a, b, color="grey", alpha=0.2)
    ax.text(a, ax.get_ylim()[1] * 0.9, label["kind"], fontsize=8)
ax.set_xlabel("gün"); ax.set_ylabel("ölçülen − ikiz, K"); ax.set_title("Artık ve etiketler")
plt.show()"""
    ),
    md(
        """Arıza yokken de artık her akşam yükseliyor ve aşırı yükte sıçrıyor. Bunun üç kaynağı var:
anma ile gerçek parametrelerin farkı, standart modelde olmayan sargı direnci etkisi ve ikizin akımı
10 dakikada bir görmesi. Ayrıntı: `docs/dogrulama/02-benzetici.md`, Bulgu 4. Bir tespit yöntemi bu yapıyı
arıza sanmamalı."""
    ),
    md(
        """## 5. Gözlenebilirlik: ölçümün taşımadığı bilgi

Bir parametreyi ölçümden öğrenebilmek için, o parametre değişince ölçümün de değişmesi gerekir. IEC 60076-7
modelinde üst yağ denklemi sıcak nokta terimlerine bağlı değildir. Hgr değişince sıcak nokta değişir,
üst yağ değişmez. Yani üst yağ ölçümü Hgr hakkında bilgi taşımaz."""
    ),
    code(
        """def run_with_hgr(factor):
    p = TransformerPlant.preset("trf-a", START, seed=0)
    p.true_params = replace(p.true_params, hgr=p.true_params.hgr * factor)
    p.thermal = OilThermal.steady(p.true_params, p.K, p.theta_a)
    return simulate(p, START, START + timedelta(days=2), timedelta(minutes=10)).truth

base, more = run_with_hgr(1.0), run_with_hgr(1.3)
hrs = [(t.at - START).total_seconds() / 3600 for t in base]
fig, ax = plt.subplots()
ax.plot(hrs, [b.hot_spot for b in base], label="sıcak nokta, Hgr")
ax.plot(hrs, [m.hot_spot for m in more], label="sıcak nokta, 1,3·Hgr")
ax.plot(hrs, [b.top_oil for b in base], label="üst yağ, Hgr")
ax.plot(hrs, [m.top_oil for m in more], "--", label="üst yağ, 1,3·Hgr")
ax.set_xlabel("saat"); ax.set_ylabel("°C"); ax.legend(fontsize=8); ax.set_title("Hgr değişince ne değişir?")
plt.show()
print(f"Üst yağdaki en büyük fark {max(abs(a.top_oil - b.top_oil) for a, b in zip(base, more)):.2f} K")"""
    ),
    md("""**Alıştırma 4.** Hgr'yi öğrenebilmek için ne ölçmek gerekirdi? Hangi belgede (fabrikada yapılan
hangi deneyin raporunda) bu değer zaten yazar? İpucu: IEC 60076-2."""),
    code("# Alıştırma 4\n"),
    md(
        """## 6. Öğrendiklerim

Bu bölüm senin. Kendi cümlelerinle kısaca yaz:

- Sabit hata ile rastgele hata arasındaki fark nedir, hangisi ortalama alarak azalır?
- İlişkili gürültü neden ortalamayı yanıltır?
- Benzetici neden ikizle aynı model olmamalı?
- Gözlenebilirlik ne demek; sıcak nokta için ne anlama geliyor?
- Aklında kalan soru:"""
    ),
]

nb = nbformat.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
NotebookClient(
    nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(OUT.parent)}}
).execute()
nbformat.write(nb, OUT)
print(f"Yazıldı: {OUT.relative_to(ROOT)}")
