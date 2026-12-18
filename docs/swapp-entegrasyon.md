# SWAPP'a veri gönderme (adım 4)

Bu not, trafo benzeticisinin ölçümlerinin SWAPP'a nasıl girdiğini anlatır. Hepsi **yerel bir SWAPP
kurulumunda** denendi. Canlı bir sunucuya hiçbir şey gönderilmedi. SWAPP koduna dokunulmadı.

## Kısa sonuç

- Trafo için SWAPP'ta kod değişikliği gerekmiyor. Ekipman türü (`sw_asset.kind`) serbest metin.
  `transformer` türü kurulum paketiyle kaydedilir.
- Ölçümler SWAPP'ın mevcut veri kabul yolundan girer. Mesaj alanları `Sample.to_swapp` ile birebir
  aynı. Bunu `tests/test_swapp_contract.py` SWAPP'ın kendi koduyla karşılaştırarak denetler.
- Aynı veri ikinci kez gönderilince yeni satır açılmaz; SWAPP kayıtları `duplicate` olarak sayar.
- SWAPP'tan geri okunan 12 günlük veriyle yapılan kalibrasyon, veriyi doğrudan benzeticiden alan
  kalibrasyonla aynı sonucu verdi. İkizin SWAPP üzerinden çalışabileceğini gösteriyor.
- Explorer'da tanımlanan basit bir eşik alarmı (üst yağ > 50 °C) aşırı yük sırasında açıldı.
  Sıcaklık eşiğin altına inince kendiliğinden kapandı.

## Veri nasıl kabul ediliyor

1. **Kurulum paketi.** SWAPP açılırken `SWAPP_PACKAGE_FILE` dosyasındaki varlıkları (saha, ekipman)
   ve kaynakları kaydeder. Bir kaynak yalnızca paketinde adı geçen ekipmanlara veri yazabilir.
   Paket [`swapp/trafo-paket.json`](../swapp/trafo-paket.json) dosyasında, kod ile aynı olduğunu bir
   test denetler. Gizli bilgi içermez.

   | Varlık | Tür | Sinyaller |
   |---|---|---|
   | `trf-a` | `site` | |
   | `transformer-1` | `transformer` | `load_current`, `top_oil_temperature` |
   | `ambient-1` | `weather` | `air_temperature` |

   Kaynak `trf-sim`, iki ekipmana da yetkilidir.

2. **Gönderim.** `POST /api/v1/ingest/measurements`, gövde `{"records": [...]}`.
   - Bir istekte en çok 1000 kayıt olur. Bir istekteki kayıtların hepsi tek sahaya ve tek kaynağa aittir.
   - Kimliği SWAPP'ın önündeki vekil sunucu iki başlıkla verir. `X-SWAPP-Proxy-Token` paylaşılan jetondur.
     `X-SWAPP-Client-CN` ise `<saha>.<kaynak>` biçimindedir, örneğin `trf-a.trf-sim`.
   - Yanıtta her kayıt için bir makbuz döner. Sonuç `accepted`, `duplicate` ya da `conflict` olur.
   - Yeni bir sinyal adı ilk geldiğinde Explorer'da etiketi kendiliğinden açılır.

3. **Okuma.** `POST /api/v1/series/query` oturum ister (`/api/v1/session/login`). Saha, ekipman,
   sinyal ve zaman aralığı verilir.

## Gönderici

`plants/trf/swapp.py` yalnızca standart kütüphaneyi kullanır. İçinde üç parça var:

- `package`: kurulum paketini kurar.
- `batches`: mesajları 1000'lik gruplara böler.
- `send`: istekleri gönderir ve makbuzları sayar.

Komut satırı:

```bash
# 1. Paketi yaz (depodaki dosya zaten güncel)
uv run python -m scripts.swapp_send paket swapp/trafo-paket.json

# 2. Ölçümleri gönder: adres ve jeton ortamdan okunur, komut satırına ya da depoya yazılmaz
export SWAPP_URL=http://127.0.0.1:8010 SWAPP_PROXY_TOKEN=...
uv run python -m scripts.swapp_send gonder --baslangic 2026-12-01 --gun 14 --ortam 2 --asiri-yuk 9
```

Seçenekler:

- `--ortam` kış için ortalama dış havayı değiştirir. Önayar 25 °C'dir, aralık ayı için gerçekçi değildir.
- `--asiri-yuk GUN` o gün akşam 6 saat 1,4 kat yük ekler.
- `--sogutma GUN` o günden başlayıp 2 günde ısıl direnci %10 artırır.
- `--epoch` aynı veriyi ayrı bir deneme olarak göndermeye yarar.

## Yerel SWAPP nasıl kuruldu

SWAPP normalde veritabanını Docker ile açar (`scripts/pilot-db`). Bu ortamda Docker çalışmadığı için
iki ayrı PostgreSQL 16 kümesi elle açıldı: ana veritabanı ve olay günlüğü. SWAPP bunlarla
`SWAPP_MODE=pilot` olarak çalıştı. Kullanılan ayarlar şunlardır:

- `SWAPP_DATABASE_URL`, `SWAPP_JOURNAL_URL`
- `SWAPP_SITE_ID=trf-a`, `SWAPP_PACKAGE_FILE`
- `SWAPP_PROXY_TOKEN`, oturum sırrı ve pilot parolaları

Parolalar ve jeton depoda değil, yerel ve yalnızca sahibinin okuyabildiği bir dosyadadır.

## Fark edilenler

- **Explorer alarm kuralları yalnızca kural tanımlandıktan sonra gelen ölçümlere bakar.** Geçmişe dönük
  veri yüklenip sonra kural kurulursa alarm açılmaz. Alarm denemesi için kural önce kuruldu, veri sonra
  gönderildi.
- **Explorer, 5 dakikadan eski son ölçümü "bayat" (stale) sayar.** Geçmiş günlerin verisi Trend
  ekranında görünür, ama etiket sağlığı "bayat" görünür. Canlı görünen bir demo için gönderici
  ölçümleri gerçek zamanda (ya da hızlandırılmış ama "şimdi"ye yakın) göndermelidir. Bu sonraki iş.
- SWAPP'ın filo haritası ve Atlas ekranı yalnızca üretim birimlerini gösterir. Trafo ve ikizin
  sinyalleri Explorer ve Trend ekranlarında görünür. Ayrı bir trafo paneli sonraki iştir.

## İkizin çıktıları (4d)

İkiz SWAPP'a ikinci bir kaynak olarak bağlanır: `trf-twin`. Paketteki yetkisi yalnızca
`transformer-1`dir. Çalışma sırası:

1. Telemetriyi SWAPP'tan okur (`series/query`, oturumla). Benzeticiye ya da cevap anahtarına dokunmaz.
   Trafodan bildiği tek şey etiket bilgileridir: anma akımı ve anma ısıl parametreleri.
2. Sağlıklı olduğu bilinen pencerede ayarlanır (`twin/trf/monitor.py`, `Monitor.fit`). Ayarlananlar:
   - kalibrasyon,
   - model hatası,
   - yeniliklerin ilintisi,
   - trafoya özgü tespit eşiği,
   - veri kesintisi hatası.
3. Sonraki günleri izler (`Monitor.assess`) ve her ölçüm anı için aşağıdaki sinyalleri geri yazar.

| Sinyal | Birim | Ne |
|---|---|---|
| `twin_top_oil_temperature` | °C | İkizin üst yağ kestirimi, sensör hatası ayıklanmış |
| `hot_spot_temperature` | °C | Sıcak nokta, medyan |
| `hot_spot_temperature_p05`, `_p95` | °C | Sıcak noktanın %90 aralığı |
| `relative_aging_rate` | pu | Bağıl yaşlanma hızı (1: anma koşulu) |
| `cooling_resistance_factor` | pu | Isıl direnç çarpanı c (1: kalibrasyondaki soğutma) |
| `oil_sensor_bias` | K | Üst yağ sensörünün kestirilen sapması b |
| `change_evidence_cooling`, `_sensor` | pu | Son 24 saatin kanıtı / tespit eşiği; 1'i aşınca tespit |
| `change_balance` | pu | Birikimli kanıt farkı (soğutma − sensör) / 10:1 karar eşiği; >1 soğutma, <−1 sensör |
| `change_verdict` | state | Ne değişti? 0 yok, 1 belirsiz, 2 soğutma, 3 sensör |
| `oil_sensor_stuck` | state | Üst yağ sensörü donmuş mu? 0 sağlam, 1 donmuş (o ölçüm ikize verilmedi) |

İkiz ayrıca panel grafiği için 15 dakikalık özetler yazar (aşağıda "15 dakikalık özetler").

Panelin tek bir tutarlı açıklama göstermesi için sıcak nokta, üst yağ, c ve b aynı filtreden gelir:

- Sensör açıklaması öndeyse sensör filtresinden; o zaman c = 1 olur.
- Aksi halde soğutma filtresinden; o zaman b = 0 olur.

Komut:

```bash
export SWAPP_URL=http://127.0.0.1:8010 SWAPP_PROXY_TOKEN=... SWAPP_USER=engineer SWAPP_PASSWORD=...
uv run python -m scripts.swapp_send gonder --baslangic 2026-12-01 --gun 16 --ortam 2 --sogutma 11 --epoch trf-demo-v2
uv run python -m scripts.swapp_send ikiz --baslangic 2026-12-01 --egitim 2 10 --bitis 16 --veri-epoch trf-demo-v2
```

### Yerel SWAPP'ta denenenler

Senaryo: kış (ortalama 2 °C). 11. günden itibaren soğutma 2 günde %10 bozuluyor.

| Deneme | Sonuç |
|---|---|
| İkiz telemetriyi SWAPP'tan okudu | 6912 ölçüm, 16 gün |
| İkizin çıktıları | 6 günde 864 an, 8640 değer; hepsi `accepted` |
| Ne değişti? | Bozulma başladıktan 10 saat sonra tespit; karar "soğutma", c = 1,099 (gerçek 1,10), b = 0 |
| İkizin kararına Explorer alarmı (`change_verdict > 0,5`) | Tespit anında açıldı, bozulma sürdüğü için açık kaldı |
| İlk denemede `change_verdict` birimi boştu | SWAPP isteği reddetti (boş birim kabul edilmez); hiçbir satır yazılmadı. Birim, SWAPP'taki diğer durum sinyalleri gibi `state` yapıldı |

Alarm denemesi için veri bugünden sonraya tarihlendi. Explorer kuralları yalnızca kural kurulduktan
sonraki zamanlı ölçümlere baktığı için bu gerekiyor (yukarıdaki bulgu).

## Panel

Panel [`swapp/panel/trafo-panel.html`](../swapp/panel/trafo-panel.html) dosyasıdır: tek dosya, dış kaynak yok.
SWAPP'ın **Artifacts** sayfasına sürümlü bir paket olarak yüklenir. Ayrı kökenli, kum havuzlu bir
iframe'de açılır ve ölçümleri SWAPP'ın Artifact köprüsünden (`swapp:series:query`) okur.

```bash
export SWAPP_URL=http://127.0.0.1:8010 SWAPP_USER=engineer SWAPP_PASSWORD=...
uv run python -m scripts.swapp_panel yukle --surum 0.3.0        # taslak + yayın incelemesi
uv run python -m scripts.swapp_panel onizleme onizleme.html     # SWAPP dışında açılan kopya
```

Panelde şunlar var:

- **Anlık değerler.** Yük (pu ve A), ölçülen ve ikizin üst yağı, sıcak nokta ve %90 aralığı, yaşlanma hızı.
- **Grafik.** Ölçülen ve ikizin üst yağı, sıcak nokta bandı, dış hava. İki görünüm:
  - **1 gün (15 dk):** ikizin 15 dakikalık özetleri, en son 100 pencere, yani yaklaşık 25 saat. Özet
    varsa panel bu görünümle açılır.
  - **Ayrıntı (1 dk):** ham ölçümler ve ikizin her anki çıktısı, en son 100 ölçüm.
- **Ne değişti?**
  - Kararın kendisi ve sahada ne kontrol edileceği.
  - Üst yağ sensörü donmuşsa uyarı: kaç dakikadır donuk olduğu ve ölçümlerin ikize verilmediği.
  - Tespit çubuğu: son 24 saatin kanıtı, trafoya özgü eşiğe göre, log ölçek.
  - Denge çubuğu: birikimli kanıt farkı, 10:1 karar eşiğine göre.
  - c, b ve dış hava.
- **Veri kalitesi.** Her sinyalin kaynağı, ölçüm sayısı, son ölçümü ve durumu.

Panel SWAPP'ın açık ya da koyu temasını ve Türkçe ya da İngilizce dil seçimini izler.

### Köprünün sınırları ve panelin bunlara uyumu

| Sınır (SWAPP `ArtifactFrame.vue`, `artifacts.py`) | Panelde |
|---|---|
| Sorgu yalnızca ekipman, sinyal ve son N ölçüm alır; N ≤ 100; tarih aralığı yok | "1 gün" görünümü 100 adet 15 dakikalık özeti (yaklaşık 25 saat) gösterir. "Ayrıntı" son 100 ölçümü gösterir: 1 dakikalık adımda 100 dakika, 10 dakikalık adımda yaklaşık 17 saat. Daha uzun geçmiş SWAPP Trend ekranındadır |
| Dakikada en çok 45 sorgu, aynı anda en çok 3 | 22 sinyal, 3'erli gruplar, dakikada bir yenileme |
| Yalnızca paketin istediği ekipmanlar (`transformer-1`, `ambient-1`) | Başka ekipman sorulmaz |
| İçerik güvenliği: `default-src 'none'`; yalnızca satır içi betik ve stil | Sistem yazı tipi; grafik satır içi SVG; dış istek yok (`tests/test_panel.py` denetler) |
| "En son" ölçüm, bütün denemeler arasından zamana göre seçilir | Aynı anın birden çok kaydı gelirse panel birini tutar. İleri tarihli deneme verisi varsa panel onu gösterir ve "ileri tarihli" uyarısı verir |

### 15 dakikalık özetler

Köprü sinyal başına en son 100 ölçümü verir. 1 dakikalık canlı adımda grafik yalnızca son 100 dakikayı
gösterebilirdi; bir günlük yük döngüsü görünmezdi. Bu yüzden ikiz, her 15 dakikalık pencere bitince bir
özet yazar. 100 özet yaklaşık 25 saattir.

| Sinyal | Neyin özeti | Toplama |
|---|---|---|
| `top_oil_temperature_15m` | Ölçülen üst yağ | ortalama |
| `twin_top_oil_temperature_15m` | İkizin üst yağı | ortalama |
| `hot_spot_temperature_15m` | Sıcak nokta medyanı | en yüksek |
| `hot_spot_temperature_p05_15m` | %90 aralığın alt ucu | en düşük |
| `hot_spot_temperature_p95_15m` | %90 aralığın üst ucu | en yüksek |
| `relative_aging_rate_15m` | Bağıl yaşlanma hızı | ortalama (pencerede biriken yaşlanma) |
| `ambient_temperature_15m` | İkizin kullandığı dış hava | ortalama |

Kurallar (`twin/trf/monitor.py`, `Summarizer`):

- **Pencere.** (son − 15 dk, son] aralığıdır, saat başına hizalıdır ve sonunun zamanıyla damgalanır.
  Sayaçlardaki dönem sonu damgası gibidir. Örneğin 10:15 özeti, 10:01–10:15 ölçümlerini kapsar.
- **Sıcak nokta.** Pencerenin en yükseği alınır, ortalaması değil. Sınır ve yaşlanma tepeye bağlıdır;
  ortalama kısa bir tepeyi gizlerdi. Aralığın uçları da pencerenin tamamını kapsar.
- **Ne zaman yazılır.** Pencere, sonundaki ya da sonrasındaki ilk ölçüm gelince kapanır. Yarım pencere
  gönderilmez. Canlı kipte geçmiş ve canlı döngü aynı özetleyiciyi sürdürür; yarım kalan pencere
  sonradan tamamlanır. Toplu gönderimde son yarım pencere gönderilmez.
- **Kesinti.** Ölçüm gelmeyen pencereler için değer uydurulmaz; grafikte boşluk kalır.
- **Donmuş sensör.** Donmuş sayılan ölçümler ikize verilmediği için özete de girmez.
- **Ekipman.** Dış hava özeti de `transformer-1` üzerine yazılır. İkizin (`trf-twin`) yazma yetkisi
  yalnızca bu ekipmandadır. Değer, ikizin hesapta kullandığı havadır.

Parça parça gelen değerlendirmelerden çıkan özet, tek seferde hesaplanan özetle aynıdır
(`tests/test_summary.py`).

### Denge sinyali

İlk sürümde panel iki açıklamanın kanıtını ayrı ayrı gösteriyordu. Soğutma bozulunca ikisi de
"sağlıklı"dan çok daha iyi uyduğu için ikisi de eşiği yüzlerce kat aşıyordu (575× ve 537×). Kararı
belirleyen fark ise görünmüyordu. Bu yüzden ikize `change_balance` eklendi: birikimli kanıt farkı
(soğutma − sensör), 10:1 karar eşiğine bölünmüş. 1'den büyükse soğutma, −1'den küçükse sensör.

### Yerel SWAPP'ta denenenler

Senaryo: 16 günlük kış verisi, bugüne kadar uzanıyor; 11. günden itibaren soğutma bozuluyor.

| Deneme | Sonuç |
|---|---|
| Panel SWAPP'a yüklendi ve yayımlandı | 0.1.0 → 0.3.0; SWAPP "Veri köprüsü bağlı" gösterdi |
| Köprüden okunan 14 sinyal | Hepsi 100'er ölçüm, son ölçüm aynı an, durum "İyi" |
| Ne değişti? | "Soğutma bozuluyor"; tespit eşiğin 575 katı, denge soğutma lehine karar eşiğinin 272 katı, c 1,101, b 0 |
| Açık ve koyu tema, Türkçe | Ekran görüntüleriyle kontrol edildi; tarayıcı konsolunda hata yok |
| İkizi denge sinyaliyle tekrar çalıştırma | Önceki 8640 değer `duplicate`, yalnızca yeni 864 değer eklendi |
| SWAPP dışı önizleme | Gömülü 1400 ölçümle açıldı; "SWAPP dışında: önizleme verisi" etiketiyle |

Panelin yayımlanması için yerel SWAPP'a iki ayar eklendi: pilot imza anahtarı ve ayrı artifact kökeni
(`localhost`). SWAPP'ın `scripts/pilot-db` betiği de aynı ikisini ekliyor.

## Gerçek zamanlı gönderim

[`scripts/swapp_canli.py`](../scripts/swapp_canli.py) benzeticiyi ve ikizi "şimdi"ye bağlar:

1. **Geçmiş.** Benzetici son 12 günü üretip gönderir.
2. **Ayar.** İkiz bu geçmişi SWAPP'tan okur, 2.–10. günlerde ayarlanır ve 10. günden bu yana olanı değerlendirir.
3. **Canlı döngü.** Her dakika sırayla:
   - benzetici o anın ölçümlerini gönderir,
   - ikiz yeni ölçümleri SWAPP'tan okur,
   - kaldığı yerden sürer ve çıktılarını gönderir.

```bash
export SWAPP_URL=http://127.0.0.1:8010 SWAPP_PROXY_TOKEN=... SWAPP_USER=engineer SWAPP_PASSWORD=...
uv run python -m scripts.swapp_canli --adim-dk 1 --sogutma-saat 0.25 --rampa-saat 2 --kat 1.15
```

### İkiz parça parça nasıl hesaplıyor

Her dakika baştan hesaplasaydı, her adımın süresi çalışma süresiyle büyürdü. Bu yüzden:

- **Kalman filtresi kaldığı yerden sürer.** `run_filter(..., state=, start=)` kullanılır. Kesinti
  doldurma için önceki 25 saat bağlam olarak tutulur.
- **Kanıt birikimli tutulur.** Son 24 saatin kanıtı ikili aramayla bulunur. Tespit bir kez olunca kalır.
- **Sıcak nokta son 8 saatlik pencerede hesaplanır.** Sargı gradyanının belleği yaklaşık
  τo/k22 = 90 dakikadır; 8 saatte başlangıç değerinin izi kalmaz.

`tests/test_live.py` iki şeyi denetler:

- Parça parça (1, 3, 7 ölçümlük düzensiz parçalar) işlenen veri toplu `Monitor.assess` ile aynı sonucu verir:
  kanıt, denge, karar, üst yağ, c ve b birebir; sıcak nokta 0,3 K içinde.
- Bellekte en çok 25 saatlik ölçüm kalır.

### Neden 1 dakikalık adım, ve ikiz bu adımda da çalışıyor mu?

Explorer 5 dakikadan eski son ölçümü "bayat" sayar. Bu yüzden canlı kip 1 dakikalık adım kullanır.
İkiz 3. ve 4. raporlarda 10 dakikalık veriyle doğrulanmıştı. 1 ve 2 dakikalık adımda kısa bir
sınama yapıldı:

- Kış koşulu, 3 tohum.
- Olay 11. günde. Soğutmada ısıl direnç 2 günde %10 artıyor. Sensör senaryosunda günde 0,5 K kayma var.

| Adım | Sağlıklı: yanlış alarm | Soğutma: tespit (sa) / karar / c | Sensör: tespit (sa) / karar / b (gerçek 2,5 K) |
|---|---|---|---|
| 1 dk | 0/3 | 10–16 / 3/3 soğutma / 1,09–1,10 | 15–25 / 3/3 sensör / 2,4–2,6 K |
| 2 dk | 0/3 | 9–13 / 3/3 soğutma / 1,10 | 12–16 / 3/3 sensör / 2,4–2,6 K |

Tespit 10 dakikalık veriye göre biraz daha geç olabiliyor. Bunun olası nedeni, sık ölçümde ardışık
yeniliklerin daha ilişkili olması; kanıt ilinti katsayısıyla küçültülüyor. Sınama 3 tohumla sınırlıdır.
Kapsamlı doğrulama 4. raporun düzeniyle yapılmalıdır.

### Yerel SWAPP'ta denenenler

Kış koşulu (ortalama 2 °C), 1 dakikalık adım. Soğutma, canlı başladıktan 15 dakika sonra 2 saatte
%15 bozuluyor.

| Deneme | Sonuç |
|---|---|
| Geçmiş (12 gün) | 51 840 ölçüm, hepsi `accepted` |
| İkizin ayarı (SWAPP'tan okuyarak) | 29 saniye; eğitimden sonraki 2 günün değerlendirmesi 31 680 değer |
| Canlı döngü | Her dakika: ölçüm gönderme, SWAPP'tan okuma, ikizin adımı ve gönderimi yaklaşık 0,5 saniye |
| Explorer | 14 etiketin hepsi "iyi" (önceki toplu gönderimde "bayat" görünüyordu) |
| Panel | "Canlı" etiketi, grafik son 100 dakika |
| Gece saatlerinde soğutma bozulması | **2 saatte tespit edilmedi.** Deneme, oturumun 2 saatlik sınırında durduruldu (bozulma başladıktan 1 sa 45 dk sonra). O anda c 1,031 (gerçeği ≈1,13), tespit eşiğin 0,66 katı ve artıyordu; karar "yok". Yanlış alarm da yok |

Gece sonucu beklenenle uyumlu ama kısa: yük düşükken (≈0,4 pu) ısıl direnç farkı sıcaklığa az yansır ve
ikiz c'yi yavaş öğrenir. Toplu sınamada 1 dakikalık adımla soğutma tespiti 10–16 saat sürüyordu; 2 saat
bu sürenin çok altında. Tespitin canlı kipte de gerçekleştiğini görmek için deneme gündüz yükünü kapsayan
daha uzun bir süre (≥16 saat) çalıştırılmalı; bu oturumun araç sınırı buna izin vermedi.

### Uzun canlı deneme (hızlandırılmış)

Bu ortamda 16 saatlik gerçek zamanlı bir süreç koşamıyor: arka plan işleri 2 saatle sınırlı ve makine
boşta kalınca kapanıyor. Bu yüzden `--hizli-saat` eklendi: canlı döngü H saat önce başlar, "şimdi"ye
kadarki adımları beklemeden, **aynı döngüyle** koşar (benzetici gönderir → ikiz SWAPP'tan okur →
`LiveMonitor` bir adım → ikiz gönderir), sonra gerçek zamanlı devam eder.

```bash
uv run python -m scripts.swapp_canli --adim-dk 1 --hizli-saat 30 --sure-saat 31 \
    --sogutma-saat 1 --rampa-saat 2 --kat 1.15 --epoch trf-uzun2
```

Senaryo: kış (ortalama 2 °C), 1 dakikalık adım, 12 günlük geçmiş. Canlı döngü 30 saat önce (08:24 UTC)
başladı; soğutma bir saat sonra (09:24) 2 saatte ×1,15 bozulmaya başladı.

| Deneme | Sonuç |
|---|---|
| Geçmiş | 51 840 ölçüm `accepted`; ikiz SWAPP'tan okuyup 56 saniyede ayarlandı |
| Hızlı kısım | 30 saat (1 800 adım) 33 dakikada; her adım gönderme, okuma, ikiz ve gönderme dahil ≈1,1 sn |
| Tespit | Bozulma başladıktan **2 sa 26 dk** sonra (11:50, gündüz yükünde), doğrudan "soğutma"; "belirsiz" ara aşaması yok |
| Isıl direnç çarpanı c (gerçek 1,15) | 2 saat sonra 1,155; akşam tepesinde 1,19'a çıkıp gece 1,13–1,16'ya oturdu; sonda 1,131 |
| Karar | 27 saat boyunca tek değişiklik (yok → soğutma); geri dönüş, yanlış "sensör" ya da donma işareti yok |
| Gerçek zamanlı kısım | 15:00'ten sonra dakikada bir; panel "Canlı", 15 etiketin hepsi "iyi" |
| Explorer alarmı (`change_verdict > 0,5`) | Açıldı. Kural yalnızca kurulduktan sonraki zamanlı ölçümlere baktığı için hızlı kısımdaki tespiti değil, kuruluştan (14:25) sonraki ilk zaman damgasını gördü; gerçek bir kurulumda kural önceden durur ve alarm tespit anında açılır |
| Panelde son durum | "Soğutma bozuluyor", tespit eşiğin 136 katı, denge soğutma lehine karar eşiğinin 111 katı |

Gece denemesinde (yukarıda) 2 saatte tespit yoktu; burada bozulma gündüz başladı ve 2,5 saatte
yakalandı. Fark yükten geliyor: aynı ısıl direnç artışı yüksek yükte sıcaklığa daha çok yansır.

**Fark edilen:** veritabanı yeni kurulup 50 000 ölçüm yazıldıktan hemen sonra ikizin ilk okuması 30
saniyede zaman aşımına uğradı. PostgreSQL'in tablo istatistikleri henüz yoktu; `ANALYZE` sonrasında aynı
sorgu 1,4 saniye sürdü. Yerel kurulumda geçmiş yüklendikten sonra `ANALYZE` çalıştırılmalı. Gerçek
SWAPP'ta otomatik vakum bunu kendisi yapar; ama ilk büyük yüklemeden sonra aynı durum görülebilir.

**Sınırı:** zaman damgaları hızlı kısımda gerçek zamanın gerisindedir. SWAPP'ın "bayat" denetimi ve
Explorer alarmı ancak gerçek zamanlı kısımda anlamlıdır. Hesap, gönderim ve okuma yolu ise canlı
kiple birebir aynıdır.

## Sıradaki

- Panel özetleri tamamlandı: ikiz 15 dakikalık özetler yazar, panel grafiği bir günü gösterir
  (yukarıda "15 dakikalık özetler").
- 6. adım: veri kalitesi ön denetimi (donan sensör; [5. rapor](dogrulama/05-veri-kalitesi.md)), "güvenli taraf" kuralı ([6. rapor](dogrulama/06-guvenli-taraf.md)), mevsim ve olay tanımı ([7. rapor](dogrulama/07-mevsim.md)). 6. adım tamamlandı.
