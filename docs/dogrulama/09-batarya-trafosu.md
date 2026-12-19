# Doğrulama 9: Batarya bloğu trafosu

> **Kapsam:** ikizin, bir batarya depolama tesisinde (BESS) bloğu şebekeye bağlayan trafoda çalışıp
> çalışmadığı. İkizin hiçbir ayarına dokunulmadı.
> **Sayılar:**
> - `uv run python -m scripts.validate_general --boy 2500 3150 --yuk bess --tepe 0.8 1.0 --tohum 5`
>   (120 deneme, 4 çekirdekte 4 dakika).
> - `uv run python -m scripts.validate_quality --boy 3150 --yuk bess --tepe 0.8 --tohum 5`; karşılaştırma
>   için aynısı `--yuk home --tepe 1.0` ile.
> - 5 tohumluk taramadır.

## Neden?

SWAPP'taki İç Anadolu BESS'in dört bloğu var, her biri 2,5 MW / 5 MWh. Her bloğa bir trafo eklenecek.
Bataryanın yükü şimdiye kadar denenen hiçbir yüke benzemiyor:

- Blok gündüz şarj, gece deşarj olur. Trafo akımın yönünü değil büyüklüğünü görür.
- Bu yüzden trafonun yükü günde **iki tepe** yapar (12:00 ve 24:00). Aralarında iki kısa **dinlenme**
  vardır (06:00 ve 18:00); dinlenmede yalnız yardımcı yük kalır.
- Güneşte gece uzun ve sakindir. Burada yük günde dört kez hızla yön değiştirir; sıcaklık hiç oturmaz.

Bu yük profili `plants/trf/profiles.py` dosyasına `bess` adıyla eklendi. SWAPP'taki blok gücünün
(`ops/demo/storage.py`, BESS ikizinin sağlıklı günü) |güç| hâlidir; tepenin %2'si yardımcı yük olarak kalır.
Sayfada bu profil yoktur.

## Nasıl denendi?

- **Boy:** 3150 kVA (blok trafosu) ve karşılaştırma için 2500 kVA.
- **Yük seviyesi:** 2,5 MW blok, 3150 kVA trafoyu tepede yaklaşık 0,8 pu yükler. 1,0 pu ayrıca denendi.
- **Mevsim:** yaz (ortalama 25 °C) ve kış (2 °C).
- **Durumlar:**
  - sağlıklı;
  - 11. günden itibaren soğutma 2 günde %10 bozuluyor;
  - üst yağ sensörü günde 0,5 K aşağı ya da yukarı kayıyor;
  - sensör 6 ya da 24 saat donuyor.
- İkiz 2.–10. günlerde kendini ayarlar, sonraki günleri izler. Cevap anahtarı (gerçek sıcak nokta)
  yalnızca değerlendirmede okunur.

## Sonuç

**Batarya yükü ikizi bozmuyor. Sağlıklı trafoda hiç alarm yok; her arıza yakalandı ve 5 gün içinde doğru
adlandırıldı.**

| | Batarya, 2500 ve 3150 kVA (8 trafo × 5 tohum) |
|---|---|
| Sağlıklıda alarm | 0/40 |
| Soğutma %10: tespit | 40/40, medyan 10–12 saatte |
| Soğutma: 5 gün sonra karar "soğutma" | 40/40 |
| Sensör −0,5 K/gün: 5 gün sonra karar "sensör" | 40/40 |
| Arızadan önce alarm | 0 |
| Sıcak nokta %90 aralığının gerçeği kapsaması | %98–100 |
| Sıcak nokta hatası | 0,6–1,3 K |

Öne çıkanlar:

1. **Hızlı değişen yük ikize yardım ediyor.** Sıcak nokta hatası 3150 kVA'da 0,9 K (0,8 pu). Bu, aynı
   trafoda konut yükündeki 0,9 K ile aynı, düz yükteki 2,2 K'den çok daha iyi. Sıcak noktayı üst yağdan
   ayıran parametreler yük değiştikçe görünür. Batarya yükü günde dört kez değiştiği için bu parametreler
   iyi öğreniliyor (8. rapor, 2. madde).
2. **Soğutma bozulması 10–12 saatte yakalanıyor.** Bu, güneşteki 9 saatle konuttaki 11 saat arasında.
3. **Donan sensör, yük durduğunda da ayrılıyor.** Batarya yükünde sıcaklığın en yavaş değiştiği an
   dinlenmedir. Bu yüzden 17:00'de başlayan bir donma ayrıca denendi. Donan ölçümlerin %86–94'ü 0,3–0,8
   saatte ayrılıyor ve hiçbir denemede yanlış karar kalmıyor. Yük varken donma 0,2 saatte, %97–99 oranında
   ayrılıyor; konut yükünden (0,5–1,0 saat) daha hızlı, çünkü değişmeyen değer hızlı değişen bir yükte
   daha çabuk göze batıyor.
4. **Donma sırasında sıcak nokta hatası en çok 3–5 K.** Ön denetimsiz 5–10 K'den iniyor. Aynı 3150 kVA
   trafoda konut yükünde 2,2–4,2 K. Gece 03:00'teki donma deşarjın tepesine denk geldiği için en
   büyük hata (4,4–5,0 K) orada.

## Sınır: yukarı kayan sensör ilk günlerde "soğutma" sanılabiliyor

Sensör **yukarı** (+0,5 K/gün, ölçülen yağ gerçekten sıcak) kaydığında, 5 tohumun 2'sinde ikiz ilk
1–3 gün "soğutma bozuluyor" dedi. 4.–5. günde karar her tohumda "sensör" oldu. Aşağı kayan sensörde
(−0,5 K/gün) bu olmuyor.

Bunun bataryaya özgü olmadığını görmek için aynı 3150 kVA trafo konut yüküyle de koşuldu: aynı iki
tohumda aynı şey oluyor; konutta bunlardan birinde karar bir gün daha geç düzeliyor. Neden: ilk günlerde yukarı kayan bir
sensör ile azalan bir soğutma neredeyse aynı izi bırakır, ikisi de "yağ beklenenden sıcak" der. Kayma
sürdükçe fark ortaya çıkar: soğutma etkisi yükle büyür, sensör kayması yükten bağımsızdır. Bu iki
açıklama ancak birkaç günlük yük değişimiyle ayrılabiliyor.

Bu sırada verilen yanlış karar güvenli taraftadır: "soğutma bozuluyor" bakım çağırır, sıcak noktayı
olduğundan düşük göstermez (6. rapor). Bu raporda bir düzeltme yapılmadı. 8. rapordaki tarama yalnız aşağı kaymayı
deniyordu; yukarı kayma gelecekteki genel taramaya eklenmeli.

## SWAPP kaydı

Kayıt betiği (`scripts/swapp_export.py`) artık iki saha için kayıt üretir: Konya GES (`--saha ges`,
varsayılan) ve İç Anadolu BESS (`--saha bess`).

- BESS'te dört blok trafosu var: 3150 kVA, 690 V, ONAN.
- Yük: bloğun gücü SWAPP'taki depolama çevrimiyle aynı biçimde değişir, üstüne 0,05 MW yardımcı yük
  eklenir.
- Senaryo sırası GES'tekiyle aynıdır: sağlıklı, soğutma, sağlıklı, sensör, sağlıklı, donma (22 gün).

Üretilen kayıtta 4 trafonun hiçbirinin sağlıklı günlerinde karar yok. Soğutma ve sensör günlerinde
kararlar doğru. Donma 12 saat boyunca ayrılıyor.

GES kaydı yeniden üretildi; SWAPP'taki kayıtla, kaynak commit'i dışında birebir aynı çıktı.

**Bilinen fark:** SWAPP'ta bazı batarya senaryoları blok gücünü değiştirir (yalnız deşarj eden ya da
devreden çıkan blok). Trafoların kaydı kendi senaryo sırasıyla oynar. Bu yüzden trafo yükü her zaman
bloğun sağlıklı günündeki eğriyi izler, o anki blok gücünü değil.

## Sınırlar

- **Hepsi sentetik** (8. rapordaki gibi).
- **Denenmeyenler:**
  - bataryanın gerçek işletmesindeki düzensiz günler (frekans hizmeti, kısmi çevrim);
  - PCS'in reaktif güç desteği (trafo akımını artırır);
  - fanlı soğutma.
- **5 tohum.**

## Tablolar

### Genel tarama

| Trafo | Yük | Tepe (pu) | Mevsim | Sağlıklıda alarm | Üst yağ hatası (K, RMS) | Sıcak nokta hatası (K) | %90 aralık kapsama | Soğutma %10: tespit, gecikme (sa) | +5 gün soğutma | Sensör −0,5 K/gün: +5 gün sensör | Hata |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2500 kVA | Batarya | 0.8 | Kış | 0/5 | 0.13 | 0.58 | %100 | 5/5, 12 | 5/5 | 5/5 |  |
| 2500 kVA | Batarya | 0.8 | Yaz | 0/5 | 0.14 | 0.60 | %100 | 5/5, 11 | 5/5 | 5/5 |  |
| 2500 kVA | Batarya | 1 | Kış | 0/5 | 0.14 | 0.87 | %100 | 5/5, 10 | 5/5 | 5/5 |  |
| 2500 kVA | Batarya | 1 | Yaz | 0/5 | 0.14 | 0.90 | %100 | 5/5, 10 | 5/5 | 5/5 |  |
| 3150 kVA | Batarya | 0.8 | Kış | 0/5 | 0.16 | 0.90 | %98 | 5/5, 10 | 5/5 | 5/5 |  |
| 3150 kVA | Batarya | 0.8 | Yaz | 0/5 | 0.16 | 0.93 | %98 | 5/5, 10 | 5/5 | 5/5 |  |
| 3150 kVA | Batarya | 1 | Kış | 0/5 | 0.17 | 1.24 | %98 | 5/5, 10 | 5/5 | 5/5 |  |
| 3150 kVA | Batarya | 1 | Yaz | 0/5 | 0.17 | 1.29 | %98 | 5/5, 10 | 5/5 | 5/5 |  |

### Veri kalitesi: 3150 kVA, batarya, 0,8 pu, yaz

| Durum | Yayılım s (K) | Eşik (log) | Donmanın ayrılan payı | İlk ayırma (saat) | Donma dışında ayrılan ölçüm | İlk karar önce → sonra (yok / belirsiz / soğutma / sensör) | +2 gün karar önce → sonra | Donmada sıcak nokta hatası en büyük, önce → sonra (K) |
|---|---|---|---|---|---|---|---|---|
| Sağlıklı | 0.080–0.091 | 7.7–9.5 | – | – | 0 | 5 / 0 / 0 / 0 → 5 / 0 / 0 / 0 | 5 / 0 / 0 / 0 → 5 / 0 / 0 / 0 | – |
| Donma, gece 03:00, 6 saat | 0.080–0.091 | 7.7–9.5 | %97–97 | 0.2–0.2 | 0 | 0 / 1 / 0 / 4 → 5 / 0 / 0 / 0 | 0 / 0 / 0 / 5 → 5 / 0 / 0 / 0 | 9.1 → 4.4 |
| Donma, öğleden sonra 14:00, 6 saat | 0.080–0.091 | 7.7–9.5 | %97–97 | 0.2–0.2 | 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 0 / 0 / 0 / 5 → 5 / 0 / 0 / 0 | 4.8 → 3.0 |
| Donma, gece 03:00, 24 saat | 0.080–0.091 | 7.7–9.5 | %99–99 | 0.2–0.2 | 0 | 0 / 1 / 0 / 4 → 5 / 0 / 0 / 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 10.0 → 5.0 |
| Soğutma %10 (2 günde) | 0.080–0.091 | 7.7–9.5 | – | – | 0 | 0 / 5 / 0 / 0 → 0 / 5 / 0 / 0 | 0 / 0 / 5 / 0 → 0 / 0 / 5 / 0 | – |
| Sensör kayması +0,5 K/gün | 0.080–0.091 | 7.7–9.5 | – | – | 0 | 0 / 5 / 0 / 0 → 0 / 5 / 0 / 0 | 0 / 0 / 2 / 3 → 0 / 0 / 2 / 3 | – |
| Donma, dinlenmede 17:00, 6 saat | 0.080–0.091 | 7.7–9.5 | %86–94 | 0.3–0.8 | 0 | 0 / 3 / 0 / 2 → 5 / 0 / 0 / 0 | 0 / 2 / 0 / 3 → 5 / 0 / 0 / 0 | 6.3 → 3.4 |

### Karşılaştırma: aynı trafo, konut yükü, 1,0 pu, yaz

| Durum | Yayılım s (K) | Eşik (log) | Donmanın ayrılan payı | İlk ayırma (saat) | Donma dışında ayrılan ölçüm | İlk karar önce → sonra (yok / belirsiz / soğutma / sensör) | +2 gün karar önce → sonra | Donmada sıcak nokta hatası en büyük, önce → sonra (K) |
|---|---|---|---|---|---|---|---|---|
| Sağlıklı | 0.099–0.127 | 8.6–10.7 | – | – | 0 | 5 / 0 / 0 / 0 → 5 / 0 / 0 / 0 | 5 / 0 / 0 / 0 → 5 / 0 / 0 / 0 | – |
| Donma, gece 03:00, 6 saat | 0.099–0.127 | 8.6–10.7 | %89–92 | 0.5–0.7 | 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 0 / 2 / 0 / 3 → 5 / 0 / 0 / 0 | 4.5 → 2.2 |
| Donma, öğleden sonra 14:00, 6 saat | 0.099–0.127 | 8.6–10.7 | %83–89 | 0.7–1.0 | 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 10.5 → 4.2 |
| Donma, gece 03:00, 24 saat | 0.099–0.127 | 8.6–10.7 | %97–98 | 0.5–0.7 | 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 0 / 5 / 0 / 0 → 5 / 0 / 0 / 0 | 10.5 → 2.5 |
| Soğutma %10 (2 günde) | 0.099–0.127 | 8.6–10.7 | – | – | 0 | 0 / 4 / 1 / 0 → 0 / 4 / 1 / 0 | 0 / 0 / 5 / 0 → 0 / 0 / 5 / 0 | – |
| Sensör kayması +0,5 K/gün | 0.099–0.127 | 8.6–10.7 | – | – | 0 | 0 / 5 / 0 / 0 → 0 / 5 / 0 / 0 | 0 / 0 / 2 / 3 → 0 / 0 / 2 / 3 | – |
