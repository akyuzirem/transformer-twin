# Doğrulama 5: Veri kalitesi ön denetimi, donan sensör

> **Kapsam:** `twin/trf/quality.py` ve izleyicideki (`monitor.py`) ön denetim.
> **Sayılar:** `uv run python -m scripts.validate_quality` (10 dakikalık adım, 10 tohum, ~8 dakika) ve
> `uv run python -m scripts.validate_quality --adim-dk 1 --tohum 3` çıktısıdır.

## Sorun

4. raporun 4. bulgusu: 6 saat donan bir üst yağ sensörünü ikiz 10/10 tespit etti, ama 10/10 "soğutma"
diye açıkladı. Donan sensör son değerini tekrarlar; zaman damgası ilerler, kalite "good" görünür. Filtre
yalnızca kendisine verilen açıklamalar (soğutma, sensör kayması) arasında seçer; "donma" bunlardan biri
değildir. Bu yüzden donma, filtreden **önce** yakalanmalıdır.

Ama "art arda N kez aynı değer" kuralı yetmez. Sensör 0,1 K çözünürlükle okur. Gece yük ve hava
sakinken sıcaklık saatte birkaç onda bir değişir; sağlam sensör de aynı değeri sık tekrarlar. N küçükse
gece yanlış alarm, büyükse öğleden sonra geç tespit olur. Dakikalık adımda bu daha da belirgindir.

## Yöntem

1. **Beklenen değişim d.** Kalibre edilmiş model, ölçülen sıcaklığa bakmadan yalnızca yük ve havadan
   üst yağı hesaplar (açık döngü). İki ölçüm arasında beklenen değişim bu eğrinin farkıdır.
2. **Tekrar olasılığı p.** Okuma = yuvarla((θ + gürültü)/q)·q ise, ardışık iki okumanın aynı çıkma
   olasılığı E[max(0, 1 − |Δ|/q)]'dur; Δ ~ N(d, s²). Bu, üçgen ile normal dağılımın evrişimidir ve
   kapalı biçimde hesaplanır. Formül Monte Carlo ile sınandı (5 durum, 0,004 içinde).
3. **Yayılım s.** Sağlıklı eğitim penceresinde, gözlenen tekrar/değişim dizisine en büyük olabilirlikle
   uydurulur. s, sensör gürültüsünü, modelin kısa vadeli hatasını ve gürültünün zaman ilintisini birlikte
   taşır; trafoya ve adım süresine özgüdür.
4. **Kanıt.** Bir tekrar dizisi boyunca "donmuş" açıklamasının "sağlam"a karşı kanıtı −Σ log p'dir
   (donmuş sensör için tekrar olasılığı 1). Değer değişince dizi biter, kanıt sıfırlanır.
5. **Eşik.** Sağlıklı eğitimde görülen en büyük dizi kanıtının iki katı, en az ln 1000. Ardışık tekrarlar
   bağımsız olmadığından eşik olasılık modeline değil, eğitimde görülene dayanır (4. rapordaki tespit
   eşiğiyle aynı mantık).
6. **Karar ve sonrası.** Kanıt eşiği aşınca o andan sonraki tekrarlar ikize verilmez; ikiz onları veri
   kesintisi gibi ele alır (4. rapor, Bulgu 5: kesintide belirsizlik büyür). Karar nedenseldir: her an
   yalnızca o ana kadarki veriye bakar; canlı kip ile toplu değerlendirme aynı ölçümleri ayırır (test).
   Ayrılan anlar SWAPP'a `oil_sensor_stuck = 1` olarak yazılır, panelde uyarı çıkar.

Gece d küçük, p büyüktür: her tekrar az kanıt getirir, eşiğe ulaşmak daha çok tekrar ister. Öğleden sonra
sıcaklık hızla değişirken bir tekrar bile şaşırtıcıdır. Böylece tek bir sabit N yerine trafonun o anki
durumuna göre esneyen bir kural elde edilir.

## Sonuçlar

Olay 11. günde. İzleme 10.–16. gün. Eğitim 2.–10. gün. "Önce" sütunları aynı ikizin ön denetimsiz
hâlidir. Karar sayıları sırasıyla yok / belirsiz / soğutma / sensör.

### 10 dakikalık adım, 10 tohum

| Durum | Yayılım s (K) | Eşik (log) | Donmanın ayrılan payı | İlk ayırma (saat) | Donma dışında ayrılan ölçüm | İlk karar önce → sonra | +2 gün karar önce → sonra | Donmada sıcak nokta hatası, en büyük, önce → sonra (K) |
|---|---|---|---|---|---|---|---|---|
| Sağlıklı | 0,087–0,111 | 7,2–13,2 | – | – | 0 | 9 / 0 / 1 / 0 → 9 / 0 / 1 / 0 | 10 / 0 / 0 / 0 → 10 / 0 / 0 / 0 | – |
| Donma, gece 03:00, 6 saat | 0,087–0,111 | 7,2–13,2 | %83–89 | 0,7–1,0 | 0 | 0 / 10 / 0 / 0 → **9** / 0 / 1 / 0 | 0 / 0 / 2 / 8 → **10** / 0 / 0 / 0 | 11,6 → 2,1 |
| Donma, öğleden sonra 14:00, 6 saat | 0,087–0,111 | 7,2–13,2 | %78–89 | 0,7–1,3 | 0 | 0 / 2 / 8 / 0 → **9** / 0 / 1 / 0 | 0 / 0 / 8 / 2 → **10** / 0 / 0 / 0 | 26,3 → 2,5 |
| Donma, gece 03:00, 24 saat | 0,087–0,111 | 7,2–13,2 | %96–97 | 0,7–1,0 | 0 | 0 / 10 / 0 / 0 → **9** / 0 / 1 / 0 | 0 / 0 / 10 / 0 → **10** / 0 / 0 / 0 | 39,9 → 2,5 |
| Soğutma %10 (2 günde) | 0,087–0,111 | 7,2–13,2 | – | – | 0 | 0 / 8 / 2 / 0 → 0 / 8 / 2 / 0 | 0 / 0 / 10 / 0 → 0 / 0 / **10** / 0 | – |
| Sensör kayması +0,5 K/gün | 0,087–0,111 | 7,2–13,2 | – | – | 0 | 0 / 9 / 1 / 0 → 0 / 9 / 1 / 0 | 0 / 1 / 0 / 9 → 0 / 1 / 0 / **9** | – |

### 1 dakikalık adım, 3 tohum

| Durum | Yayılım s (K) | Eşik (log) | Donmanın ayrılan payı | İlk ayırma (saat) | Donma dışında ayrılan ölçüm | İlk karar önce → sonra | +2 gün karar önce → sonra | Donmada sıcak nokta hatası, en büyük, önce → sonra (K) |
|---|---|---|---|---|---|---|---|---|
| Sağlıklı | 0,035–0,037 | 12,3–17,1 | – | – | 0 | 3 / 0 / 0 / 0 → 3 / 0 / 0 / 0 | 3 / 0 / 0 / 0 → 3 / 0 / 0 / 0 | – |
| Donma, gece 03:00, 6 saat | 0,035–0,037 | 12,3–17,1 | %88–91 | 0,5–0,8 | 0 | 0 / 0 / 3 / 0 → **3** / 0 / 0 / 0 | 0 / 0 / 3 / 0 → **3** / 0 / 0 / 0 | 8,3 → 1,2 |
| Donma, öğleden sonra 14:00, 6 saat | 0,035–0,037 | 12,3–17,1 | %88–93 | 0,4–0,7 | 0 | 0 / 0 / 3 / 0 → **3** / 0 / 0 / 0 | 0 / 0 / 3 / 0 → **3** / 0 / 0 / 0 | 19,8 → 1,3 |
| Donma, gece 03:00, 24 saat | 0,035–0,037 | 12,3–17,1 | %97–98 | 0,5–0,8 | 0 | 0 / 0 / 3 / 0 → **3** / 0 / 0 / 0 | 0 / 0 / 3 / 0 → **3** / 0 / 0 / 0 | 29,4 → 1,5 |
| Soğutma %10 (2 günde) | 0,035–0,037 | 12,3–17,1 | – | – | 0 | 0 / 2 / 1 / 0 → 0 / 2 / 1 / 0 | 0 / 0 / 3 / 0 → 0 / 0 / **3** / 0 | – |
| Sensör kayması +0,5 K/gün | 0,035–0,037 | 12,3–17,1 | – | – | 0 | 0 / 1 / 2 / 0 → 0 / 1 / 2 / 0 | 0 / 2 / 0 / 1 → 0 / 2 / 0 / **1** | – |

Soğutma ve sensör kayması satırları ön denetimle değişmedi: denetim bu durumlarda hiçbir ölçüm ayırmadı.
1 dakikalık adımda sensör kayması 2. günde çoğunlukla henüz "belirsiz"dir; bu, ön denetimden bağımsız ve
önceki ölçümle uyumludur (entegrasyon notu: 1 dakikada sensör kararı 15–25 saatte, sonunda 3/3).

Doğru sonuç kalın. Donma için doğru "karar" **yok**tur: ikiz donmayı ayrı bir sinyalle bildirir,
trafoda bir değişiklik olmadığı için soğutma ya da sensör kayması demez.

**Karşılaştırma için, donma olmadan:** aynı 10 tohumda, sağlıklı veride 8 saatlik pencerelerde sıcak
nokta hatasının en büyüğü gece 0,2–2,8 K, öğleden sonra 0,7–5,4 K'dir. Donma sırasında kalan 2,1–2,5 K
bu normal aralığın içindedir.

## Bulgular

### Bulgu 1: Donma artık soğutma ya da sensör kayması sanılmıyor

Ön denetimsiz ikiz, donmayı her tohumda bir değişiklik saydı: 10 dakikalık adımda ilk karar çoğunlukla
"belirsiz" ya da "soğutma", 2 gün sonra "sensör" (gece donması) ya da "soğutma" (öğleden sonra ve
24 saat). 1 dakikalık adımda hepsi "soğutma". Ön denetimle 10 dakikada 9/10, 1 dakikada 3/3 hiç alarm
yok. 10 dakikadaki tek "soğutma" kararı donmadan bağımsızdır (Bulgu 4).

### Bulgu 2: Sıcak nokta donma sırasında da doğru kalıyor

Donan ölçüm ikize verilseydi ikiz, trafonun soğuduğunu ya da soğutmanın bozulduğunu varsayıp sıcak
noktayı 8–40 K yanlış hesaplayacaktı (öğleden sonra yük artarken ölçüm sabit kalır). Ön denetimle ikiz,
donma süresince yalnızca yük ve havayla hesaplıyor; hata 1,2–2,5 K, sağlıklı veriyle aynı düzeyde.

### Bulgu 3: Tespit yaklaşık 1 saatte; ilk tekrarlar ikize ulaşıyor

Donmanın ilk 0,4–1,3 saati, kanıt eşiğe ulaşana kadar ikize verilir. Karar nedensel olduğu için geriye
dönük silinmez; canlı kipte bu ölçümler SWAPP'a zaten yazılmıştır. Bu kısa sürede ikizin kayması küçüktür
(tablodaki hata bu süreyi de içerir). Daha erken tespit, eşiği düşürmeyi, yani yanlış alarm payını
artırmayı gerektirir; eğitimde görülen en büyük değerin iki katı kuralı korunmuştur.

Sağlıklı veride, donma dışında hiçbir ölçüm ayrılmadı: 10 dakikada 10 tohum × 6 gün, 1 dakikada 3 tohum
× 6 gün.

### Bulgu 4: Sağlıklı tohumlardan birinde ayrı bir yanlış alarm var

Tohum 5, sağlıklı veride olaydan 4,7 gün sonra "soğutma" kararı veriyor; ön denetimle ve onsuz aynı.
Bu, 4. raporun sağlıklı satırındaki "+5 gün: 1/10" ile aynı bulgudur, veri kalitesiyle ilgili değildir.
Olası nedeni, eğitim penceresinin (8 gün) mevsim içindeki yavaş değişimi tam taşımamasıdır. 6c
(kalibrasyonun aşırı güveni) ile birlikte ele alınacak.

> **Sonradan (6c, [7. rapor](07-mevsim.md)):** asıl neden ikizin kaçak kayıpları ayırmamasıydı. Yeni
> modelle bu yanlış alarm yok ve donma satırlarında ilk karar 10/10 "değişiklik yok".

## Sınırlar

- **Yalnızca tam tekrarı yakalar.** Veri toplayıcının son değeri tutması ya da sensörün kilitlenmesi
  böyle görünür. Ama kopuk bir PT100 ya da bozuk bir dönüştürücü sabit fakat titreyen (son hanede oynayan)
  bir değer verebilir; bu denetim onu yakalamaz. Böyle bir durumda tekrar yerine "beklenen değişime göre
  fazla durgunluk" ölçülmelidir. Benzeticideki donma tam tekrardır; fark 2. raporun tablosuna eklendi.
- **Çözünürlük 0,1 K varsayılıyor.** Farklı çözünürlüklü bir sensör için `StuckCheck.fit(...,
  resolution=...)` verilmelidir; yanlış çözünürlük, yayılımı ve eşiği bozar.
- **Yalnızca üst yağ.** Yük akımı ve hava sıcaklığı denetlenmiyor. Donan bir akım ölçümü, ikize "yük
  sabit" dedirtir; bu ayrı bir denetim ister.
- **Zaman damgası tutarlılığı ve bayatlama** bu denetimin dışında. Ölçüm gelmezse ikiz bunu zaten kesinti
  sayıyor; SWAPP da 5 dakikadan eski etiketleri "stale" gösteriyor.
- **Eğitimde donma olmamalı.** Eğitim penceresinde bir donma varsa yayılım ve eşik büyür, denetim
  körleşir. Eğitim penceresinin kendisi de bu denetimden geçirilebilir; henüz yapılmadı.

## Açık kalanlar

- 6b: açıklama belirsizken iki sıcak nokta kestiriminden yüksek olanın raporlanması (güvenli taraf).
- 6c: kış kalibrasyonunun güven aralığı gerçeği kapsamıyor.
- Titreyen donma, akım ve hava kanalları için denetim.
