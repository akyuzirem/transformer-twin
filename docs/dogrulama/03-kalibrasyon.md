# Doğrulama 3: kalibrasyon ve sıcak noktanın belirsizlikli kestirimi

> **Kapsam:** `twin/trf` (ölçümü okuma, ikizin modeli, kalibrasyon, sıcak nokta kestirimi).
> **Sayılar:** `uv run python -m scripts.validate_calibration` çıktısıdır; birkaç dakika sürer.

## İkiz ne yapıyor?

1. **Telemetriyi okur** (`observe.py`): hava, akım, üst yağ. Üç sinyalin de bulunduğu anlar alınır.
   Veri kesintisinden sonra yeni bir parça başlar ve model durumu ölçümden yeniden kurulur.
2. **Kendi modelini çalıştırır** (`model.py`): IEC 60076-7 ve yük kaybının sıcaklık düzeltmesi.
   Ölçümler arasında yük ve hava doğrusal ara değerlenir, fizik 1 dakikalık adımla ilerler.
3. **Kalibre eder** (`calibrate.py`): sağlıklı bir pencerede Δθor ve τo'yu çıktı hatası yöntemiyle,
   en küçük karelerle kestirir. Güven aralıkları artıkların ilişkisine göre düzeltilir.
4. **Sıcak noktayı kestirir** (`hotspot.py`): ölçülen üst yağın üstüne sıcak nokta artışı eklenir.
   Hgr ve τw ölçümden öğrenilemediği için önselden Monte Carlo ile çekilir; sensör toleransı da eklenir.
   Sonuç her an için %5, %50 ve %95 yüzdelikleridir.

İkizin kodu cevap anahtarına dokunmaz (`tests/test_twin.py`, AST denetimi). Değerlendirme betiği
cevap anahtarını yalnızca sonuçları karşılaştırmak için okur.

**Kasıtlı model farkı.** İkiz bütün yük kaybını direnç kaybı sayar. Benzetici ise kaçak kayıpları ayırır
(tohumla %5–15) ve bunlar ısındıkça azalır. İkiz ile benzetici aynı modele dönmesin diye bu fark
korunuyor.

> **Sonradan değişti (6c, [7. rapor](07-mevsim.md)):** bu fark yazın kalibre edilen ikizin kışın alarm
> vermesine yol açtı. İkiz artık kaçak kaybı da ayırıyor; payı deney raporundan alır, yoksa %10 varsayar.
> Benzeticide pay hâlâ trafoya göre %5–15 arasında çekiliyor, yani fark daraldı ama kalktı değil.
> Bu rapordaki sayılar eski modelle üretildi. Parametre aralıklarına artık sistematik kaynaklar da
> ekleniyor (Bulgu 2 bununla çözüldü).

## Sonuçlar

### 1. Hangi parametreler kestirilebilir? (10 tohum)

| Serbest parametreler | Test artığı std ort. (K) | En büyük \|ilinti\| | Δθor aralığı gerçeği içeriyor | τo aralığı gerçeği içeriyor |
|---|---|---|---|---|
| Δθor, τo, R + sensör sapması | 0,12 | 1,00 | 5/10 | 0/10 |
| Δθor, τo, R | 0,12 | 0,94 | 0/10 | 0/10 |
| Δθor, τo + sensör sapması | 0,12 | 0,98 | 1/10 | 0/10 |
| **Δθor, τo** | 0,15 | 0,20 | 0/10 | 6/10 |

### 2. Seçilen kalibrasyon: Δθor ve τo (8 gün eğitim, 20 gün test)

| Tohum | Δθor kestirim/gerçek | τo kestirim/gerçek | Test artığı önce: ort / en büyük (K) | sonra: ort / std / en büyük (K) | Sıcak nokta medyan hatası en büyük (K) | %90 aralık kapsama | yüksek yükte kapsama | yüksek yükte genişlik (K) |
|---|---|---|---|---|---|---|---|---|
| 0 | 0,997 | 0,998 | −0,53 / 1,51 | +0,02 / 0,15 / 0,66 | 2,67 | %100 | %100 | 8,6 |
| 1 | 0,988 | 0,985 | +1,18 / 2,54 | −0,00 / 0,14 / 0,60 | 2,50 | %100 | %100 | 8,6 |
| 2 | 1,009 | 1,004 | −2,32 / 6,13 | +0,02 / 0,17 / 0,59 | 3,93 | %100 | %100 | 8,5 |
| 3 | 0,999 | 0,990 | −0,78 / 2,12 | +0,01 / 0,12 / 0,47 | 1,61 | %100 | %100 | 8,6 |
| 4 | 1,002 | 0,999 | −0,50 / 2,82 | +0,01 / 0,15 / 0,61 | 3,53 | %100 | %100 | 8,6 |
| 5 | 1,004 | 0,997 | +1,87 / 2,99 | +0,01 / 0,14 / 0,43 | 4,24 | %98 | %100 | 8,7 |
| 6 | 1,010 | 0,998 | +0,29 / 3,31 | +0,03 / 0,18 / 0,68 | 3,01 | %100 | %100 | 8,6 |
| 7 | 0,997 | 1,000 | +0,86 / 1,48 | +0,06 / 0,13 / 0,49 | 4,01 | %100 | %100 | 8,6 |
| 8 | 0,998 | 0,989 | −2,19 / 4,50 | +0,00 / 0,13 / 0,44 | 2,10 | %100 | %100 | 8,6 |
| 9 | 1,014 | 0,998 | −1,69 / 4,25 | +0,02 / 0,16 / 0,65 | 3,77 | %100 | %100 | 8,7 |

"Önce": ikizin modeli (direnç düzeltmesiyle) ve anma parametreleri. "Yüksek yük": test dönemindeki
akımın en yüksek %10'u.

### 3. Aralık, önsel kadar dürüsttür (10 tohum, 10 gün test)

| Gerçek Hgr yayılımı (benzetici) | İkizin önseli | Kapsama | Yüksek yükte kapsama | Yüksek yükte genişlik (K) |
|---|---|---|---|---|
| ±%15 | ±%20 | %100 | %100 | 8,6 |
| ±%15 | ±%10 | %68 | %55 | 4,5 |
| ±%30 | ±%20 | %56 | %51 | 8,6 |
| ±%30 | ±%35 | %99 | %100 | 14,8 |

### 4. Kalibrasyondan sonra soğutma arızası (tohum 1, %10, 11. günde başlar, 2 günde gelişir)

| Kalibrasyon penceresi | Arızadan önce artık ort. / std (K) | Arıza tam etkide artık ort. (K) | Kayma / std |
|---|---|---|---|
| 2.–10. gün (sağlıklı) | −0,01 / 0,12 | +2,94 | 23,7 |
| 12.–20. gün (arızayı içeriyor) | −2,61 / 0,60 | +0,40 | 5,0 |

## Bulgular

### Bulgu 1: İyi tahmin, doğru parametre demek değildir (ayırt edilebilirlik)

Dört parametre serbestken test tahmini en iyisi (std 0,12 K), ama Δθor, R ve sensör sapması arasındaki
ilinti ±1. Veri bu parametreleri birbirinden ayıramıyor: biri artınca öteki azalıyor ve aynı tahmin
çıkıyor. Yük gün içinde dar bir aralıkta değiştiği için yükselme terimi
$((1+K^2R)/(1+R))^x\,\Delta\theta_{or}$ neredeyse "sabit + eğim·K²" gibi davranıyor. İki sayıyla
anlatılabilen bir eğriyi üç parametre paylaşıyor.

**Karar:**
- Yalnızca Δθor ve τo kestiriliyor. İlintileri 0,20; τo'nun aralığı gerçeği 10 trafonun 6'sında içeriyor.
- R, fabrika rutin test raporundaki ölçülmüş kayıplardan alınmalı. Rapor yoksa anma değeri kullanılır,
  bu durumda Δθor farkı telafi eder.
- Sensörün sabit hatası Δθor'un içinde kalıyor.

Bedeli küçük: test artığının std'si 0,12'den 0,15 K'e çıkıyor, bu sensör çözünürlüğü (0,1 K) mertebesinde.

### Bulgu 2: Kestirimler gerçeğe çok yakın, ama aralıklar yalnızca gürültüyü gösteriyor

Δθor ve τo gerçek değerin %1,5 yakınında kestiriliyor. Ama %90 güven aralıkları Δθor için gerçeği hiç
içermiyor; τo için 10 trafonun 6'sında içeriyor. Artıkların ilişkisi hesaba katılınca (φ = 0,54–0,79;
1152 ölçüm 133–341 bağımsız ölçüme denk geliyor) aralıklar 1,8–2,9 kat genişliyor, yine de yetmiyor.

Bunun nedeni model farkı. İkiz kaçak kayıpları bilmiyor ve sensör sapmasını ayrıca kestirmiyor;
parametreler bu farkları telafi edecek kadar kayıyor. İstatistiksel aralık ise yalnızca gürültüden gelen
belirsizliği ölçüyor.

**Sonuç:** kestirilen Δθor ve τo, fiziksel parametrenin kendisi değil, ikizin modeli içindeki **etkin**
değerlerdir. Bir tasarım ya da kabul kararında, örneğin bu trafonun Δθor'u garanti değerin altında mı
diye bakarken, bunlar ısınma deneyinin yerine geçmez.

### Bulgu 3: Kalibrasyon tahmini 4–10 kat iyileştiriyor, sıcak nokta hedefin içinde

Görülmemiş 20 günde üst yağdaki en büyük hata 0,43–0,68 K. Kalibrasyondan önce 1,5–6,1 K idi.
Üst yağ hedefi ±2 K'ydi; ortalama sapma artık sıfıra yakın (en çok 0,06 K).

Sıcak noktanın medyan tahmininde en büyük hata 1,6–4,2 K, hedef ±5 K'ydi. Kalibre edilmemiş ikizde bu hata
10 K'e kadar çıkıyordu (2. rapor). İyileşmenin asıl kaynağı, IEC 60076-7'nin önerdiği gibi sıcak noktanın
ölçülen üst yağın üstüne kurulması.

### Bulgu 4: Belirsizlik aralığı ancak önseli kadar dürüst

Hgr ölçümden öğrenilemediği için aralığın genişliğini önsel belirliyor:
- **Önsel gerçek yayılımdan genişse** aralık gereğinden temkinli. Kapsama %90 yerine %100, yüksek yükte
  genişlik 8,6 K.
- **Önsel dar ya da gerçek yayılım genişse** aralık aşırı güvenli. Kapsama %51–68'e düşüyor. Bu tehlikeli
  bir durum, çünkü ikiz emin göründüğü hâlde yanılıyor.

Önselin genişliği bu projede bir varsayım (±%20). Benzeticinin gerçek yayılımı da bir varsayım (±%15).
İkisini birbirinden bağımsız seçmek değerlendirmenin dürüstlüğü için önemli; bu yüzden bant uyuşmazlıkları
da denendi.

**Pratik sonuç:** fabrika ısınma deneyi raporundaki Hgr, aralığı en çok daraltan bilgi. Rapor varsa
önsel ona göre daraltılmalı.

### Bulgu 5: Kalibrasyon penceresi arızayı ya görünür kılar ya da gizler

Sağlıklı dönemde kalibre edilen ikizde %10'luk soğutma arızası, artıkta olağan saçılmanın 24 katı bir
iz bırakıyor. Kalibrasyondan önce bu oran 3,2 kattı. Ama ikiz arızanın içinde yeniden kalibre edilirse
arıza "normal" diye öğreniliyor: arıza dönemindeki artık 0,4 K'e iniyor.

Bunun bir tersi de var: arızanın içinde kalibre edilen parametreler arızanın büyüklüğü kadar kayıyor.
Δθor ×1,086, τo ×1,097 çıkıyor; benzeticideki arıza çarpanı 1,1 (3. defter, 5. bölüm). Isıl direnç hem
Δθor'u hem τo'yu aynı oranda büyüttüğü için bu beklenen bir sonuç.

**Tasarım koşulu (6. adım için):**
- Kalibrasyon, kim tarafından, hangi pencereyle, ne zaman yapıldığı kaydıyla saklanmalı.
- Yeniden kalibrasyon otomatik olmamalı.
- Parametrelerin zaman içindeki kayması ayrıca izlenmeli. Δθor ile τo'nun birlikte aynı oranda artması,
  soğutma bozulmasının imzası.

## Açık kalanlar

- **Kalman filtresi:** sıcak noktayı anlık ölçümle güncelleyen durum kestirimi. Araştırma 4'ten sonra.
- **Isınma deneyi raporu girişi:** Hgr ve R için raporlu önsel.
- **Mevsim:** test penceresi eğitimle aynı mevsimde. Kışın ve yazın ayrı kalibrasyon gerekip gerekmediği
  sınanmadı. Sınandı: [7. rapor](07-mevsim.md).
- **Sensör arızaları:** kalibrasyon penceresinde donmuş ya da kayan bir sensör varsa ne olduğu sınanmadı.
  Kalibrasyondan önce veri kalitesi denetimi gerekiyor.
- **Önsel bantları** (±%20, ±%30) bir kaynağa dayanmıyor; araştırma 2 ve 3 sonuçlanınca gözden geçirilecek.
