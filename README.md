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

## Python modeli ve benzetici

Sayfanın yanında, fiziğin test edilmiş bir Python sürümü de var. Amaç, ikizi ölçümle besleyip
kalibre edebilmek ve ileride SWAPP'a taşıyabilmek. Amaç, varsayımlar ve yol haritası: [`docs/amac.md`](docs/amac.md).

| Klasör | İçerik |
|---|---|
| `plants/trf` | Yağlı trafo ısıl modeli (IEC 60076-7), yaşlanma, yük profilleri ve SWAPP arayüzlü benzetici |
| `plants/core` | SWAPP ile ortak sözleşme: ölçüm örneği, sinyal kataloğu, benzetim döngüsü |
| `tests` | Analitik çözüm, yakınsama, birimler, sayfa ile karşılaştırma ve SWAPP sözleşmesi testleri |
| `docs/dogrulama` | Doğrulama raporları |
| `notebooks` | Öğrenme defterleri: formüller elle, küçük örneklerle |
| `scripts` | Sayfadan karşılaştırma verisi üretme, doğrulama sayıları ve defteri yeniden kurma |

```sh
uv sync --group dev                                    # ortamı kur
uv run pytest                                          # testler
uv run ruff check .                                    # kod denetimi
uv run python -m scripts.validate_thermal              # doğrulama raporunun sayıları
node scripts/js-reference.mjs                          # sayfanın hesabından karşılaştırma verisi
SWAPP_DIR=../watt2work-swapp uv run pytest tests/test_swapp_contract.py   # SWAPP koduyla karşılaştır
uv sync --group notebook                               # defterler için
```

Bir gün benzetmek:

```python
from datetime import UTC, datetime, timedelta
from plants.core import run
from plants.trf import TransformerPlant

start = datetime(2026, 7, 1, tzinfo=UTC)
plant = TransformerPlant.preset("trf-a", start)
for sample in run(plant, start, start + timedelta(days=1), timedelta(minutes=10)):
    message = sample.to_swapp(source="sim", epoch="deneme")  # SWAPP telemetri mesajı
```

## Doğrulama

Kayıp tabloları, ısıl katsayılar, toleranslar ve DGA sınırları standartların önerilerine dayanan başlangıç değerleridir. Tasarım kararından önce güncel standart metinleri ve kendi test verilerinizle doğrulayın.

Python ısıl modelinin neyle, nasıl doğrulandığı ve sayfa ile arasındaki bilinen fark: [`docs/dogrulama/01-termal-model.md`](docs/dogrulama/01-termal-model.md).
