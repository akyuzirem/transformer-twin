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
| `change_verdict` | state | Ne değişti? 0 yok, 1 belirsiz, 2 soğutma, 3 sensör |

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

## Sıradaki

- Gerçek zamanlı gönderim kipi. Benzetici ve ikiz "şimdi"yi izler; Explorer ölçümleri "iyi" gösterir,
  alarmlar canlı açılır.
- Panel: tasarımdaki trafo paneli, SWAPP'ın Artifact köprüsüyle (`swapp:series:query`) bu sinyalleri okur.
