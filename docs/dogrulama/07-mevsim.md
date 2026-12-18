# Doğrulama 7: Mevsim, olay tanımı ve dürüst kalibrasyon aralığı

> **Kapsam:** yük kaybının kaçak kayıp ayrımı (`twin/trf/model.py`, `loss_scale`), olay tanımı
> (`monitor.py`, `min_rise`, `min_bias`) ve kalibrasyon aralığının sistematik kaynakları (`calibrate.py`).
> **Sayılar:** `uv run python -m scripts.validate_season` çıktısıdır (10 tohum, ~35 dakika).

## Sorun

6c için başlangıç noktası, kışın yapılan bir kalibrasyondu: Δθor'un %90 güven aralığı ±0,02 K genişliğindeydi
ve gerçeği içermiyordu (57,22 [57,20; 57,24], gerçeği 57,90). 3. raporun 2. bulgusu da aynı şeyi yazda
gösteriyordu. Bunu incelerken daha önemli bir sorun çıktı: **yazın kalibre edilen ikiz kış verisine
bakınca 10 trafonun 10'unda alarm verdi.** Arıza yoktu; yalnızca hava 23 °C soğumuştu.

## Neden?

Benzeticideki model farkları tek tek kapatılarak bulundu (5 tohum, yaz kalibrasyonu, kış verisi):

| Benzetici | Δθor kestirimi / gerçek: yaz → kış | Yaz ikizinin kışın üst yağ artığı | Alarm |
|---|---|---|---|
| Tam (gerçek dünya varsayımları) | 0,999 → 1,013 | +0,37 K | 5/5 |
| Kaçak kayıp yok | 0,993 → 0,993 | −0,02 K | 0/5 |

Neden kaçak kayıplar. Yük kaybının bir kısmı (dağıtım trafolarında tipik olarak %5–15) sargı direncinden
değil, kaçak akı ve girdap akımlarından gelir. Isındıkça direnç kaybı artar, kaçak kayıp ise azalır
(IEC 60076-1'in 75 °C'ye düzeltmesi). İkiz bütün yük kaybını direnç kaybı sayıyordu. Bu yüzden
kayıpların sıcaklığa duyarlılığını abartıyor, kalibrasyon da bunu Δθor'u kaydırarak telafi ediyordu.
Telafi, kalibrasyonun yapıldığı mevsimde doğru, başka mevsimde 0,3–0,4 K yanlıştır. Kanıt eşiği ise
0,1 K'lik farkları bile ayırt edecek kadar duyarlı.

## Ne değişti?

1. **Kaçak kayıp ayrımı.** İkizin yük kaybı katsayısı artık
   c = (1 − a)·(T + θw)/(T + 75) + a·(T + 75)/(T + θw). Pay a, fabrika deney raporundan gelir:
   (ölçülen yük kaybı − I²R) / ölçülen yük kaybı. Rapor yoksa %10 alınır (`Monitor.fit(..., stray=...)`).
   Benzeticide pay trafoya göre %5–15 arasında çekiliyor; ikiz onu bilmiyor.
2. **Olay tanımı.** Kanıt eşiği yalnızca "fark var mı?" diye sorar. Bir değişiklik artık ancak pratikte
   önemliyse olay sayılır, %90 güvenle (kestirim − 1,645·std):
   - soğutma: anma yükünde üst yağ artışını en az **1 K** değiştirmeli (c ≥ ~1,018);
   - sensör: en az **0,3 K** kaymalı; bu, IEC 60751 B sınıfının en dar toleransıdır.
3. **Dürüst aralık.** Kalibrasyonun güven aralığına, veriyle daralmayan iki kaynak eklendi: sensörün
   föydeki sınıf bandı içindeki bilinmeyen sabit hatası ve kaçak kayıp payının belirsizliği (rapor yoksa
   %5–15'te düzgün). Etkileri doğrusal duyarlılıkla hesaplanıyor.

## Sonuçlar

### 1. Parametre aralıkları gerçeği kapsıyor mu? (10 tohum, 8 gün eğitim)

| Mevsim | Parametre | Yalnız gürültü: kapsama | yarı genişlik | Sistematik dahil: kapsama | yarı genişlik |
|---|---|---|---|---|---|
| Yaz | Δθor | 0/10 | ±%0,05 | **10/10** | ±%1,82 |
| Yaz | τo | 4/10 | ±%0,28 | **9/10** | ±%1,29 |
| Kış | Δθor | 0/10 | ±%0,06 | **9/10** | ±%1,71 |
| Kış | τo | 3/10 | ±%0,29 | **9/10** | ±%1,05 |

### 2. Yazın kalibre edilen ikiz kışın (sağlıklı, 10 gün, 10 tohum)

"Önce": kaçak kayıp ayrımı yok, olay tanımı yok. "Kaçak": yalnız kaçak kayıp ayrımı. "Kaçak + olay": ikisi.

| Tohum | Gerçek kaçak payı | Δθor yaz/kış kestirimi oranı: önce → kaçak | Üst yağ artığı ort. (K): önce → kaçak | Alarm: önce / kaçak / kaçak + olay | Kışın kalibre edilen ikiz: sıcak nokta %90 kapsama, önce → kaçak |
|---|---|---|---|---|---|
| 0 | %11,2 | 0,985 → 0,997 | +0,44 → +0,07 | var / var / yok | %100 → %100 |
| 1 | %9,5 | 0,988 → 1,001 | +0,34 → −0,05 | var / yok / yok | %100 → %100 |
| 2 | %12,2 | 0,985 → 0,998 | +0,40 → +0,05 | var / yok / yok | %100 → %100 |
| 3 | %11,4 | 0,985 → 0,998 | +0,42 → +0,05 | var / yok / yok | %100 → %100 |
| 4 | %7,1 | 0,992 → 1,004 | +0,25 → −0,14 | var / var / yok | %100 → %100 |
| 5 | %10,4 | 0,987 → 1,000 | +0,39 → −0,01 | var / yok / yok | %72 → %100 |
| 6 | %10,4 | 0,987 → 1,000 | +0,40 → +0,01 | var / yok / yok | %100 → %100 |
| 7 | %6,2 | 0,992 → 1,005 | +0,28 → −0,12 | var / var / yok | %100 → %100 |
| 8 | %5,9 | 0,995 → 1,008 | +0,13 → −0,23 | var / var / **var** | %100 → %100 |
| 9 | %12,3 | 0,985 → 0,998 | +0,41 → +0,06 | var / var / yok | %99 → %100 |

**Toplam alarm: önce 10, kaçak 5, kaçak + olay 1.**

### 3. Yaz: arızalar ve sağlıklı veri (10 tohum, olay 11. günde)

| Durum | İkiz | Olaydan önce alarm | Tespit | Tespit gecikmesi, medyan (saat) | +2 gün karar | +5 gün karar |
|---|---|---|---|---|---|---|
| Sağlıklı | önce | 0/10 | 1/10 | 114 | 10 / 0 / 0 / 0 | 9 / 0 / 1 / 0 |
| Sağlıklı | kaçak + olay | 0/10 | **0/10** | – | 10 / 0 / 0 / 0 | **10** / 0 / 0 / 0 |
| Soğutma %10 (2 günde) | önce | 0/10 | 10/10 | 10 | 0 / 0 / **10** / 0 | 0 / 0 / **10** / 0 |
| Soğutma %10 (2 günde) | kaçak + olay | 0/10 | 10/10 | 11 | 0 / 0 / **10** / 0 | 0 / 0 / **10** / 0 |
| Soğutma %5 (2 günde) | önce | 0/10 | 10/10 | 16 | 0 / 5 / **5** / 0 | 0 / 1 / **9** / 0 |
| Soğutma %5 (2 günde) | kaçak + olay | 0/10 | 10/10 | 17 | 0 / 0 / **10** / 0 | 0 / 0 / **10** / 0 |
| Sensör kayması +0,5 K/gün | önce | 0/10 | 10/10 | 16 | 0 / 1 / 0 / **9** | 0 / 0 / 0 / **10** |
| Sensör kayması +0,5 K/gün | kaçak + olay | 0/10 | 10/10 | 17 | 0 / 1 / 4 / **5** | 0 / 0 / 1 / **9** |
| Sensör kayması −0,5 K/gün | önce | 0/10 | 10/10 | 19 | 0 / 2 / 4 / **4** | 0 / 0 / 0 / **10** |
| Sensör kayması −0,5 K/gün | kaçak + olay | 0/10 | 10/10 | 16 | 0 / 1 / 0 / **9** | 0 / 0 / 0 / **10** |

Karar sayıları: yok / belirsiz / soğutma / sensör. Doğru açıklama kalın. Yalnız "kaçak" satırları
`validate_season` çıktısında; tespit gecikmesi dışında "kaçak + olay" ile aynı.

## Bulgular

### Bulgu 1: Mevsim değişince yanlış alarm 10/10'dan 1/10'a indi

Kaçak kayıp ayrımı tek başına alarmları yarıya indirdi (10 → 5) ve yaz/kış Δθor farkını %0,5–1,5'ten
%0–0,8'e düşürdü. Kalan alarmlar 0,05–0,23 K'lik farklardan geliyordu: ikizin %10 varsayımı ile trafonun
gerçek payı arasındaki fark (tohum 4, 7, 8: %6–7) ve sensör toleransının sıcaklıkla değişmesi. Olay tanımı
bunları eledi. Kalan tek alarm (tohum 8) payı %5,9 olan, yani bandın kenarındaki trafo: kış artığı
−0,23 K, akşam tepesinde sensör filtresinin b'si −0,4 K'e çıkıyor. Deney raporundan gerçek pay
girilirse bu fark da kalkar.

### Bulgu 2: Parametre aralıkları artık dürüst

Yalnız gürültüden gelen aralık Δθor için ±%0,05'ti ve 10 trafonun hiçbirinde gerçeği içermiyordu.
Sistematik kaynaklar eklenince aralık ±%1–2 oldu ve 40 kestirimin 37'sinde gerçeği içeriyor (%90 hedef).
Aralığın genişliğini çoğunlukla sensör belirler: B sınıfı bir PT100'ün 60 °C'deki ±0,6 K bandı,
Δθor'a yaklaşık %1 karışır. Sensörün sabit hatası üst yağ ölçümünden ayrılamaz; daraltmak için daha iyi
sınıf (A) ya da yerinde bir referans ölçüm gerekir.

Δθor kestirimi artık yazda ve kışta aynı, gerçeğin %1,7 yakınında; önce kış kalibrasyonu %2,9'a kadar sapıyordu.

### Bulgu 3: Soğutma kararı güçlendi, sağlıklı yanlış alarm kalktı

%5'lik soğutma bozulmasında 2. gündeki doğru karar 5/10'dan 10/10'a çıktı. 4–6. raporlarda bilinen tek
sağlıklı yanlış alarm (tohum 5, olaydan 4,7 gün sonra "soğutma") kayboldu. 5. raporda neden olarak eğitim
penceresi tahmin edilmişti; asıl neden modelin kayıp yapısıydı.

### Bulgu 4: Yukarı kayan sensörde 2. gün kararı zayıfladı; yanlışlar artık güvenli tarafta

Bedeli burada. +0,5 K/gün kaymada 2. gün kararı 9/10 sensörden 5/10 sensöre indi; 4'ü bu sürede
"soğutma". 5. günde 9/10 sensör. Aşağı kaymada ise tersine iyileşti: 4/10'dan 9/10'a.

Eski modelin kayıp yapısı, sıcaklığa duyarlılığı abartarak soğutma açıklamasını yukarı kaymalarda
cezalandırıyor, aşağı kaymalarda kayırıyordu. Yeni model iki yöne daha eşit davranıyor: 2. günde
doğru sensör kararı toplam 13/20'den 14/20'ye çıktı. Kalan yanlışların hepsi yukarı kaymada: sensör
yüksek okurken "soğutma" denmesi sıcak noktayı yüksek gösterir, yani güvenli taraftadır (6. rapor).
Sahada önce radyatörlere bakılır; sensör ertesi günlerde ortaya çıkar.

`tests/test_monitor.py` sensör testi bu yüzden aşağı kaymaya çevrildi (10/10); yukarı kaymadaki bu
sınır burada ölçülüyor.

### Bulgu 5: Olay tanımının bedeli birkaç saat

Tespit gecikmesi 1–3 saat uzadı (soğutma %10: 10 → 11 sa; sensör: 13–14 → 16–17 sa). Karar sayıları
değişmedi.

### 5. ve 6. raporlar yeni modelle

İki doğrulama yeniden çalıştırıldı; sonuçlar korunuyor, bazıları iyileşti:
- **Donan sensör (5. rapor):** donma senaryolarında ilk karar 10/10 "değişiklik yok" (önce 9/10); donma
  sırasında sıcak nokta hatası en çok 2,4 K. 5. rapordaki tek "soğutma" kararı Bulgu 3'teki yanlış alarmdı.
- **Güvenli taraf (6. rapor):** soğutma arızasının "sensör" sanıldığı durum yeni modelde kuralsız da
  ortaya çıkmıyor (10/10 soğutma). Kural, yukarı kayan sensörde belirsiz süreyi %13'ten %18'e uzatıyor.

## Sınırlar

- **Kaçak kayıp payı %10 varsayımı.** Payı bandın kenarında olan trafolarda (%6'nın altı ya da %14'ün
  üstü) mevsim değişince 0,2 K mertebesinde artık kalıyor. Deney raporundaki yük kaybı ve sargı direnci
  ölçümünden pay hesaplanıp girilmeli.
- **Ani mevsim değişimi.** Sınama, yaz kalibrasyonunu doğrudan kış verisine uyguluyor (23 °C fark).
  Gerçekte geçiş aylar sürer; bu daha kolay bir durumdur, ama aylar boyunca birikebilecek başka farklar
  (yağın yaşlanması, radyatör kirlenmesi) burada yok.
- **Olay büyüklükleri (1 K, 0,3 K) bir karar.** 0,3 K sensör sınıfından gelir; 1 K'in dayanağı yok,
  bu trafo için anma artışının yaklaşık %2'si. Sahada bakım ekibinin önemsediği büyüklüğe göre ayarlanmalı.
- **Sıcak nokta aralığı önsel kadar dürüst** (3. rapor, Bulgu 4). Gerçek Hgr'si önsel bandının kenarına
  yakın trafolarda (tohum 5: +%13) sağlıklı veride de sıcak nokta zamanın %3'ünde 2 K'den çok düşük
  görünüyor. Kış kapsaması iyileşti (tohum 5: %72 → %100), ama bu sonuç örnek sayısına duyarlı; aralığı
  daraltmanın yolu deney raporundaki Hgr.
- **Aralığın sistematik kısmı doğrusal duyarlılıkla** hesaplanıyor; sensör hatasının ve kaçak kayıp
  payının dağılımı (düzgün) birer varsayım.
