# transformer-twin

Trafo dijital ikizi. Tek bir HTML dosyası (`index.html`); tarayıcıda açılır, sunucu gerektirmez. 3B model için three.js internetten yüklenir.

İçerik geneldir: modeller ve değerler temsilidir, herhangi bir üreticinin ürününü anlatmaz.

## Ne yapar

- **Trafo tipi:** yağlı (hermetik ya da genleşme depolu, 25 kVA–16 MVA) ve kuru tip döküm reçine (muhafazalı ya da açık, 50 kVA–3,15 MVA), 36 kV'a kadar.
- **3B ikiz:** parçalar seçilir; görevi, ikizde izlenen değer, tipik arızası ve ilgili testi görünür. Dış, röntgen ve patlatılmış görünüm; ısı renkleri.
- **Tasarım ve kayıplar:** boşta ve yük kayıpları, verim eğrisi, Ecodesign (AB 548/2014 Kademe 2) uygunluğu, anma ve kısa devre akımları.
- **Isıl model ve yaşlanma:** günlük yük profiliyle sıcak nokta, üst yağ ya da ortalama sargı, yaşlanma hızı, izin verilen tepe yük. Yağlıda IEC 60076-7, kuru tipte IEC 60076-12 yaklaşımı.
- **Kademe ve gerilim:** şebeke gerilimi ve yüke göre AG gerilimi, en uygun kademe.
- **Gaz analizi (yağlı):** Duval üçgeni 1 ve IEEE C57.104-2008 Durum 1 sınırları; olası arıza yeri 3B modelde işaretlenir.
- **Durum izleme (kuru tip):** PT100, kısmi deşarj, ortam sınıfları.
- **Fabrika testi:** ölçülen kayıplar, uₖ, oran ve kısmi deşarj IEC 60076-1 toleranslarına göre kontrol edilir.

## Başka bir uygulamadan açmak

Adrese parametre eklenirse ikiz o trafoyla açılır:

| Parametre | Değerler | Örnek |
|---|---|---|
| `tip` | `yagli`, `kuru` | `tip=kuru` |
| `kva` | güç, kVA (en yakın standart güce yuvarlanır) | `kva=1600` |
| `yg` | YG gerilimi, kV (36'ya kadar) | `yg=34.5` |
| `yapi` | `hermetik`, `depolu`, `muhafazali`, `acik` | `yapi=acik` |

Örnek: `index.html?tip=kuru&kva=1600&yg=34.5&yapi=muhafazali`

## Doğrulama

Kayıp tabloları, ısıl katsayılar, toleranslar ve DGA sınırları standartların önerilerine dayanan başlangıç değerleridir. Tasarım kararından önce güncel standart metinleri ve kendi test verilerinizle doğrulayın.
