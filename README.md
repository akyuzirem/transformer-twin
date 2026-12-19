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

### Saha izleme (GES)

3B görünümün üstündeki **Saha izleme** düğmesi, SWAPP'taki Konya GES'in üç istasyon trafosunu açar.
Sahada her inverter istasyonu ikizinin kararına göre renklenir: yeşil değişiklik yok, sarı belirsiz ya da
sensör donmuş, kırmızı soğutma bozuluyor ya da sensör kayıyor. Bir istasyona dokunulunca trafonun 3B
modeli kayda bağlı açılır. Sıcak nokta ve yağ sıcaklığı modelin üzerinde renkle görünür, kararın gösterdiği
parça (soğutma için oluklu duvarlar, sensör için yağ termometresi) işaretlenir. Zaman çubuğu kaydın
tamamında gezinir; altındaki şerit seçili trafonun kayıt boyunca aldığı kararları gösterir.

Kayıt `swapp/ges_kaydi.js` dosyasıdır ve SWAPP'ın oynattığı kayıtla aynıdır:
`uv run python -m scripts.swapp_export swapp/ges_kaydi.js`. Sayfa kaydı yalnız oynatır; ikizin sonuçları
kayıt üretilirken, cevap anahtarı görülmeden hesaplandı. Doğrudan açmak için: `index.html?izleme=ges&trafo=2`.

Aynı betik İç Anadolu BESS'in dört blok trafosunun (3150 kVA) kaydını da üretir. Bu kayıt SWAPP içindir;
sayfada BESS görünümü yoktur:
`uv run python -m scripts.swapp_export --saha bess <SWAPP>/ops/demo/bess_transformer_traces.json`.

## Python modeli ve benzetici

Sayfanın yanında, fiziğin test edilmiş bir Python sürümü de var. Amaç, ikizi ölçümle besleyip
kalibre edebilmek ve ileride SWAPP'a taşıyabilmek. Amaç, varsayımlar ve yol haritası: [`docs/amac.md`](docs/amac.md).

| Klasör | İçerik |
|---|---|
| `plants/trf` | Yağlı trafo ısıl modeli (IEC 60076-7), yaşlanma, yük profilleri; sensörleri, sapmaları ve arızalarıyla SWAPP arayüzlü benzetici |
| `twin/trf` | İkiz: telemetriyi okur, üst yağ parametrelerini kalibre eder, Kalman filtresiyle durumu izler ve "soğutma mı, sensör mü?" sorusunu tartar, sıcak noktayı belirsizlik aralığıyla kestirir; `monitor.py` bunları birleştirip SWAPP'a gidecek sinyallere çevirir (numpy, scipy) |
| `plants/core` | SWAPP ile ortak sözleşme: ölçüm örneği, sinyal kataloğu, ilişkili gürültü, senaryolar, benzetim döngüsü |
| `tests` | Analitik çözüm, yakınsama, birimler, sayfa ile karşılaştırma ve SWAPP sözleşmesi testleri |
| `docs/dogrulama` | Doğrulama raporları |
| `notebooks` | Öğrenme defterleri: formüller elle, küçük örneklerle |
| `scripts` | Sayfadan karşılaştırma verisi üretme, doğrulama sayıları ve defteri yeniden kurma |

```sh
uv sync --group dev                                    # ortamı kur
uv run pytest                                          # testler
uv run ruff check .                                    # kod denetimi
uv run python -m scripts.validate_thermal              # 1. doğrulama raporunun sayıları
uv run python -m scripts.validate_simulator            # 2. doğrulama raporunun sayıları
uv run python -m scripts.validate_calibration          # 3. doğrulama raporunun sayıları (birkaç dakika)
uv run python -m scripts.validate_kalman               # 4. doğrulama raporunun sayıları (yaklaşık 10 dakika)
node scripts/js-reference.mjs                          # sayfanın hesabından karşılaştırma verisi
SWAPP_DIR=../watt2work-swapp uv run pytest tests/test_swapp_contract.py   # SWAPP koduyla karşılaştır
uv sync --group notebook                               # defterler için
```

Yerel bir SWAPP'a ölçüm ve ikiz çıktısı göndermek (toplu ya da gerçek zamanlı), paneli SWAPP'ta yayımlamak için: [`docs/swapp-entegrasyon.md`](docs/swapp-entegrasyon.md).

Arızalı bir dönem benzetmek:

```python
from datetime import UTC, datetime, timedelta
from plants.trf import TransformerPlant, simulate
from plants.trf.demo import demo_faults, demo_scenarios

start = datetime(2026, 7, 1, tzinfo=UTC)
plant = TransformerPlant.preset("trf-a", start, seed=1, faults=demo_faults(start))
r = simulate(plant, start, start + timedelta(days=12), timedelta(minutes=10), demo_scenarios(start))
messages = [s.to_swapp(source="sim", epoch="deneme") for s in r.samples]  # SWAPP telemetrisi
r.truth  # gerçek sıcak nokta, yaşlanma, soğutma çarpanı: cevap anahtarı
r.labels  # arıza ve senaryo etiketleri
```

Benzetici "gerçek dünya"dır: parametreleri ikizin bilmediği değerlerle sapar, sensörleri kusurludur.
Telemetride yalnızca ölçülebilen üç sinyal vardır. Ayrıntı: [`docs/dogrulama/02-benzetici.md`](docs/dogrulama/02-benzetici.md).

İkizi sağlıklı bir dönemle kalibre edip sıcak noktayı kestirmek (yukarıdaki arızalı dönemle kalibre
etmek arızayı "normal" diye öğretir, bkz. 3. rapor):

```python
from twin.trf import HotSpotPrior, calibrate, estimate_hot_spot, observations

plant = TransformerPlant.preset("trf-a", start, seed=1)  # arızasız
r = simulate(plant, start, start + timedelta(days=12), timedelta(minutes=10))
obs = observations(r.samples, plant.rating.lv_current)  # yalnızca telemetri
cal = calibrate(obs.window(start + timedelta(days=2), start + timedelta(days=10)), plant.nominal_params)
cal.table()  # (ad, kestirim, %90 alt, %90 üst): Δθor ve τo
hs = estimate_hot_spot(obs, cal, HotSpotPrior())  # hs.low, hs.median, hs.high
```

Sonuçlar ve sınırları: [`docs/dogrulama/03-kalibrasyon.md`](docs/dogrulama/03-kalibrasyon.md).

Kalibrasyondan sonra Kalman filtresiyle izlemek: her ölçümde üst yağı günceller, soğutma ve sensör
açıklamalarını yarıştırır.

```python
from twin.trf import HYPOTHESES, KalmanTuning, log_likelihood, run_filter, tune_oil_noise

train = obs.window(start + timedelta(days=2), start + timedelta(days=10))
q = tune_oil_noise(cal.model, train)  # model hatası, sağlıklı veride NIS = 1 olacak biçimde
kf = run_filter(cal.model, obs, KalmanTuning(oil_per_day=q))  # kf.top_oil, kf.top_oil_std, kf.nis
scores = {
    name: log_likelihood(run_filter(cal.model, obs, KalmanTuning(**{**t.__dict__, "oil_per_day": q}))).sum()
    for name, t in HYPOTHESES.items()
}  # sağlıklı / soğutma / sensör: veriyi hangisi daha iyi açıklıyor?
```

Sonuçlar ve sınırları: [`docs/dogrulama/04-kalman.md`](docs/dogrulama/04-kalman.md).

Filtreden önce bir veri kalitesi ön denetimi çalışır: donan üst yağ sensörünün tekrarlarını, modelin
beklediği değişime göre ayırır ve ikize vermez. `Monitor.fit` bunu kendisi kurar; ayrılan anlar
`Assessment.excluded` içindedir, SWAPP'a `oil_sensor_stuck` olarak yazılır. Sonuçlar:
[`docs/dogrulama/05-veri-kalitesi.md`](docs/dogrulama/05-veri-kalitesi.md).

Karar güvenli tarafta kalır: açıklama belirsizken iki sıcak nokta kestiriminden yüksek olanı raporlanır;
sıcak noktayı düşürecek bir "sensör kayması" kararı 10:1 yerine 100:1 kanıt ister. Sonuçlar:
[`docs/dogrulama/06-guvenli-taraf.md`](docs/dogrulama/06-guvenli-taraf.md).

İkiz mevsimden etkilenmez: yük kaybını direnç ve kaçak kayıp olarak ayırır (pay deney raporundan:
`Monitor.fit(..., stray=...)`, yoksa %10). Bir değişiklik ancak pratikte önemliyse olay sayılır:
soğutma anma yükünde üst yağı en az 1 K, sensör en az 0,3 K değiştirmeli. Kalibrasyon aralıkları
sensörün sınıf bandını ve kaçak kayıp payının belirsizliğini de içerir. Sonuçlar:
[`docs/dogrulama/07-mevsim.md`](docs/dogrulama/07-mevsim.md).

İkiz tek bir trafoya göre ayarlı değildir: trafo yalnızca etiketiyle (güç, AG gerilimi; kayıplar yoksa
standart tablodan, `Rating.standard`) tanıtılır, ikiz gerisini verisinden öğrenir. 400–3150 kVA, konut,
sanayi, güneş ve düz yük, yaz ve kış, az ve aşırı yükte aynı ayarla denendi:
[`docs/dogrulama/08-genel-trafo.md`](docs/dogrulama/08-genel-trafo.md). Taramayı çok çekirdekli bir
makinede koşturmak için: `uv run python -m scripts.validate_general --tohum 10 --is 12`.

Batarya depolama tesisinde bloğu şebekeye bağlayan trafo da denendi. Bu trafonun yükü günde iki tepe yapar
(gündüz şarj, gece deşarj) ve arada iki kez durur. İkiz bu yükte de aynı ayarla çalışıyor:
[`docs/dogrulama/09-batarya-trafosu.md`](docs/dogrulama/09-batarya-trafosu.md).

## Doğrulama

Kayıp tabloları, ısıl katsayılar, toleranslar ve DGA sınırları standartların önerilerine dayanan başlangıç değerleridir. Tasarım kararından önce güncel standart metinleri ve kendi test verilerinizle doğrulayın.

Python ısıl modelinin neyle, nasıl doğrulandığı ve sayfa ile arasındaki bilinen fark: [`docs/dogrulama/01-termal-model.md`](docs/dogrulama/01-termal-model.md).
