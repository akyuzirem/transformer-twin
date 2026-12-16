# Bu depoda çalışırken

- `main` dalına doğrudan göndermeyin: bir dalda çalışın, PR açın; birleştirmeyi depo sahibi yapar.
- Commit mesajları Türkçe.
- Dosyaları tek tek ekleyin; `git add -A` ya da `git add .` kullanmayın.
- `.env`, anahtar ya da kişisel bilgi eklemeyin.
- İçerik genel ve temsilîdir: üretici adı, logo ya da gerçek tesis kullanılmaz.

## Python kodu

- SWAPP ile aynı araçlar: Python 3.12+, `uv`, `ruff` (satır 110), `pytest`.
- `plants/trf` SWAPP'a taşınabilir kalmalı: yalnızca standart kütüphane ve `plants/core` kullanır.
  Yeni bir çalışma zamanı bağımlılığı eklemeden önce konuşun.
- `twin/` numpy ve scipy kullanabilir; `plants/` bunları içe aktarmaz.
- `plants/core` alanlarını değiştirmeyin; SWAPP'ın `plants/core` modülüyle aynı kalmalı
  (`tests/test_swapp_contract.py`).
- Sinyal ve ekipman adları küçük harf ve alt çizgi (`top_oil_temperature`, `transformer-1`), birimler SI, zaman UTC.
- Her fizik değişikliği bir referansla doğrulanır (analitik çözüm, standart örneği ya da bağımsız
  kütüphane) ve sonucu `docs/dogrulama/` altına yazılır.
- `index.html` içindeki ısıl hesap değişirse `node scripts/js-reference.mjs` ile karşılaştırma verisini yenileyin.
- Benzetici "gerçek dünya"dır, ikiz değildir. İkiz yalnızca telemetriyi görür; cevap anahtarını
  (`Run.truth`, `Run.labels`, `true_params`) asla girdi olarak kullanmaz, yalnızca değerlendirmede kullanır.
- Benzeticiye eklenen her gerçek dünya farkı, değeri ve dayanağıyla `docs/dogrulama/02-benzetici.md`
  içindeki tabloya yazılır.
