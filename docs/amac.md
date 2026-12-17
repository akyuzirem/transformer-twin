# Trafo ikizinin amacı

> **Durum:** ilk sürüm. Hedefler ve varsayımlar ilerledikçe güncellenir; değişiklikler bu dosyada tutulur.

## Hangi kararı destekler?

İkiz bir trafonun **ısıl durumunu ve yalıtım ömrünü** izler. Yanıtlamak istediği sorular:

1. **Bu yükte trafo ne kadar ısınır, sınırları aşar mı?** Kısa süreli aşırı yüklenmeye izin verme kararı.
2. **Yalıtım ömrü ne hızla harcanıyor?** Bakım ve yenileme planı.
3. **Bu profil ve havada izin verilen en yüksek yük nedir?** Kapasite ve yeni yük bağlama kararı.
4. **Ölçülen sıcaklık, beklenenden neden farklı?** Soğutma sorunu, sensör hatası, beklenmeyen kayıp. Bu soru kalibrasyon ve fark analizinden sonra yanıtlanabilir (5. ve 6. adım).

## Hangi büyüklük, hangi doğrulukla?

| Büyüklük | Nereden gelir | Hedef doğruluk | Gerekçe |
|---|---|---|---|
| Üst yağ sıcaklığı θo | Ölçülür (termometre cebi, PT100) | ±2 K (kalibrasyondan sonra) | Sensör belirsizliği yaklaşık ±1 K; modelin ondan çok daha kaba olmaması gerekir |
| Sıcak nokta θh | Hesaplanır | ±5 K | Dağıtım trafolarında doğrudan ölçülmez; fiber optik ölçüm olmadan doğrulanamaz |
| Bağıl yaşlanma V | Hesaplanır (θh'den) | 0,56–1,8 kat | V her 6 K'de ikiye katlanır; θh'deki ±5 K belirsizlik 2^(±5/6) katına denk gelir |
| Yük faktörü K | Ölçülür (akım) | ±%1 | Akım trafosu sınıfı |

Bu hedefler benzeticiye karşı sınandı ([3. doğrulama raporu](dogrulama/03-kalibrasyon.md)): kalibrasyondan sonra üst yağda en büyük hata 0,68 K, sıcak noktada 4,2 K. Gerçek ölçüme karşı henüz sınanmadı.
Yaşlanmadaki geniş aralık modelin bir kusuru değil, üstel bağıntının doğal sonucu: kararlar tek bir
sayıya değil bir aralığa dayanmalı.

## Zaman ölçekleri

| Süreç | Zaman sabiti | Sonuç |
|---|---|---|
| Sargı ısınması | 4–10 dk (`τw`) | Hesap adımı 1 dk |
| Yağ ısınması | 3–4 saat (`τo`) | Günlük döngüde gecikme belirgin |
| Yalıtım yaşlanması | yıllar | Günlük kayıplar toplanarak izlenir |

Benzetici içeride 1 dakikalık adımla ilerler, dışarıya 10 dakikada bir rapor verir. SWAPP'taki tesis
benzeticileri de 10 dakikalık adım kullanır.

## Varsayımlar ve geçerlilik sınırları

- **Yalnızca yağlı ONAN trafo.** Kuru tip ve ONAF/OFAF soğutma Python modelinde henüz yok (sayfada var).
- **Isıl katsayılar** (x, y, k11, k21, k22, τo, τw) IEC 60076-7'nin ONAN için önerdiği değerlerdir.
  **Δθor ve Hgr** bu projenin varsayımıdır; gerçek değerler trafonun ısınma deneyinden gelir.
- **Kayıplar** AB 548/2014 Kademe 2 azami değerleridir. Gerçek trafonun kayıpları genelde daha düşüktür.
- **Yük ve hava profilleri temsilîdir**, ölçülmüş değildir.
- Modelde **yok:** güneş ışınımı, kapalı köşk içinde çalışma (ortam düzeltmesi), harmoniklerin ek
  kayıpları, kademe konumunun kayıplara etkisi, yağ özelliklerinin yaşla değişmesi.
- **Geçerlilik aralığı:** K ≤ 1,5 ve θh ≤ 140 °C. Bu aralığın dışında, örneğin yağda kabarcık oluşma
  riskinin başladığı sıcaklıklarda, model sonuçları güvenilir değildir.

## Mimari: benzetici ve ikiz

Bilimsel olarak iki ayrı parça vardır:

1. **Benzetici ("gerçek dünya"):** ölçüm üretir. Ayrıntılı fizik, ikizin bilmediği parametre sapmaları,
   sensör gürültüsü ve etiketli arızalar içerir (`plants/trf`).
2. **İkiz ("kestirim ve karar"):** ölçümü okur, kendi daha sade modelini ona oturtur, görünmeyeni
   kestirir ve karar üretir.

İkiz, ürettiği veriyi kendi modeliyle ürettiği bir benzeticiyle sınanırsa her zaman "mükemmel" çıkar.
Bu döngüsel hatadan kaçınmak için iki parça ayrı tutulur. Benzeticinin ikizden farkları
`docs/dogrulama/02-benzetici.md` içinde listelidir.

Telemetride yalnızca sahada ölçülebilenler vardır: hava sıcaklığı, AG akımı, üst yağ sıcaklığı. Sıcak nokta
ve yaşlanmanın gerçek değerleri, arıza etiketleri gibi yalnızca değerlendirme için tutulur.

## SWAPP uyumu

Proje bu depoda gelişir, ama SWAPP'a taşınabilecek biçimde yazılır:

- `plants/trf`, SWAPP'taki `plants/hes`, `plants/res` ve `plants/jes` ile aynı arayüzü kullanır:
  `step(at, dt) → list[Sample]`, `preset(site, start, seed)` ve `catalog()`.
- `plants/core` SWAPP'ın `plants/core` modülüyle aynı alanlara ve mesaj biçimine sahiptir.
  `tests/test_swapp_contract.py` bunu SWAPP'ın kendi koduyla karşılaştırır.
- Mesajlar `swapp/v1/{site}/in/{source}/telemetry` konusuna gidecek biçimdedir; zaman UTC'dir.
- **Veri SWAPP'a kod değişikliği olmadan girer:** `transformer` türü kurulum paketiyle
  (`swapp/trafo-paket.json`) kaydedilir, ölçümler `scripts/swapp_send.py` ile gönderilir. Yerel
  SWAPP'ta denendi: [`docs/swapp-entegrasyon.md`](swapp-entegrasyon.md).
- **Benzeticiyi SWAPP'ın içine taşımak istenirse:** `plants/trf` klasörü taşınır, `plants/sites.py`
  içine `trf` tesis tipi eklenir. Bu SWAPP'a açılacak bir PR'ın işidir ve birleştirme kararı
  SWAPP'ın sahibine aittir.

## Yol haritası

| Adım | İş | Durum |
|---|---|---|
| 0 | Amaç belgesi | Bu belge |
| 1 | Fiziği doğrulama | İlk paket: analitik çözüm ve sayfa ile karşılaştırma tamam; standart örneği bekliyor |
| 2 | Sinyal kataloğu | Tamam: telemetride yalnızca ölçülen üç sinyal (`TransformerPlant.catalog`) |
| 3 | Benzetici: sapmalar, gürültü, etiketli arızalar | Tamam; sensör ve arıza değerleri araştırma sonuçlarıyla güncellenecek |
| 4 | Veri hattı: SWAPP'ın yerel kurulumuna gönderme | Tamam (yerelde): ölçümler gidiyor; ikiz telemetriyi SWAPP'tan okuyup sıcak nokta, yaşlanma, c, b ve "ne değişti?" kararını geri yazıyor, karara Explorer alarmı kurulabiliyor (`docs/swapp-entegrasyon.md`). SWAPP'ta yayımlanan panel köprüden okuyor (`swapp/panel`); gerçek zamanlı kipte benzetici ve ikiz dakikada bir yazıyor (`scripts/swapp_canli.py`) |
| 5 | Kalibrasyon ve durum kestirimi (en küçük kareler, Kalman filtresi) | Tamam: en küçük kareler kalibrasyonu ve sıcak nokta aralığı (3. rapor); Kalman filtresi, "soğutma mı, sensör mü?" ayrımı ve veri kesintisi (4. rapor) |
| 6 | Fizik + ML: yalnızca modelin açıklayamadığı fark üzerinde | |
| 7 | Şebeke ve EMS: GES, BESS ve trafo birlikte (pandapower, Pyomo) | |
| 8 | RL, MPC ile karşılaştırmalı | |
| 9 | AI asistan: bilgi katmanı üzerinde RAG | |

**İleride uygulama senaryosu:** telekom sahası. Aynı çekirdekle bir baz istasyonu sahası
benzetilebilir: GES, yedek akü, doğrultucu ve -48 V bara, dizel jeneratör. EMS bu durumda
"yedekleme süresini koruyarak enerji maliyetini düşür" problemini çözer.

## Çalışma yöntemi

Her konu aynı döngüden geçer:

1. **Öğren:** standardın ilgili bölümü, ders kitabı ya da makale.
2. **Elle hesapla:** `notebooks/` altındaki defterde, küçük sayılarla.
3. **Kodla:** test edilmiş bir modül.
4. **Doğrula:** bir referansla karşılaştır; analitik çözüm, standart örneği ya da bağımsız bir kütüphane olabilir.
5. **Yaz:** `docs/dogrulama/` altında sonuç, varsayımlar ve sınırlar.
