# Doğrulama 4: Kalman filtresi, "ne değişti?" ve veri kesintisi

> **Kapsam:** `twin/trf/kalman.py` ve sıcak noktanın filtreyle kestirimi (`hotspot.py`).
> **Sayılar:** `uv run python -m scripts.validate_kalman` çıktısıdır; yaklaşık 10 dakika sürer.
> **Öğrenme defteri:** `notebooks/04-kalman-filtresi.ipynb`.

## İkiz ne yapıyor?

Kalibrasyon (3. rapor) geçmiş bir pencereye bakıp parametreleri bir kez ayarlar. Filtre ise her yeni
ölçümde durumu günceller: önce modelle bir sonraki anı **tahmin eder**, sonra ölçümle **düzeltir**.
Model doğrusal olmadığı için genişletilmiş Kalman filtresi (EKF) kullanılır.

**Durum:** x = [θo, c, ċ, b, ḃ]

| Durum | Anlamı | Kalibrasyon anında |
|---|---|---|
| θo | Üst yağ (kalibrasyonun ölçüm çerçevesinde) | ölçümden |
| c, ċ | Isıl direnç çarpanı ve değişim hızı. Soğutma bozulunca Δθor = P·Rth ve τo = C·Rth aynı oranda büyür | 1, 0 |
| b, ḃ | Sensörün kalibrasyondan bu yana kayması ve değişim hızı | 0, 0 |

Ölçüm: z = θo + b + gürültü.

Sıcak nokta durumda yoktur. Ölçümden öğrenilemediği için (2. rapor, Bulgu 2) yükten hesaplanır;
belirsizliği önselden gelir.

**Üç açıklama yarışır.** Aynı veri üzerinde üç filtre çalışır:

- **sağlıklı:** c ve b sabit.
- **soğutma:** c değişebilir.
- **sensör:** b değişebilir.

Her filtre, ölçümü ne kadar iyi öngördüğüne göre puan alır (log olabilirlik). Puanların farkı, verinin
hangi açıklamayı ne kadar desteklediğini gösterir (log Bayes çarpanı).

Kararlar şöyle verilir:

1. **Tespit:** son 24 saatin kanıtı, trafonun kendi eşiğini aşarsa alarm verilir. Eşik, sağlıklı eğitim
   penceresinde görülen en büyük 24 saatlik kanıtın iki katıdır, en az ln 100.
2. **Açıklama:** alarm verildiyse soğutma ile sensör arasındaki birikimli kanıt farkı ±ln 10'u aşınca
   karar verilir. Aşmazsa "belirsiz" denir.

Bu değerlerin hepsi yalnızca telemetriden ayarlanır:

- model hatası (`tune_oil_noise`),
- yeniliklerin ilintisi,
- tespit eşiği,
- kesinti hatası (`learn_gap_error`).

Cevap anahtarı yalnızca değerlendirmede kullanılır (`tests/test_twin.py`, AST denetimi).

## Sonuçlar

### 1. Sağlıklı veride filtre tutarlı mı? (eğitim 2.–10. gün, sınama 10.–19. gün)

Tutarlı bir filtrede normalleştirilmiş yenilik karesi (NIS = y²/S) χ²(1) dağılımına uyar. Ortalaması 1
olur ve değerlerin %10'u 2,71'i aşar.

| Tohum | Öğrenilen model hatası (K/√gün) | Sınamada NIS ort. | NIS > 2,71 oranı | Yeniliklerin ardışık ilintisi |
|---|---|---|---|---|
| 0 | 0,27 | 0,88 | %8 | 0,42 |
| 1 | 0,21 | 1,03 | %11 | 0,45 |
| 2 | 0,26 | 0,94 | %9 | 0,37 |
| 3 | 0,15 | 0,96 | %10 | 0,46 |
| 4 | 0,23 | 1,08 | %11 | 0,46 |
| 5 | 0,17 | 1,05 | %10 | 0,49 |
| 6 | 0,28 | 1,07 | %12 | 0,53 |
| 7 | 0,24 | 0,87 | %8 | 0,44 |
| 8 | 0,16 | 1,02 | %10 | 0,48 |
| 9 | 0,25 | 1,06 | %11 | 0,50 |

### 2. Ne değişti? (10 tohum, olay 11. günde başlar, izleme 10.–19. gün)

| Durum | Tespit | Tespit gecikmesi, medyan (saat) | Olaydan önce yanlış alarm | +2 gün: soğutma / sensör / belirsiz / yok | +5 gün: soğutma / sensör / belirsiz / yok |
|---|---|---|---|---|---|
| Sağlıklı | 1/10 | 114 | 0/10 | 0 / 0 / 0 / 10 | 1 / 0 / 0 / 9 |
| Soğutma %10 (2 günde) | 10/10 | 10 | 0/10 | **10** / 0 / 0 / 0 | **10** / 0 / 0 / 0 |
| Soğutma %5 (2 günde) | 10/10 | 16 | 0/10 | **5** / 1 / 4 / 0 | **9** / 0 / 1 / 0 |
| Sensör kayması +0,5 K/gün | 10/10 | 16 | 0/10 | 0 / **9** / 1 / 0 | 0 / **10** / 0 / 0 |
| Sensör kayması −0,5 K/gün | 10/10 | 19 | 0/10 | 4 / **4** / 2 / 0 | 0 / **10** / 0 / 0 |
| Sensör donması 6 saat | 10/10 | 8 | 0/10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |

Doğru açıklama kalın. Donma için doğru açıklama listede yok (Bulgu 4).

### 3. Sıcak nokta hangi açıklamaya göre kurulmalı? (olaydan 3–5 gün sonra, 10 tohum)

| Gerçekte | Sıcak noktanın kurulduğu üst yağ | Medyan hatası ort. (K) | En büyük (K) | %90 kapsama |
|---|---|---|---|---|
| Soğutma %10 | Ölçülen (3. rapordaki yöntem) | +0,20 | 3,77 | %100 |
| Soğutma %10 | Filtre, soğutma varsayımı (doğru) | −0,01 | 4,29 | %99 |
| Soğutma %10 | Filtre, sensör varsayımı (yanlış) | **−2,88** | 7,12 | **%22** |
| Sensör +0,5 K/gün | Ölçülen | +2,26 | 5,90 | %32 |
| Sensör +0,5 K/gün | Filtre, soğutma varsayımı (yanlış) | +2,04 | 5,95 | %35 |
| Sensör +0,5 K/gün | Filtre, sensör varsayımı (doğru) | +0,03 | 4,13 | %100 |

### 4. Veri kesintisi: 6 saat hiç ölçüm yok (12. gün, 10 tohum)

| Tohum | Filtrenin belirsizliği, öğrenilmeden (K) | Gerçek hata (K) | Öğrenilen kesinti hatasıyla (K) | Hata / belirsizlik: önce | sonra |
|---|---|---|---|---|---|
| 0 | 0,12 | −0,50 | 2,60 | −4,1 | −0,2 |
| 1 | 0,12 | +0,18 | 2,87 | +1,6 | +0,1 |
| 2 | 0,13 | +0,52 | 2,57 | +4,1 | +0,2 |
| 3 | 0,11 | −1,03 | 2,38 | −9,3 | −0,4 |
| 4 | 0,12 | −0,79 | 2,82 | −6,7 | −0,3 |
| 5 | 0,11 | −1,58 | 2,73 | −13,9 | −0,6 |
| 6 | 0,12 | +0,57 | 3,07 | +4,7 | +0,2 |
| 7 | 0,12 | −0,78 | 2,59 | −6,5 | −0,3 |
| 8 | 0,11 | +0,38 | 2,51 | +3,5 | +0,2 |
| 9 | 0,12 | −1,44 | 3,12 | −12,1 | −0,5 |

Hatanın %90 aralığında kalması (|hata/belirsizlik| < 1,645) beklenen ≈ 9/10'dur.
- Öğrenilmeden: **1/10**.
- Öğrenilen kesinti hatasıyla: **10/10**.

Öğrenilen tipik hata, kesinti süresine göre (tohum 9): 1 saat 0,20 K; 2 saat 0,78 K; 3 saat 1,43 K;
6 saat 3,08 K; 12 saat 4,04 K.

## Bulgular

### Bulgu 1: Filtrenin ortalaması tutarlı, ama ardışık yenilikler bağımsız değil

Model hatası sağlıklı eğitim penceresinde ayarlandı. Görülmemiş 9 günde NIS ortalaması 0,87–1,08, 2,71'i
aşma oranı %8–12 çıktı; ayar başka günlere de taşınıyor. Ama ardışık yeniliklerin ilintisi 0,37–0,53.
Filtre bağımsız hata varsayıyor; gerçekte sensör gürültüsü ilişkili ve modelin açıklayamadığı farklar
saatlerce sürüyor.

Bunun sonucu şu: olabilirlik toplamları kanıtı abartır. Raporda kanıt (1 + φ)/(1 − φ) katsayısına
bölünüyor; bu katsayı 2–3 civarında. Kalibrasyonun güven aralığındaki düzeltmeyle (3. rapor) aynı
yaklaşıklama.

### Bulgu 2: "Bir şey değişti" demek kolay, "ne değişti" demek zor

**Tespit:**
- Bütün olaylar 10/10 yakalandı, medyan 8–19 saatte.
- Sağlıklı trafolarda 90 trafo-günde 1 yanlış alarm çıktı; olaydan önceki günde hiç çıkmadı.
- Arızalı durumlarda kanıt bir günde binlerce birime ulaşıyor; sağlıklı veride 24 saatlik kanıt
  birkaç birimde kalıyor.

**Açıklama** daha yavaş. %10'luk soğutma 2 günde 10/10 doğru tanındı. %5'lik soğutma ve eksi yönlü sensör
kayması ancak 5 günde 9–10/10'a çıkıyor; ilk 2 günde yarısı "belirsiz" ya da yanlış.

**Ayrımın kaynağı:** sensör kayması ölçümü her yükte aynı kaydırır. Soğutma bozulması ise farkı yükle
büyütür ve τo gecikmesiyle getirir. Bu iz ancak birkaç günlük yük ve hava değişiminde birikir.

**İki model kararı ayrımı mümkün kıldı.** İkisi de ilk denemelerde bulundu:

1. **Isıl direncin fiziği.** İlk sürümde c yalnızca Δθor'u büyütüyordu. Benzeticideki arıza, fizikte
   olduğu gibi τo'yu da büyütüyor (τo = C·Rth). O sürümde soğutma arızası 6 tohumluk ön denemenin 4'ünde
   "sensör" diye açıklandı. c, ikisini birden büyütecek biçimde düzeltilince soğutma doğru
   tanınmaya başladı.
2. **Yumuşak değişim.** İlk sürümde c ve b'nin kendisi rastgele yürüyordu. Bu durumda c, saatlik model
   hatalarını da izleyebiliyordu. Gürültüsüz veride 1 K/gün sensör kayması soğutma diye açıklandı
   (log olabilirlik 824'e 797). Yalnızca değişim hızları rastgele yürüyünce (integrated random walk)
   sensör açıkça kazandı (882'ye 780). Soğutma da sensör kayması da günler içinde gelişen olaylar;
   model bunu söylemeli.

**Ders:** açıklamaları ayırt edebilmek için her birinin fiziği doğru yazılmalı. Yanlış yazılmış bir
açıklama, verinin daha iyi uyduğu başka bir açıklamaya yenilir.

### Bulgu 3: Yanlış açıklamanın bedeli simetrik değil

| Gerçekte | Ölçüme güvenmek | Filtrede doğru açıklama | Filtrede yanlış açıklama |
|---|---|---|---|
| Soğutma bozuldu | doğru | doğru | sıcak nokta **2,9 K düşük** görünür, kapsama %22 |
| Sensör yukarı kaydı | sıcak nokta 2,3 K **yüksek** görünür | doğru | sıcak nokta 2,0 K yüksek görünür |

Soğutma arızasını sensör kayması sanmak, gerçek ısınmayı "sensör hatası" diye çıkarmak demek. Trafo
aşırı ısınırken ikiz sakin görünür; bu tehlikeli taraftır. Yukarı kayan bir sensör ise ölçüme
güvenildiğinde sıcak noktayı yüksek gösterir; bu güvenli taraftır. Aşağı kayan bir sensör ise ters
yönde ve tehlikeli tarafta yanıltır.

**Tasarım koşulu (6. adım için):**
- Açıklama "belirsiz" iken iki kestirimden yüksek olanı raporlanmalı.
- Sensör kayması ancak açık bir kanıtla kabul edilmeli: ölçüm sıcak noktayı düşürecek yönde
  düzeltilecekse daha güçlü kanıt aranmalı.
- Kesin ayrım için bağımsız bir ikinci ölçüm gerekir: ikinci sensör, ya da yerinde bir el
  termometresi okuması.

### Bulgu 4: Filtre yalnızca kendisine verilen açıklamalar arasında seçer

6 saatlik **sensör donması** 10/10 tespit edildi, medyan 8 saatte. Ama 10/10 "soğutma" diye açıklandı.
Donma ne soğutmaya ne yumuşak bir kaymaya benziyor. Filtre, eldeki iki yanlış açıklamadan veriye daha
az kötü uyanı seçiyor.

Bu, olabilirlik yarışının genel bir sınırıdır: yarışmayan bir açıklama kazanamaz. Donma ve bayatlama
gibi veri kalitesi sorunları filtreden **önce**, basit kurallarla yakalanmalı:
- art arda aynı değer,
- değişimin gürültüden küçük olması,
- zaman damgası tutarlılığı.

Ayrıca "hiçbir açıklama iyi uymuyor" durumu da izlenmeli: kazanan filtrenin NIS'i de yüksekse, sonuç
"bilinmeyen" olarak raporlanmalı.

### Bulgu 5: Filtrenin bilmediği belirsizlik ölçümden öğrenilebilir

Kesinti sırasında yük ve hava da bilinmiyor. Filtrenin süreç gürültüsü ise yalnızca model hatasını
içeriyor. Bu yüzden 6 saatlik kesintiden sonra filtre kendini 0,12 K belirsiz sanıyordu; gerçek hata
0,2–1,6 K idi (%90 aralığında 1/10).

Çözüm iki adım:
1. **Dünün aynı saatleriyle doldurma:** kesinti sırasındaki yük ve hava, bir önceki günün aynı
   saatlerinden alınır ve iki uçtaki ölçüme uyacak biçimde kaydırılır. Düz çizgiyle doldurmak akşam
   tepesini kaçırıyordu; öğrenilen 6 saatlik hata 4,7 K'den 3,1 K'e indi.
2. **Hatayı ölçümden öğrenme:** sağlıklı veride yapay kesintiler açılıp kesinti sonundaki hata ölçüldü.
   Bu hata, kesinti süresine göre filtrenin belirsizliğine eklendi.

Sonuç: 10/10 dürüst, ama temkinli. Hata, belirsizliğin en çok %60'ı kadar. Öğrenilen hata günün bütün
saatlerinin ortalaması; buradaki kesinti ise gece, yükün sakin olduğu saatlerde. Günün saatine göre
öğrenmek aralığı daraltabilir.

## Açık kalanlar

- **Veri kalitesi ön denetimi:** donma, bayatlama, zaman damgası. Filtreden önce çalışmalı (Bulgu 4).
  Donma için yapıldı: [5. rapor](05-veri-kalitesi.md).
- **"Hiçbiri uymuyor" çıktısı:** kazanan açıklamanın NIS'i de yüksekse "bilinmeyen" denmeli.
- **Güvenli taraf kuralı:** belirsizken yüksek sıcak noktanın raporlanması. 6. adımda, olayların
  tanımıyla birlikte yazılacak.
- **Açıklama hızları:** soğutma için 0,05/gün, sensör için 0,5 K/gün. Bunlar bir kaynağa dayanmıyor;
  araştırma 1 ve 2'nin sonuçlarıyla gözden geçirilecek. Sonuç bu hızlara bağlı; defterde alıştırma 3
  bunu gösteriyor.
- **Kesinti hatası günün saatine göre** öğrenilebilir.
- **Unscented Kalman filtresi (UKF):** doğrusallaştırma hatası burada küçük görünüyor. Riccati testi
  yalnızca doğrusal durumu sınıyor; UKF ile karşılaştırma ayrıca yapılabilir.
