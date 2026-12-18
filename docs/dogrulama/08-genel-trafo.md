# Doğrulama 8: Aynı ikiz, farklı trafolar

> **Kapsam:** ikizin tek bir trafoya göre değil, her dağıtım trafosuna uyup uymadığı. Trafo yalnızca
> etiketiyle tanıtılır: güç ve AG gerilimi; kayıplar standart tablodan (`Rating.standard`). İkizin
> hiçbir ayarına dokunulmadı.
> **Sayılar:** `uv run python -m scripts.validate_general --tohum 3` çıktısıdır (288 deneme, 4 çekirdekte
> 12 dakika) ve yük seviyesi için `--boy 1000 --tepe 0.4 1.3` (144 deneme, 7 dakika). 3 tohumluk hızlı
> taramadır; 10 tohumluk tam tablo çok çekirdekli bir makinede koşacak.

## Neden?

Şimdiye kadarki raporların hepsi tek bir trafoda koştu: 1000 kVA, ONAN, konut yükü. SWAPP'ta ikiz bir
tesise değil, trafo ekipmanına bağlanacak: hangi santraldeyse oradaki trafoya, o trafonun boyu ve yükü
neyse onunla. Bu yüzden ikizin, ayarına dokunmadan, farklı trafolarda da çalıştığını göstermek gerekiyor.

## Nasıl denendi?

- **Boy:** 400, 1000, 2500 ve 3150 kVA. Standart, 2500 kVA'ya kadar dağıtım trafosu, üstünü orta güç
  trafosu katsayılarıyla verir; 3150 kVA bu ikinci grubu dener.
- **Yük biçimi:** konut (akşam tepesi), sanayi (vardiya), güneş (öğlen tepesi, gece sıfıra yakın) ve
  düz yük (hep aynı).
- **Mevsim:** yaz (ortalama 25 °C) ve kış (2 °C).
- **Yük seviyesi:** günün tepesi anma yükünün 1 katı; 1000 kVA'da ayrıca 0,4 (az yüklü) ve 1,3 (aşırı
  yüklü).
- **Her trafoda üç durum:** sağlıklı; 11. günden itibaren soğutma 2 günde %10 bozuluyor; üst yağ sensörü
  günde 0,5 K aşağı kayıyor. İkiz 2.–10. günlerde ayarlanır, 10.–17. günleri izler.

## Sonuç

**Hiçbir trafoda boşuna alarm yok; her arıza yakalandı ve doğru adlandırıldı.** 432 denemenin hepsi
koştu, hiçbiri hata vermedi.

| | Boy, yük biçimi, mevsim (32 trafo) | Yük seviyesi 0,4 ve 1,3 pu (16 trafo) |
|---|---|---|
| Sağlıklıda alarm | 0/96 | 0/48 |
| Soğutma %10: tespit | 96/96, 7–16 saatte | 48/48, 7–17 saatte |
| Soğutma: 5 gün sonra karar "soğutma" | 96/96 | 48/48 |
| Sensör kayması: 5 gün sonra karar "sensör" | 96/96 | 48/48 |
| Arızadan önce alarm | 0 | 0 |
| Sıcak nokta %90 aralığının gerçeği kapsaması | %97–100 | %98–100 |

Ayrıntılı tablolar aşağıda. Öne çıkanlar:

1. **Boy sonucu pek değiştirmiyor.** 400, 1000 ve 2500 kVA neredeyse aynı sayıları veriyor. Bunun
   sebebi, standardın bu boylar için aynı ısıl katsayıları önermesi; boyların farkı yalnızca kayıp
   oranında (R). 3150 kVA, orta güç katsayılarıyla biraz farklı ama aynı derecede iyi. Bu bir sınırdır:
   gerçekte aynı boydaki iki trafo bile farklı tasarlanmış olabilir. Benzetici bunu yalnızca gerçek
   parametreleri anma değerinden %10–25 saptırarak temsil ediyor (2. rapor).
2. **Yük biçimi asıl farkı yaratıyor.** Sıcak nokta hatası konut ve güneşte 0,5–1 K, sanayide 1,4–1,8 K,
   düz yükte 2–2,3 K. Sıcak noktayı üst yağdan ayıran parametreler (Hgr, τw) ancak yük değişince
   görünür. Düz yükte yük hiç değişmediği için ikiz bunları öğrenemiyor; ama bunu biliyor: aralığı
   genişletiyor ve gerçeği yine %100 kapsıyor. Yani uydurmuyor, "emin değilim" diyor.
3. **Aşırı yük, öğrenilemeyeni büyütüyor.** 1,3 pu'da sıcak nokta hatası düz yükte 3,4–3,6 K, sanayide
   2,3–2,5 K. Sıcak nokta artışı yükle hızla büyüdüğü için öğrenilemeyen parametrenin etkisi de büyüyor.
   Kapsama yine %98–100. Az yüklü trafoda (0,4 pu) hata 0,1–0,3 K'e iniyor; tespit 14–17 saate uzuyor,
   çünkü aynı ısıl direnç artışı düşük yükte sıcaklığa daha az yansıyor.
4. **Güneş yükü sorunsuz.** Gece yükün sıfıra yakın olması ikizin işini bozmuyor; sabah ve akşamki hızlı
   değişim öğrenmeye yardım ediyor.

## Bulunan ve düzeltilen hatalar

**Sensör kayması "soğutma" sanılabiliyordu.** SWAPP için GES istasyon trafosu kaydı hazırlanırken, düşük
okumaya kayan bir sensör iki trafoda birkaç saat "soğutma bozuluyor" kararı aldı. Bunun nedeni, düşük
okuyan sensörün "soğutma daha iyi" (c < 1) diye de açıklanabilmesiydi. Karar yalnız soğutma açıklaması
kazandığı için veriliyordu; c'nin yönüne bakılmıyordu. Artık "soğutma bozuluyor" demek için ısıl direncin
gerçekten artmış olması da gerekiyor; yoksa karar "belirsiz" kalıyor (`twin/trf/monitor.py`). Düzeltmeden
sonra iki tarama yeniden koşuldu ve tablolar birebir aynı çıktı: bu matriste hiçbir doğru tespit
kaybolmadı.

**Gece yükü eksiye inebiliyordu.** Güneş yükünde, gece saatlerinde ikizin Kalman filtresi uyarı verdi: veri aralıkları günlük biçimle
doldurulurken yük sıfırın altına inebiliyordu. Eksi yükün kesirli üssü tanımsızdır (`NaN`). Akım eksi
olamayacağı için yük artık sıfırda kesiliyor (`twin/trf/kalman.py`). Düzeltmeden önce ve sonra tablodaki
sayılar aynı çıktı; hata sonuçlara sızmamıştı ama bir gün sızabilirdi.

## Sınırlar

- **Hepsi sentetik.** Benzetici ve ikiz aynı model ailesinden (IEC 60076-7) geliyor. Benzeticinin
  ikizden farkları 2. rapordaki tablodadır: sapmış parametreler, direncin sıcaklıkla değişmesi, kaçak
  kayıp, sensör hataları. Bu rapor, ikizin bu farklar altında farklı trafolarda da sağlam kaldığını
  gösteriyor; gerçek bir trafoda çalıştığını göstermiyor. Onun için gerçek veri gerekir.
- **Denenmeyenler:** fanlı soğutma (ONAF: fanlar sıcaklığa göre açılıp kapanır), rüzgâr santrali gibi
  düzensiz yük, kapalı köşkte çalışan trafo, 3150 kVA'nın üstü.
- **3 tohum.** Tablolar hızlı taramadır; oranlar 10 tohumla daha güvenilir olur.

## Tablolar

Sütunlar: sağlıklı trafoda izlenen 7 günde alarm; üst yağ kestiriminin hatası (RMS); sıcak nokta
medyanının ortalama mutlak hatası; %90 aralığın gerçeği kapsadığı zaman oranı; soğutma arızasının
tespiti ve medyan gecikmesi; 5 gün sonraki karar.

| Trafo | Yük | Tepe (pu) | Mevsim | Sağlıklıda alarm | Üst yağ hatası (K, RMS) | Sıcak nokta hatası (K) | %90 aralık kapsama | Soğutma %10: tespit, gecikme (sa) | +5 gün soğutma | Sensör −0,5 K/gün: +5 gün sensör | Hata |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 400 kVA | Konut | 1 | Kış | 0/3 | 0.15 | 0.70 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 400 kVA | Konut | 1 | Yaz | 0/3 | 0.15 | 0.74 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 400 kVA | Sanayi | 1 | Kış | 0/3 | 0.33 | 1.39 | %98 | 3/3, 16 | 3/3 | 3/3 |  |
| 400 kVA | Sanayi | 1 | Yaz | 0/3 | 0.34 | 1.46 | %98 | 3/3, 16 | 3/3 | 3/3 |  |
| 400 kVA | Güneş | 1 | Kış | 0/3 | 0.21 | 0.52 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 400 kVA | Güneş | 1 | Yaz | 0/3 | 0.22 | 0.56 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 400 kVA | Düz | 1 | Kış | 0/3 | 0.14 | 1.96 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 400 kVA | Düz | 1 | Yaz | 0/3 | 0.14 | 2.07 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 1000 kVA | Konut | 1 | Kış | 0/3 | 0.14 | 0.70 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 1000 kVA | Konut | 1 | Yaz | 0/3 | 0.15 | 0.74 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 1000 kVA | Sanayi | 1 | Kış | 0/3 | 0.32 | 1.39 | %98 | 3/3, 16 | 3/3 | 3/3 |  |
| 1000 kVA | Sanayi | 1 | Yaz | 0/3 | 0.34 | 1.46 | %98 | 3/3, 16 | 3/3 | 3/3 |  |
| 1000 kVA | Güneş | 1 | Kış | 0/3 | 0.20 | 0.52 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 1000 kVA | Güneş | 1 | Yaz | 0/3 | 0.21 | 0.56 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 1000 kVA | Düz | 1 | Kış | 0/3 | 0.14 | 1.97 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 1000 kVA | Düz | 1 | Yaz | 0/3 | 0.14 | 2.07 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 2500 kVA | Konut | 1 | Kış | 0/3 | 0.14 | 0.70 | %100 | 3/3, 12 | 3/3 | 3/3 |  |
| 2500 kVA | Konut | 1 | Yaz | 0/3 | 0.15 | 0.74 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 2500 kVA | Sanayi | 1 | Kış | 0/3 | 0.32 | 1.39 | %98 | 3/3, 16 | 3/3 | 3/3 |  |
| 2500 kVA | Sanayi | 1 | Yaz | 0/3 | 0.34 | 1.46 | %98 | 3/3, 16 | 3/3 | 3/3 |  |
| 2500 kVA | Güneş | 1 | Kış | 0/3 | 0.19 | 0.52 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 2500 kVA | Güneş | 1 | Yaz | 0/3 | 0.20 | 0.56 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 2500 kVA | Düz | 1 | Kış | 0/3 | 0.14 | 1.96 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 2500 kVA | Düz | 1 | Yaz | 0/3 | 0.14 | 2.07 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 3150 kVA | Konut | 1 | Kış | 0/3 | 0.16 | 0.93 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 3150 kVA | Konut | 1 | Yaz | 0/3 | 0.16 | 0.96 | %100 | 3/3, 11 | 3/3 | 3/3 |  |
| 3150 kVA | Sanayi | 1 | Kış | 0/3 | 0.38 | 1.73 | %97 | 3/3, 16 | 3/3 | 3/3 |  |
| 3150 kVA | Sanayi | 1 | Yaz | 0/3 | 0.40 | 1.82 | %97 | 3/3, 16 | 3/3 | 3/3 |  |
| 3150 kVA | Güneş | 1 | Kış | 0/3 | 0.23 | 0.69 | %100 | 3/3, 9 | 3/3 | 3/3 |  |
| 3150 kVA | Güneş | 1 | Yaz | 0/3 | 0.24 | 0.74 | %100 | 3/3, 9 | 3/3 | 3/3 |  |
| 3150 kVA | Düz | 1 | Kış | 0/3 | 0.15 | 2.22 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 3150 kVA | Düz | 1 | Yaz | 0/3 | 0.15 | 2.33 | %100 | 3/3, 7 | 3/3 | 3/3 |  |

### Yük seviyesi (1000 kVA)

| Trafo | Yük | Tepe (pu) | Mevsim | Sağlıklıda alarm | Üst yağ hatası (K, RMS) | Sıcak nokta hatası (K) | %90 aralık kapsama | Soğutma %10: tespit, gecikme (sa) | +5 gün soğutma | Sensör −0,5 K/gün: +5 gün sensör | Hata |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1000 kVA | Konut | 0.4 | Kış | 0/3 | 0.12 | 0.10 | %100 | 3/3, 17 | 3/3 | 3/3 |  |
| 1000 kVA | Konut | 0.4 | Yaz | 0/3 | 0.12 | 0.11 | %100 | 3/3, 15 | 3/3 | 3/3 |  |
| 1000 kVA | Konut | 1.3 | Kış | 0/3 | 0.15 | 1.17 | %100 | 3/3, 10 | 3/3 | 3/3 |  |
| 1000 kVA | Konut | 1.3 | Yaz | 0/3 | 0.16 | 1.23 | %100 | 3/3, 10 | 3/3 | 3/3 |  |
| 1000 kVA | Sanayi | 0.4 | Kış | 0/3 | 0.14 | 0.25 | %98 | 3/3, 17 | 3/3 | 3/3 |  |
| 1000 kVA | Sanayi | 0.4 | Yaz | 0/3 | 0.15 | 0.26 | %98 | 3/3, 14 | 3/3 | 3/3 |  |
| 1000 kVA | Sanayi | 1.3 | Kış | 0/3 | 0.47 | 2.34 | %98 | 3/3, 17 | 3/3 | 3/3 |  |
| 1000 kVA | Sanayi | 1.3 | Yaz | 0/3 | 0.50 | 2.48 | %98 | 3/3, 17 | 3/3 | 3/3 |  |
| 1000 kVA | Güneş | 0.4 | Kış | 0/3 | 0.12 | 0.14 | %100 | 3/3, 14 | 3/3 | 3/3 |  |
| 1000 kVA | Güneş | 0.4 | Yaz | 0/3 | 0.13 | 0.16 | %100 | 3/3, 14 | 3/3 | 3/3 |  |
| 1000 kVA | Güneş | 1.3 | Kış | 0/3 | 0.22 | 0.83 | %100 | 3/3, 10 | 3/3 | 3/3 |  |
| 1000 kVA | Güneş | 1.3 | Yaz | 0/3 | 0.23 | 0.89 | %100 | 3/3, 10 | 3/3 | 3/3 |  |
| 1000 kVA | Düz | 0.4 | Kış | 0/3 | 0.11 | 0.33 | %100 | 3/3, 14 | 3/3 | 3/3 |  |
| 1000 kVA | Düz | 0.4 | Yaz | 0/3 | 0.11 | 0.34 | %100 | 3/3, 14 | 3/3 | 3/3 |  |
| 1000 kVA | Düz | 1.3 | Kış | 0/3 | 0.18 | 3.37 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
| 1000 kVA | Düz | 1.3 | Yaz | 0/3 | 0.18 | 3.58 | %100 | 3/3, 7 | 3/3 | 3/3 |  |
