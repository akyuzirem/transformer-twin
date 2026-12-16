# Doğrulama 2: benzetici ("gerçek dünya")

> **Kapsam:** `plants/trf/model.py`, `sensors.py`, `faults.py`, `demo.py` ve `plants/core` içindeki
> gürültü ve senaryolar. **Sayılar:** `uv run python -m scripts.validate_simulator` çıktısıdır.

## Neden ayrı bir "gerçek dünya"?

İkiz, kendi modeliyle üretilmiş veriyle sınanırsa her zaman mükemmel görünür; hiçbir şey kanıtlanmaz.
Bu yüzden benzetici, ikizin **bilmediği** bir trafoyu oynar. İkiz yalnızca bir sahanın gerçekten
ölçebildiğini görür; gerisini kestirmek zorundadır.

## Gerçek dünya ile ikizin farkları

| Fark | Benzeticideki karşılığı | Değer | Dayanak |
|---|---|---|---|
| Isıl parametreler anma değerinden sapar | Δθor, Hgr, τo, τw tohumla çekilir | ±%10, ±%15, ±%20, ±%25 (düzgün) | Varsayım. Δθor ve Hgr'nin gerçeği ısınma deneyinden gelir |
| Gerçek kayıplar beyan edilen azami değerin altında | P0 ve Pk tohumla çekilir | Beyanın %85–100'ü ve %90–100'ü | Varsayım. Ecodesign değerleri üst sınırdır |
| Yük kaybı sargı sıcaklığıyla artar | K²R terimi (T + θw)/(T + 75) katı | Bakır T = 235, alüminyum 225 | IEC 60076-1: kayıpların 75 °C referansı ve direnç düzeltmesi |
| Yük profil etrafında dalgalanır | Bağıl AR(1) | σ = %4, 10 dk'da ilinti 0,9 | Varsayım |
| Hava günlük biçimden sapar | AR(1) | σ = 1,5 K, 10 dk'da ilinti 0,98 | Varsayım |
| Sıcaklık sensörü (PT100) | Bant içindeki yeri sabit, gürültü, çözünürlük | B sınıfı ±(0,3 + 0,005·\|t\|) °C; gürültü 0,1 K; 0,1 °C | IEC 60751 toleransları; gürültü ve çözünürlük varsayım (araştırma 1) |
| Akım ölçümü | Oran hatası, gürültü, çözünürlük | ±%0,5; %0,2; 1 A | 0,5 sınıfı varsayıldı (araştırma 1, IEC 61869-2) |

Sabit hata, sensörün tolerans bandındaki yeri olarak modellenir: −1 ile 1 arasında bir sayı.
Bant sınırı yaklaşık üç standart sapma sayılır. Böylece aynı sensör her sıcaklıkta bandın aynı oranında
şaşar.

**Standart modelde olmayan fizik.** IEC 60076-7 modeli yük kaybını sabit kabul eder. Gerçekte sargı
direnci sıcaklıkla artar, yük kaybı da onunla birlikte artar. Benzetici bunu, K akımını K·√c akımına
eşdeğer sayarak hem yağ hem sargı terimine uygular. Ortalama sargı sıcaklığı θw için üst yağ ile sıcak
noktanın ortalaması alınır; bu bir yaklaşıklamadır. Girdap ve kaçak kayıplarının sıcaklıkla azalması
modelde yok.

## Telemetri ve cevap anahtarı

| Telemetri (SWAPP'a gider) | Cevap anahtarı (`Run.truth` ve `Run.labels`, gitmez) |
|---|---|
| `ambient-1/air_temperature` | Gerçek yük faktörü ve gerçek hava |
| `transformer-1/load_current` | Gerçek üst yağ ve **sıcak nokta** |
| `transformer-1/top_oil_temperature` | Gerçek yaşlanma hızı, soğutma çarpanı |
| | Arıza ve senaryo etiketleri |

İlk sürümde sıcak nokta ve yaşlanma telemetride "hesaplanan" sinyal olarak vardı. Dağıtım trafolarında
sıcak nokta ölçülmez; bu iki sinyal artık telemetride yok. Gerçek değerleri yalnızca değerlendirme için
tutuluyor. İkiz bunları kestirince kendi tahmini olarak yayınlayacak.

## Arızalar ve senaryolar

| Tür | Etki | Nerede |
|---|---|---|
| `cooling_degradation` | Isıl direnç artar: Δθor ve τo aynı oranda büyür | Fizik (`faults.py`) |
| `overload` | Yük bir süre katlanır (işletme olayı) | Fizik |
| `sensor_drift` | Okuma doğrusal kayar | Ölçüm (`plants/core`) |
| `sensor_stuck` | Okuma donar, kalite "good" kalır | Ölçüm |
| `data_gap` | Ölçüm gelmez; fizik ilerlemeye devam eder | Ölçüm |
| `equipment_degradation` | Fiziği yazılmamış bir arızanın ölçümdeki izi | Ölçüm |

Ölçüm senaryoları, alanları ve etiketleri SWAPP'ınkilerle aynı. Bunu
`tests/test_swapp_contract.py` SWAPP'ın kendi koduyla karşılaştırarak denetliyor.

Gösterim senaryosu (`demo.py`, 12 gün) şunları içeriyor:
- akşam tepesinde 3 saatlik %135 yük,
- 2 günde gelişen %10'luk soğutma bozulması,
- 6 saat donan üst yağ sensörü,
- 2 saatlik veri kesintisi,
- günde 1 K kayan sensör.

## Denetimler

| Denetim | Sonuç |
|---|---|
| İdeal benzetici (`realism=None`), doğrulanmış günlük döngüye oturuyor | 0,01 K içinde |
| Sonuç rapor aralığına bağlı değil (ideal) | 10⁻⁹ K içinde |
| Aynı tohum aynı dünyayı, farklı tohum farklı dünyayı veriyor | Evet |
| Gerçek parametreler tanımlı bant içinde; katsayılar (x, y, k) değişmiyor | 20 tohumda evet |
| PT100 toleransları IEC 60751 ile aynı, sabit hata bant içinde | 500 sensörde evet |
| AR(1): standart sapma ve ilinti; ilinti adım sayısına değil zamana bağlı | %5 ve 0,03 içinde |
| Ölçüm hatası: ortalaması sabit hata, sapması gürültü ve yuvarlamanın bileşkesi | %8 içinde |
| Soğutma arızası: dengede üst yağ (çarpan − 1)·Δθou kadar artıyor | 0,05 K içinde |
| Soğutma arızası yağı yavaşlatıyor: yeni zaman sabiti çarpan·τ | %2 içinde |
| Sargı direnci, sıcakken kayıpları artırıyor | Evet |
| SWAPP sözleşmesi: AR(1) aynı diziyi, senaryolar aynı sonucu ve etiketi veriyor | Evet |

## Sonuçlar

### Kalibre edilmemiş ikizin hatası

Kalibre edilmemiş ikiz anma parametreleriyle çalışır; ölçülen akım ve havayla üst yağı ve sıcak noktayı
tahmin eder. Her tohum, aynı tipte ama farklı bir trafodur. Süre 30 gün, ilk 2 gün atlandı.

| Tohum | Δθor gerçek/anma | Hgr gerçek/anma | R gerçek/anma | Üst yağ farkı ort. (K) | std (K) | en büyük (K) | Sıcak nokta hatası ort. (K) | en büyük (K) |
|---|---|---|---|---|---|---|---|---|
| 0 | 0,984 | 0,928 | 0,999 | −1,56 | 0,54 | 2,75 | −2,64 | 5,26 |
| 1 | 1,053 | 0,927 | 1,132 | +0,16 | 0,88 | 3,03 | −0,78 | 3,18 |
| 2 | 0,911 | 0,875 | 1,001 | −3,42 | 1,26 | 6,84 | −5,12 | 10,96 |
| 3 | 0,974 | 1,031 | 1,078 | −1,80 | 0,70 | 3,37 | −1,85 | 3,39 |
| 4 | 0,979 | 0,896 | 1,028 | −1,44 | 0,90 | 3,11 | −2,88 | 4,91 |
| 5 | 1,059 | 1,133 | 1,033 | +0,89 | 1,02 | 3,29 | +2,00 | 6,34 |
| 6 | 0,997 | 0,928 | 1,014 | −0,68 | 1,24 | 3,55 | −2,10 | 4,21 |
| 7 | 1,030 | 0,872 | 1,018 | −0,08 | 0,70 | 1,93 | −1,85 | 4,92 |
| 8 | 0,925 | 1,061 | 1,127 | −3,12 | 0,57 | 4,38 | −3,02 | 4,56 |
| 9 | 0,928 | 1,110 | 1,019 | −2,73 | 0,77 | 4,45 | −2,02 | 4,35 |

### Soğutma arızasının izi (gösterim senaryosu, tohum 1)

| Dönem | Üst yağ farkı ort. (K) | std (K) |
|---|---|---|
| Arızasız (2.–3. gün) | +0,26 | 0,84 |
| Arıza tam etkide (5.–7. gün) | +3,15 | 1,41 |

Kayma +2,89 K; arızasız dönemin standart sapmasının 3,4 katı. Aşırı yükten sonraki 6 saat iki dönemin
dışında tutuldu.

### Arızasız artığın kaynakları (tohum 1, 3 gün, 2. gün akşamı 3 saat %135 yük)

İkiz iki ayrı yoldan beslenerek denendi: anma parametreleriyle ve benzeticinin gerçek parametreleriyle.
Benzeticinin sargı direnci etkisi de açılıp kapatıldı (`Realism.resistance_correction`).

| İkizin parametreleri | Sargı direnci etkisi | Artık ort. (K) | std (K) | Aşırı yükte en büyük (K) |
|---|---|---|---|---|
| gerçek | yok | −0,20 | 0,47 | −2,24 |
| gerçek | var | −0,66 | 1,21 | +4,26 |
| anma | yok | +1,06 | 0,72 | +4,12 |
| anma | var | +0,61 | 1,61 | +7,32 |

## Bulgular

### Bulgu 1: Kalibrasyon olmadan ikiz hedef doğruluğu tutturamıyor

Üst yağdaki ortalama sapma tohuma göre −3,4 ile +0,9 K arasında değişiyor. Hedef ±2 K idi. Sapma en çok
Δθor'un gerçek değeriyle birlikte değişiyor: Δθor anmanın %91'i olan tohum 2'de −3,4 K, %106'sı olan
tohum 5'te +0,9 K.

Ortalamanın çoğu tohumda eksi olmasının iki nedeni var:
- Normal yükte sargı 75 °C'nin altında kalıyor; bu yüzden gerçek yük kaybı beyan edilenden az.
- Sensörün sabit hatası da sapmaya ekleniyor.

Sıcak noktadaki en büyük hata 11 K. Hedef ±5 K idi.

### Bulgu 2: Sıcak nokta parametreleri üst yağ ölçümünden öğrenilemiyor (gözlenebilirlik)

IEC 60076-7 modelinde üst yağ denklemi sıcak nokta terimlerine bağlı değil. Hgr, y ve τw değişince
üst yağ değişmez. Deneme: Hgr %30 artınca sıcak nokta 7,4 K yükseliyor.
- İdeal benzeticide üst yağ hiç değişmiyor.
- Gerçekçi benzeticide yalnızca 0,3 K değişiyor; bu sargı direnci üzerinden gelen zayıf bir bağ ve
  sensör hatasıyla aynı mertebede.

**Sonuç (5. adım için):** üst yağ ve akım ölçümüyle Δθor, R, τo ve x kalibre edilebilir. Sıcak nokta
parametreleri edilemez. Bunlar ya fabrika ısınma deneyi raporundan alınmalı ya da fiber optik ölçümle
belirlenmeli. İkisi de yoksa sıcak nokta bir belirsizlik aralığıyla verilmeli. Kalibrasyonun bu ayrımı
açıkça göstermesi gerekiyor.

### Bulgu 3: Arıza izi, kalibre edilmemiş ikizin kendi hatası kadar büyük

Soğutma arızasının izi 2,9 K. Kalibre edilmemiş ikizin trafodan trafoya değişen ortalama hatası ise
−3,4 ile +0,9 K arasında. Bu yüzden sabit bir eşik, kalibrasyon yapılmadan arızayı parametre hatasından
ayıramaz.

İki şey gerekiyor:
1. Kalibrasyon sağlıklı bir dönemde yapılmalı.
2. Yavaş gelişen bir arıza, sürekli yeniden yapılan bir kalibrasyonun içinde emilip kaybolmamalı.

Bu iki nokta 5. ve 6. adımın tasarım koşulu.

### Bulgu 4: Arızasız artığın da yapısı var; bir kısmını kalibrasyon gideremez

Arıza yokken de artık her akşam tepesinde yükseliyor, aşırı yükte 7 K'e çıkıyor. İlk tahminim bunun
yalnızca sargı direncinden geldiğiydi. Etkiler tek tek açılıp kapatılınca üç kaynak ortaya çıktı:

1. **Parametre farkı.** Anma ile gerçek parametreler farklı olunca artık yükle birlikte değişiyor
   (std 0,72 K, aşırı yükte +4,1 K). Kalibrasyon bunu giderebilir.
2. **Sargı direncinin sıcaklıkla artması.** Bu, standart modelde olmayan bir fizik. İkiz gerçek
   parametreleri bilse bile artık büyüyor (std 0,47'den 1,21 K'e, aşırı yükte +4,3 K). Sabit parametreleri
   ayarlamak bunu gideremez.
3. **Örnekleme.** İkiz akımı 10 dakikada bir görüyor ve arada sabit tutuyor. Her şeyi bilen ikizde bile
   ani yük basamağında 2,2 K'lik geçici fark kalıyor.

**Sonuç (5. adım için):**
- İkizin modeline yük kaybının sıcaklıkla değişimi eklenmeli. Bu bilinen bir fizik; IEC 60076-1'deki
  direnç düzeltmesi.
- Akım, 10 dakikalık ortalama olarak alınmalı ya da daha sık örneklenmeli.
- Artığa bakan bir tespit kuralı ya da ML modeli, yükle değişen bu yapıyı arıza sanmamalı.
  Aynı zamanda yük, artığı açıklayan girdilerden biri olmalı.

## Açık kalanlar

- **Sensör değerleri:** sıcaklık gürültüsü ve çözünürlüğü, akım ölçümünün sınıfı ve düşük akımdaki
  davranışı. Araştırma 1 sonuçlanınca güncellenecek.
- **Arızaların başka izleri:** fan arızası (ONAF), yağ seviyesinin düşmesi, güneş altında kalan ortam
  sensörü. Araştırma 2 sonuçlanınca eklenecek.
- **Yük ve hava dalgalanmalarının değerleri** gerçek ölçüme karşı sınanmadı.
- **Kuru tip** benzeticisi yok.
