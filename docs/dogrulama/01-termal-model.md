# Doğrulama 1: yağlı trafo ısıl modeli

> **Kapsam:** `plants/trf/thermal.py` (IEC 60076-7 fark denklemleri) ve `plants/trf/aging.py`.
> **Sayılar:** `uv run python -m scripts.validate_thermal` çıktısıdır. Bu raporu güncellerken betiği yeniden çalıştırın.

## Özet

| Denetim | Sonuç |
|---|---|
| Denge: anma yükte artışlar Δθor ve Hgr | Tam |
| Analitik basamak yanıtı, 1 dk adım | En büyük sapma 0,67 K; kuramsal tahminle uyumlu |
| Sayısal yöntemin derecesi | Birinci derece: adım yarıya inince hata yarıya iniyor |
| Kararlılık sınırı | Standardın koşulu (adım ≤ en küçük zaman sabitinin yarısı) kodda zorunlu |
| Yaşlanma bağıntıları | 98 °C'de V = 1, her 6 K'de iki kat; iyileştirilmiş kâğıtta 110 °C'de V = 1 |
| Birimler (`pint`) | Anma akımı, kayıp oranı ve Euler katsayısı tutarlı |
| Sayfa ile karşılaştırma, sabit ortam | Aynı sonuç (fark 5×10⁻⁷ K, yuvarlama) |
| Sayfa ile karşılaştırma, değişen ortam | İlk karşılaştırmada 3 K'e kadar fark çıktı (Bulgu 1); sayfa düzeltildi, artık aynı |
| SWAPP sözleşmesi | Mesaj ve katalog alanları SWAPP'ın koduyla aynı |
| IEC 60076-7 örnek hesabı | **Yapılmadı:** standart metni gerekiyor |

## 1. Analitik çözümle karşılaştırma

Yük sabitken üç fark denkleminin sürekli zamandaki karşılıkları doğrusaldır ve birbirinden bağımsızdır.
Her biri üstel olarak yeni dengesine gider, kesin çözümleri yazılabilir (`step_response`).

Denenen durum: K = 0,5'te dengedeki trafo t = 0'da K = 1,3'e geçiyor, 10 saat izleniyor.

| Trafo | Adım (dk) | En büyük hata (K) | Kuramsal tahmin (K) | Oran (önceki adım / bu adım) |
|---|---|---|---|---|
| Dağıtım, 1000 kVA | 1 | 0,672 | 0,630 | |
| Dağıtım, 1000 kVA | 0,5 | 0,327 | 0,315 | 2,06 |
| Dağıtım, 1000 kVA | 0,25 | 0,161 | 0,158 | 2,03 |
| Orta güç, 6300 kVA | 1 | 0,512 | 0,478 | |
| Orta güç, 6300 kVA | 0,5 | 0,253 | 0,239 | 2,02 |
| Orta güç, 6300 kVA | 0,25 | 0,126 | 0,120 | 2,01 |

**Kuramsal tahmin.** Açık Euler, $y' = (A - y)/\tau$ denkleminde $y_n = A\,(1 - (1 - h/\tau)^n)$ verir.
Kesin çözümden farkının en büyük değeri, birinci dereceden terimle $A \cdot h/(2\tau) \cdot e^{-1}$'dir
ve $t = \tau$ anında oluşur. En hızlı bileşen sargıdır: $A$, $\Delta\theta_{h1}$'in sıçraması,
$\tau = k_{22}\tau_w$.

Ölçülen hata tahminden %5–7 büyük; fark ikinci dereceden terimlerden geliyor ve adım küçüldükçe
kapanıyor. Oranın 2'ye yakın olması yöntemin birinci dereceden olduğunu doğruluyor.

**Sonuç.** 1 dakikalık adımda sayısal hata 0,7 K'in altında. Bu hata üst yağ sensörünün
belirsizliğiyle (yaklaşık ±1 K) aynı mertebede ve sıcak nokta hedefinin (±5 K) çok altında.
Daha küçük adım gerekmiyor.

## 2. Sayfayla karşılaştırma

`node scripts/js-reference.mjs` sayfanın kendi kodunu (yük profilleri, ortam, yaşlanma, `simulate()`)
tarayıcısız çalıştırıp `tests/fixtures/js_reference.json` dosyasına yazar. Python modeli aynı girdilerle
aynı üç günlük döngüyü çalıştırır; üçüncü gün karşılaştırılır.

### Sabit ortam

| Durum | En büyük fark, üst yağ (K) | En büyük fark, sıcak nokta (K) | Sayfa θh max (°C) | Python θh max (°C) |
|---|---|---|---|---|
| 1000 kVA, konut, tepe %105, ortam 25 °C | 5,0×10⁻⁷ | 5,0×10⁻⁷ | 90,29 | 90,29 |
| 1000 kVA, sanayi, tepe %130, ortam 30 °C, iyileştirilmiş kâğıt | 5,0×10⁻⁷ | 5,0×10⁻⁷ | 145,68 | 145,68 |
| 2500 kVA, şarj istasyonu, tepe %120, ortam 20 °C | 5,0×10⁻⁷ | 5,0×10⁻⁷ | 88,82 | 88,82 |
| 6300 kVA, konut, tepe %110, ortam 25 °C | 5,0×10⁻⁷ | 5,0×10⁻⁷ | 106,52 | 106,52 |

Kalan fark, karşılaştırma dosyasındaki 10⁻⁶'lık yuvarlamadır. Dağıtım ve orta güç katsayılarının ikisi de,
iki kâğıt türü de kapsanıyor.

### Günlük ortam salınımı (±5 K), sayfa düzeltilmeden önce

Düzeltmeden sonra bu durumlar da sabit ortamdaki gibi 10⁻⁶ K içinde aynı; aşağıdaki tablo bulgunun kaydıdır.

| Durum | En büyük fark, üst yağ (K) | En büyük fark, sıcak nokta (K) | Sayfa θh max (°C) | Python θh max (°C) | Sayfa ömür kaybı (sa/gün) | Python ömür kaybı (sa/gün) | Fark (%) |
|---|---|---|---|---|---|---|---|
| 1000 kVA, konut, tepe %105, ortam 25 °C | 3,07 | 3,07 | 90,85 | 93,03 | 1,262 | 1,516 | +20,1 |
| 6300 kVA, GES, tepe %140, ortam 35 °C, iyileştirilmiş kâğıt | 2,06 | 2,06 | 158,46 | 156,86 | 210,671 | 185,436 | −12,0 |

## Bulgular

### Bulgu 1: Sayfa, ortamdaki değişimi üst yağa gecikmesiz geçiriyordu (düzeltildi)

IEC 60076-7'de ortam sıcaklığı üst yağ denkleminin içindedir:

$$D\theta_o = \frac{Dt}{k_{11}\tau_o}\left[\left(\frac{1 + K^2R}{1 + R}\right)^x \Delta\theta_{or} - (\theta_o - \theta_a)\right]$$

Yani üst yağ, havadaki değişimi $k_{11}\tau_o$ (dağıtım trafosunda 3 saat) gecikmeyle izler. Sayfa ise
yağın ortamdan artışını ayrı hesaplıyor ve ortamı sonradan ekliyor (`o.push(a+o)`): havadaki değişim
yağa anında geçiyor.

- **Konut profili:** sayfa sıcak noktayı 2,2 °C düşük, ömür kaybını %20 az buluyor. Hava 15:00'te en
  sıcak, sıcak nokta 20:30'da en yüksek. Akşam hava soğurken sayfada yağ da hemen soğuyor; standart
  modelde ise yağ öğleden sonranın ısısını akşam tepesine taşıyor.
- **GES profili:** sayfa sıcak noktayı 1,6 °C yüksek, ömür kaybını %12 fazla buluyor. Yük 12:30'da,
  sıcak nokta 13:15'te en yüksek. Bu saatlerde hava hâlâ ısınıyor; sayfa bu yükselişi yağa anında
  geçiriyor, standart modelde ise yağ havanın birkaç saat gerisinden geliyor.
- **Sabit ortamda** iki yaklaşım aynı; fark yalnızca ortam değiştiğinde ortaya çıkıyor.

Python modeli standarda uyuyor. Sayfadaki `simulate()` da standart biçime getirildi: üst yağ artık
mutlak sıcaklık olarak hesaplanıyor ve ortam denklemin içinde. `tests/test_page_parity.py` bütün
durumları birebir karşılaştırıyor.

**Açık kalan:** kuru tipteki `simDry()` aynı yapıda; sargı artışını ortamdan bağımsız hesaplayıp ortamı
sonradan ekliyor. Kuru tipin Python modeli ve doğrulaması yazılınca birlikte düzeltilecek.

### Bulgu 2: Benzeticinin sonucu rapor aralığına bağlı değil

İlk yazımda benzetici, rapor aralığı boyunca (10 dk) yükü ve havayı sabit tutuyordu. Bu yüzden
10 dakikalık ve 1 dakikalık koşular 0,88 K ayrılıyordu. Benzetici artık kendi saatini tutuyor ve yükü
her 1 dakikalık alt adımda yeniden hesaplıyor; iki koşu 10⁻⁹ K içinde aynı (`tests/test_plant.py`).

## Henüz doğrulanmayanlar

- **IEC 60076-7 örnek hesabı.** Standardın ekinde, zamana bağlı bir yük için sıcak nokta sonuçları
  tablo hâlinde verilir. Standart metni ücretli olduğu için bu depoda yok; sayılar elde edilince
  bir test olarak eklenecek. O zamana kadar bağıntıların doğruluğu, analitik çözüm ve yazımın
  standartla satır satır karşılaştırılmasına dayanıyor.
- **Gerçek ölçüm.** Model hiçbir gerçek trafonun ölçümüyle karşılaştırılmadı. Δθor ve Hgr varsayım.
- **Kuru tip** Python modelinde yok.
- **Katsayı tablosu** (x, y, k11, k21, k22, τo, τw) standardın önerdiği değerlerden yazıldı; standart
  metniyle yeniden karşılaştırılmalı.
