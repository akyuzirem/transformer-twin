# Doğrulama 6: Güvenli taraf kuralı

> **Kapsam:** `twin/trf/monitor.py` içinde `_verdicts` ve `_safe_side`; toplu ve canlı izleme aynı kuralı kullanır.
> **Sayılar:** `uv run python -m scripts.validate_safe_side` çıktısıdır (10 tohum, ~12 dakika).

## Sorun

4. raporun 3. bulgusu: yanlış açıklamanın bedeli simetrik değil.

- **Soğutma arızasını sensör kayması sanmak** gerçek ısınmayı "sensör hatası" diye çıkarmak demektir.
  Trafo ısınırken ikiz sakin görünür; sıcak nokta ortalama 2,9 K düşük çıkıyordu, %90 aralığı gerçeği
  ancak %22 kapsıyordu. Bu tehlikeli taraftır.
- **Sensör kaymasını soğutma arızası sanmak** sıcak noktayı birkaç kelvin yüksek gösterir. Bu yanlış ama
  güvenli taraftır: gereksiz bir saha kontrolüne yol açar, aşırı ısınmayı gizlemez.

Eski kural iki yönde de aynı eşiği (10:1) kullanıyordu. Açıklama belirsizken de soğutma filtresi
kullanılıyordu; bu, sensörün düşük okuduğu durumda sıcak noktayı düşük gösteriyordu.

## Kural

1. **Sensör kararı yöne göre.** Sensör açıklaması ölçümü aşağı düzeltecekse (sensör yüksek okuyor,
   b > 0), soğutmaya karşı **100:1** önde olmalıdır. Yukarı düzeltecekse (sensör düşük okuyor) 10:1 yeter.
   Soğutma kararı için eşik değişmedi (10:1): soğutma kararı sıcak noktayı yükseltir.
2. **Belirsizken sıcak olan.** Karar "belirsiz" iken iki açıklamanın sıcak nokta kestiriminden yüksek
   olanı raporlanır. %90 aralığı ikisinin birleşimidir: alt sınır düşük olanın alt sınırı, üst sınır yüksek
   olanın üst sınırı. Üst yağ, c ve b de raporlanan sıcak noktanın filtresinden gelir.

Panel, belirsizken sıcak noktanın bu kurala göre gösterildiğini yazar.

100:1 bir tasarım seçimidir, ölçülmüş bir değer değildir. Daha yüksek eşik, sensör yukarı kaydığında
"belirsiz" süresini uzatır (aşağıda bedeli).

## Sonuçlar (10 tohum, 10 dakikalık adım)

Olay 11. günde. Değerlendirme olaydan sonraki 5 gün. Karar sayıları sırasıyla yok / belirsiz / soğutma / sensör.
"Önce" aynı ikizin eski kuralla çalışmasıdır.

| Durum | Kural | +2 gün karar | +5 gün karar | Belirsiz geçen süre | Sıcak nokta hatası ort. (K) | %5'lik hata, en kötü tohum (K) | 2 K'den çok düşük görünen süre | %90 kapsama |
|---|---|---|---|---|---|---|---|---|
| Sağlıklı | önce | 10 / 0 / 0 / 0 | 9 / 0 / 1 / 0 | %0 | +0,04 | −3,33 | %3,6 | %100 |
| Sağlıklı | sonra | 10 / 0 / 0 / 0 | 9 / 0 / 1 / 0 | %0 | +0,04 | −3,33 | %3,6 | %100 |
| Soğutma %10 (2 günde) | önce | 0 / 0 / 10 / 0 | 0 / 0 / 10 / 0 | %10 | −0,01 | −3,44 | %4,0 | %99 |
| Soğutma %10 (2 günde) | sonra | 0 / 0 / 10 / 0 | 0 / 0 / 10 / 0 | %10 | −0,01 | −3,44 | %4,0 | %99 |
| Soğutma %5 (2 günde) | önce | 0 / 4 / 5 / **1** | 0 / 1 / 9 / 0 | %17 | −0,07 | −3,53 | %4,7 | %98 |
| Soğutma %5 (2 günde) | sonra | 0 / 5 / 5 / **0** | 0 / 1 / 9 / 0 | %24 | +0,01 | −3,40 | %3,8 | %100 |
| Sensör kayması +0,5 K/gün | önce | 0 / 1 / 0 / 9 | 0 / 0 / 0 / 10 | %16 | +0,15 | −3,21 | %3,1 | %100 |
| Sensör kayması +0,5 K/gün | sonra | 0 / 1 / 0 / 9 | 0 / 0 / 0 / 10 | %26 | +0,24 | −3,05 | %2,9 | %100 |
| Sensör kayması −0,5 K/gün | önce | 0 / 2 / 4 / 4 | 0 / 0 / 0 / 10 | %20 | −0,34 | −3,83 | %7,9 | %92 |
| Sensör kayması −0,5 K/gün | sonra | 0 / 2 / 4 / 4 | 0 / 0 / 0 / 10 | %20 | −0,17 | −3,83 | %5,5 | %97 |

### Soğutma %5'te yanlışlıkla "sensör" denen tohumlar

Eski kuralla 3 tohum, olaydan sonraki 5 günün bir kısmında soğutma arızasına "sensör kayması" dedi:

| Tohum | "Sensör" denen süre, önce → sonra | O sürede sıcak nokta hatası ort., önce (K) | En kötü hata, önce → sonra (K) |
|---|---|---|---|
| 2 | %56 → %4 | −0,33 | −1,21 → −1,14 |
| 6 | %2 → %0 | −0,28 | −0,49 → −0,10 |
| 9 | %15 → %0 | **−2,65** | **−5,22 → −4,22** |

Toplamda soğutma arızasının "sensör" sanıldığı süre %7,3'ten %0,4'e indi. Tohum 2'de kalan %4 bu tohumda
sensör açıklamasının 100:1'i de aştığı kısa bir dönemdir.

## Bulgular

### Bulgu 1: Tehlikeli yöndeki yanlış karar neredeyse kalktı

Kural, tasarlandığı durumda işe yarıyor: soğutma arızasının sensör kayması sanılması 10'da 3 tohumdan
1'e, süre olarak %7,3'ten %0,4'e indi. En kötü tohumda (9) sıcak nokta o sırada ortalama 2,65 K düşük
görünüyordu; artık bu dönem yok.

### Bulgu 2: Aşağı kayan sensörde sıcak nokta artık daha az düşük görünüyor

Sensör düşük okurken ve açıklama henüz belirsizken eski kural soğutma filtresini, yani düşük okumayı
kullanıyordu. Şimdi sıcak olan kestirim seçiliyor: 2 K'den çok düşük görünen süre %7,9'dan %5,5'e indi,
%90 kapsama %92'den %97'ye çıktı.

### Bulgu 3: Bedeli, yukarı kayan sensörde daha uzun "belirsiz" süre

Sensör yukarı kaydığında karar daha güçlü kanıt bekliyor: belirsiz süre %16'dan %26'ya çıktı. Bu sürede
sıcak nokta yüksek tarafta gösteriliyor (ortalama hata +0,15'ten +0,24 K'e). 2 ve 5 gün sonraki kararlar
değişmedi (9/10 ve 10/10 sensör). Gereksiz bir saha kontrolü, gizlenen bir aşırı ısınmadan ucuzdur.

### Bulgu 4: Kalan düşük kestirim karar kuralından değil

Sağlıklı veride de sıcak nokta zamanın %3,6'sında 2 K'den çok düşük görünüyor; en kötü tohumun %5'lik
hatası −3,3 K. Bu, karardan bağımsız olarak sıcak nokta modelinin kendi hatasıdır (sıcak nokta
ölçülmüyor; 2. rapor, Bulgu 2). Güvenli taraf kuralı bunu düzeltmez. Sıcak nokta aralığının gerçeği
kapsayıp kapsamadığı 6c'de (kalibrasyonun aşırı güveni) ele alınacak.

## Sınırlar

- 100:1 eşiği maliyet varsayımına dayanır; sahada aşırı ısınmanın ve gereksiz kontrolün maliyetine göre
  ayarlanmalıdır.
- Kural iki açıklama arasında seçer. Kesin ayrım için bağımsız bir ikinci ölçüm gerekir: ikinci sensör
  ya da yerinde bir el termometresi okuması (4. rapor).
- Sağlıklı durumdaki tek yanlış alarm (tohum 5, olaydan 4,7 gün sonra "soğutma") bu kuraldan
  etkilenmez; 5. rapordaki Bulgu 4 ile aynıdır.

> **Sonradan (6c, [7. rapor](07-mevsim.md)):** ikiz kaçak kayıpları ayırınca soğutma arızasının
> "sensör" sanıldığı durum kuralsız da ortaya çıkmıyor. Kural yine yerinde; sınama yeni modelle
> yeniden çalıştırıldı.
