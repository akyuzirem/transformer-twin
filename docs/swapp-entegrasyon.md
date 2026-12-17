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
- SWAPP'ın filo haritası ve Atlas ekranı yalnızca üretim birimlerini gösterir. Trafo şimdilik
  Explorer ve Trend ekranlarında görünür. Ayrı bir trafo paneli, ikizin türetilmiş sinyalleri
  eklendikten sonra konuşulacak (4d).

## Sıradaki

- **4d:** İkizin çıktılarını türetilmiş sinyal olarak göndermek. Bunlar sıcak nokta (p5, p50, p95),
  yaşlanma hızı, ikizin üst yağ tahmini, soğutma çarpanı `c`, sensör sapması `b` ve "ne değişti?"
  kanıtıdır.
- Gerçek zamanlı gönderim kipi: Explorer'da ölçümlerin "iyi" görünmesi ve alarmların canlı açılması için.
