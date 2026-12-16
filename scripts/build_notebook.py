"""Öğrenme defterini (notebooks/01-birim-deger-ve-termal-model.ipynb) kurar ve çalıştırır.

    uv run --group notebook python -m scripts.build_notebook

Defter elle de düzenlenebilir; bu betik ilk sürümü ve çıktıları yeniden üretmek içindir.
"""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks" / "01-birim-deger-ve-termal-model.ipynb"

md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell

cells = [
    md(
        """# 1. Birim değer sistemi ve trafonun ısıl modeli

Bu defter, `plants/trf/thermal.py` içindeki modelin nereden geldiğini adım adım kurar.

**Nasıl çalışılır:** Her bölümde önce formülü kâğıtta, küçük sayılarla hesapla; sonra hücreyi
çalıştırıp sonucunu karşılaştır. "Alıştırma" hücreleri boş bırakıldı, onları sen dolduracaksın.

Çalıştırmak için: `uv sync --group notebook`, sonra defteri VS Code ya da Jupyter ile aç.
GitHub'da açarsan çıktılarıyla birlikte okunur, ama çalıştırılamaz.

**Bölümler**
1. Birim değer (per-unit) sistemi
2. Enerji dengesinden birinci dereceden modele
3. Ayrıklaştırma: adım boyu, kararlılık ve hata
4. Sıcak nokta ve aşma
5. Yaşlanma
6. Doğrulama: sayfayla karşılaştırma
7. Öğrendiklerim"""
    ),
    code(
        """import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().parent))  # depo kökü: plants paketi oradan yüklenir

import matplotlib.pyplot as plt

from plants.trf.aging import relative_aging_rate
from plants.trf.daily import periodic_day
from plants.trf.thermal import OilThermal, onan_defaults, steady_state, step_response

plt.rcParams.update({"figure.figsize": (8, 3.6), "figure.dpi": 72, "axes.grid": True, "grid.alpha": 0.3})"""
    ),
    md(
        """## 1. Birim değer (per-unit) sistemi

Güç sisteminde büyüklükler çoğu zaman bir **taban değere** bölünerek yazılır. Böylece 100 kVA'lık
ve 10 MVA'lık trafo aynı ölçekte karşılaştırılır: "anma akımının 1,2 katı" ikisi için de aynı
anlama gelir.

Üç fazlı bir sistemde taban güç $S_b$ ve taban gerilim $U_b$ (fazlar arası) seçilince ötekiler çıkar:

$$I_b = \\frac{S_b}{\\sqrt{3}\\,U_b} \\qquad Z_b = \\frac{U_b^2}{S_b}$$

Isıl modelde kullanılan iki birim değer:

- **Yük faktörü** $K = I / I_r$: akımın anma akımına oranı. $K = 1$ anma yüktür.
- **Kayıp oranı** $R = P_k / P_0$: anma yükteki yük (bakır) kaybının boşta (demir) kayba oranı.

Boşta kayıp yükten bağımsızdır, yük kaybı akımın karesiyle artar:

$$P(K) = P_0 + K^2 P_k$$"""
    ),
    code(
        """S_r, U_lv = 1000e3, 400.0   # VA, V
P0, Pk = 693.0, 7600.0      # W; AB 548/2014 Kademe 2, 1000 kVA

I_r = S_r / (math.sqrt(3) * U_lv)
R = Pk / P0
print(f"AG anma akımı I_r = {I_r:.0f} A")
print(f"Kayıp oranı    R  = {R:.2f}")
for K in (0.5, 1.0, 1.2):
    print(f"K = {K}: toplam kayıp {P0 + K**2 * Pk:7.0f} W")"""
    ),
    md(
        """**Alıştırma 1.** 2500 kVA, 400 V'luk bir trafonun AG anma akımı kaç amperdir? $P_0$ = 1575 W,
$P_k$ = 18 500 W ise $K = 0{,}8$'de toplam kayıp kaç W'tır? Önce elle hesapla, sonra aşağıda dene."""
    ),
    code("# Alıştırma 1\n"),
    md(
        """## 2. Enerji dengesinden birinci dereceden modele

Trafoyu tek bir ısı kütlesi gibi düşün: ısı kapasitesi $C$ (J/K), ortama ısıl direnci $R_{th}$ (K/W).
Kayıplar ($P$) ısı üretir; ortamdan sıcak olan kısım ısıyı dışarı verir:

$$C\\,\\frac{d\\theta}{dt} = P - \\frac{\\theta - \\theta_a}{R_{th}}$$

$\\Delta\\theta = \\theta - \\theta_a$ artış olsun. $\\tau = C R_{th}$ ve dengedeki artış
$\\Delta\\theta_u = P R_{th}$ yazılınca:

$$\\tau\\,\\frac{d\\,\\Delta\\theta}{dt} = \\Delta\\theta_u - \\Delta\\theta$$

Bu, **birinci dereceden** bir denklemdir; çözümü üsteldir. Yük ani değişirse artış yeni dengesine
$\\tau$ zaman sabitiyle gider: $\\tau$ sonra yolun %63'ü, $3\\tau$ sonra %95'i alınır.

**Gerçek trafodaki fark:** yağ ısındıkça incelir ve daha hızlı dolaşır; soğuma iyileşir. Bu yüzden
denge artışı kayıpla doğrusal değil, $x$ üssüyle büyür (ONAN'da $x = 0{,}8$). Kayıplar anma
değerine bölünerek yazılır:

$$\\Delta\\theta_{ou} = \\Delta\\theta_{or}\\left(\\frac{1 + K^2 R}{1 + R}\\right)^x$$

$\\Delta\\theta_{or}$, anma yükte üst yağ artışıdır ve trafonun ısınma deneyinden gelir."""
    ),
    code(
        """p = onan_defaults(1000, P0, Pk)
print(p)
for K in (0.5, 1.0, 1.2, 1.5):
    o, h = steady_state(p, K, 25.0)
    print(f"K = {K}: denge üst yağ {o:5.1f} °C, sıcak nokta {h:5.1f} °C")

t = list(range(0, 900, 5))
o = [step_response(p, 0.5, 1.2, 25.0, x)[0] for x in t]
plt.plot([x / 60 for x in t], o)
plt.axhline(steady_state(p, 1.2, 25.0)[0], ls="--", c="grey")
plt.xlabel("saat"); plt.ylabel("üst yağ, °C"); plt.title("Yük 0,5 → 1,2: üst yağın basamak yanıtı")
plt.show()"""
    ),
    md(
        """**Alıştırma 2.** Yukarıdaki trafoda ($\\Delta\\theta_{or}$ = 55 K, $R$ ≈ 10,97, $x$ = 0,8)
$K = 1{,}2$'de dengedeki üst yağ artışını elle hesapla. Ortam 25 °C ise üst yağ kaç derece olur?
Çıktıdaki değerle karşılaştır."""
    ),
    code("# Alıştırma 2\n"),
    md(
        """## 3. Ayrıklaştırma: adım boyu, kararlılık ve hata

Bilgisayar türevi doğrudan hesaplayamaz; zamanı $h$ uzunluğunda adımlara böler. **Açık Euler**
yönteminde bir sonraki değer, şimdiki eğimle bir adım ilerlenerek bulunur:

$$\\Delta\\theta_{n+1} = \\Delta\\theta_n + \\frac{h}{\\tau}\\left(\\Delta\\theta_u - \\Delta\\theta_n\\right)$$

IEC 60076-7'nin fark denklemleri tam olarak budur. İki şey öğrenmek gerekiyor:

- **Kararlılık:** $h/\\tau > 1$ olunca çözüm dengeyi aşar ve salınır; $h/\\tau > 2$ olunca salınım büyür
  ve çözüm patlar. Standart bu yüzden adımın en küçük zaman sabitinin yarısını aşmamasını ister.
- **Doğruluk:** Euler birinci derecedendir: hata $h$ ile orantılıdır. Adım yarıya inince hata da
  yarıya iner."""
    ),
    code(
        """tau, target = 10.0, 1.0
fig, ax = plt.subplots()
for ratio in (0.2, 1.0, 1.6, 2.1):
    h, y, ys = ratio * tau, 0.0, [0.0]
    for _ in range(12):
        y += h / tau * (target - y)
        ys.append(y)
    ax.plot([i * h for i in range(len(ys))], ys, marker="o", ms=3, label=f"h/τ = {ratio}")
tt = [i / 2 for i in range(0, 150)]
ax.plot(tt, [1 - math.exp(-x / tau) for x in tt], "k--", label="kesin çözüm")
ax.set_ylim(-0.5, 2.2); ax.set_xlim(0, 75); ax.set_xlabel("dakika"); ax.legend(); ax.set_title("Adım boyu ve kararlılık")
plt.show()"""
    ),
    code(
        """def max_error(p, h, K0=0.5, K1=1.3):
    m = OilThermal.steady(p, K0, 25.0, max_substep=h)
    worst = 0.0
    for t in range(1, 601):
        m.step(K1, 25.0, 1.0)
        o, th = step_response(p, K0, K1, 25.0, t)
        worst = max(worst, abs(m.theta_o - o), abs(m.theta_h - th))
    return worst

for h in (1.0, 0.5, 0.25):
    print(f"adım {h:4} dk: analitik çözümden en büyük sapma {max_error(p, h):.3f} K")"""
    ),
    md(
        """**Alıştırma 3.** Bu trafoda en küçük zaman sabiti $k_{22}\\tau_w = 2 \\times 4 = 8$ dakika.
Adım 1 dakikayken $h/\\tau$ kaçtır? 10 dakikalık adım kullansaydık ne olurdu? `OilThermal.steady(p, 1.0, 25.0, max_substep=10)`
satırını çalıştırıp modelin neden reddettiğine bak."""
    ),
    code("# Alıştırma 3\n"),
    md(
        """## 4. Sıcak nokta ve aşma

Sargının en sıcak noktası ($\\theta_h$) üst yağdan $H g_r$ kadar sıcaktır; bu fark da yükle büyür
($K^y$). Sargı küçük bir kütledir, hızlı ısınır ($\\tau_w$ birkaç dakika); yağ büyük bir kütledir,
yavaş ısınır ($\\tau_o$ birkaç saat).

Orta ve büyük güçlü trafolarda yük ani artınca sargı hemen ısınır, ama yağın sargı içindeki dolaşımı
henüz hızlanmamıştır. Sıcak nokta farkı kısa süre dengedeki değerinin üstüne çıkar: buna **aşma**
denir. Standart bunu iki terimle yazar ($\\Delta\\theta_{h1} - \\Delta\\theta_{h2}$, $k_{21} = 2$).
Dağıtım trafolarında $k_{21} = 1$ ve aşma yoktur."""
    ),
    code(
        """fig, ax = plt.subplots()
for name, q in (("Dağıtım, 1000 kVA (k21 = 1)", p), ("Orta güç, 6300 kVA (k21 = 2)", onan_defaults(6300, 3340, 38700))):
    t = list(range(0, 300))
    g = [step_response(q, 0.5, 1.3, 25.0, x)[1] - step_response(q, 0.5, 1.3, 25.0, x)[0] for x in t]
    ax.plot([x / 60 for x in t], g, label=name)
    ax.axhline(q.hot_spot_gradient(1.3), ls=":", c=ax.lines[-1].get_color())
ax.set_xlabel("saat"); ax.set_ylabel("θh − θo, K"); ax.legend(); ax.set_title("Yük 0,5 → 1,3: sıcak nokta farkı (noktalı: denge)")
plt.show()"""
    ),
    md(
        """## 5. Yaşlanma

Sargı kâğıdının ömrünü sıcak nokta belirler. Normal kraft kâğıtta 98 °C'de yaşlanma hızı 1 kabul
edilir ve her 6 K artış hızı ikiye katlar:

$$V = 2^{(\\theta_h - 98)/6}$$

Isıl iyileştirilmiş kâğıtta Arrhenius bağıntısı kullanılır, anma sıcaklığı 110 °C'dir. Bir gündeki
ömür kaybı $L = \\int V\\,dt$'dir: 24 saat boyunca $V = 1$ ise bir günlük ömür harcanmıştır.

Aşağıda konut profiliyle (akşam tepesi) bir gün: sıcak noktadaki birkaç derecelik fark, yaşlanmayı
katlarca değiştirir."""
    ),
    code(
        """day = periodic_day(p, "home", 1.05, 25.0)
hours = [i / 60 for i in range(1440)]
fig, ax = plt.subplots()
ax.plot(hours, day.theta_a, label="ortam"); ax.plot(hours, day.theta_o, label="üst yağ"); ax.plot(hours, day.theta_h, label="sıcak nokta")
ax2 = ax.twinx(); ax2.plot(hours, day.V, c="grey", ls=":", label="V"); ax2.set_ylabel("yaşlanma hızı V"); ax2.grid(False)
ax.set_xlabel("saat"); ax.set_ylabel("°C"); ax.legend(loc="upper left"); ax.set_title("Konut profili, tepe %105")
plt.show()
print(f"En yüksek sıcak nokta {day.max_h:.1f} °C, günlük ömür kaybı {day.loss_of_life_h:.2f} saat (24 saat = anma)")"""
    ),
    md(
        """**Alıştırma 4.** Sıcak nokta 110 °C'de sabit kalsa normal kraft kâğıt bir günde kaç günlük
ömür harcar? İyileştirilmiş kâğıt için aynı soru: `relative_aging_rate(110, "upgraded")`."""
    ),
    code("# Alıştırma 4\n"),
    md(
        """## 6. Doğrulama: sayfayla karşılaştırma

Bu Python modeli, tarayıcıdaki sayfanın (`index.html`) hesabıyla karşılaştırıldı (`tests/test_page_parity.py`).

- **Sabit ortamda** iki model aynı sonucu veriyor (fark 10⁻⁶ K, yuvarlama).
- **Ortam gün içinde değişince** ayrılıyorlar. Standartta ortam, üst yağ denkleminin içindedir:
  yağ, havadaki değişimi $k_{11}\\tau_o$ gecikmesiyle izler. Sayfa ise artışı ayrı hesaplayıp ortamı
  sonradan ekliyor; yani havadaki değişim yağa anında geçiyor.

Aşağıdaki grafik farkı gösteriyor. Ayrıntı: `docs/dogrulama/01-termal-model.md`."""
    ),
    code(
        """import json

ref = json.loads(Path("../tests/fixtures/js_reference.json").read_text())
case = next(c for c in ref["cases"] if c["swing"] and c["kva"] == 1000)
q = onan_defaults(case["kva"], case["p0"], case["pk"], case["dor"], case["dhr"])
ours = periodic_day(q, case["prof"], case["peak"] / 100, case["amb"], case["swing"])
step = ref["minutes_per_point"]
hrs = [i * step / 60 for i in range(len(case["o"]))]
fig, ax = plt.subplots()
ax.plot(hrs, case["a"], c="grey", lw=1, label="ortam")
ax.plot(hrs, case["o"], label="üst yağ, sayfa")
ax.plot(hrs, ours.theta_o[::step], label="üst yağ, standart (Python)")
ax.set_xlabel("saat"); ax.set_ylabel("°C"); ax.legend(); ax.set_title("Günlük ±5 K ortam salınımı")
plt.show()"""
    ),
    md(
        """## 7. Öğrendiklerim

Bu bölüm senin. Kendi cümlelerinle kısaca yaz:

- Birim değer sistemi neden kullanılır?
- Üst yağ neden saatler, sargı neden dakikalar mertebesinde ısınır?
- Adım boyu seçerken neye dikkat edilir?
- Sayfa ile standart arasındaki fark hangi durumda büyür, hangisinde kaybolur?
- Aklında kalan soru:"""
    ),
]

nb = nbformat.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
NotebookClient(
    nb, timeout=120, kernel_name="python3", resources={"metadata": {"path": str(OUT.parent)}}
).execute()
nbformat.write(nb, OUT)
print(f"Yazıldı: {OUT.relative_to(ROOT)}")
