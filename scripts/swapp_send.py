"""Trafo benzeticisinin ölçümlerini ve ikizin çıktılarını yerel bir SWAPP'a gönderir.

Önce kurulum paketini yaz, SWAPP'ı onunla başlat (SWAPP_PACKAGE_FILE):

    uv run python -m scripts.swapp_send paket swapp/trafo-paket.json

Sonra ölçümleri gönder. Adres ve jeton ortamdan okunur, komut satırına yazılmaz:

    export SWAPP_URL=http://127.0.0.1:8010 SWAPP_PROXY_TOKEN=...
    uv run python -m scripts.swapp_send gonder --baslangic 2026-12-01 --gun 14

İkizi çalıştır: telemetriyi SWAPP'tan okur, sağlıklı pencerede ayarlanır, sonraki günleri izler ve
çıktılarını `trf-twin` kaynağından türetilmiş sinyal olarak geri yazar. Okumak için oturum gerekir:

    export SWAPP_USER=engineer SWAPP_PASSWORD=...
    uv run python -m scripts.swapp_send ikiz --baslangic 2026-12-01 --egitim 2 10 --bitis 14

Aynı epoch ile tekrar göndermek yeni satır açmaz; SWAPP kayıtları `duplicate` diye sayar.
Yalnızca yerel demo içindir; canlı bir sunucuya gönderme.
"""

import argparse
import json
import os
import sys
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path

from plants.trf import PRESETS, CoolingDegradation, Overload, TransformerPlant, simulate
from plants.trf.swapp import Session, package, send
from twin.trf import observations
from twin.trf.monitor import Monitor, Summarizer, catalog, samples

SITE = "trf-a"
SOURCE = "trf-sim"
TWIN_SOURCE = "trf-twin"
TELEMETRY = (
    ("ambient-1", "air_temperature"),
    ("transformer-1", "load_current"),
    ("transformer-1", "top_oil_temperature"),
)


def plant(start: datetime, seed: int, ambient: float | None, faults=()) -> TransformerPlant:
    options = dict(PRESETS[SITE])
    if ambient is not None:
        options["ambient_mean"] = ambient
    return TransformerPlant(SITE, start, **options, seed=seed, faults=faults)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="komut", required=True)

    pk = sub.add_parser("paket", help="SWAPP kurulum paketini yazar")
    pk.add_argument("dosya", type=Path)
    pk.add_argument("--kaynak", default=SOURCE)

    g = sub.add_parser("gonder", help="Ölçümleri benzetip SWAPP'a gönderir")
    g.add_argument("--baslangic", default="2026-12-01", help="UTC tarih, YYYY-AA-GG")
    g.add_argument("--gun", type=float, default=14)
    g.add_argument("--adim-dk", type=float, default=10)
    g.add_argument("--tohum", type=int, default=1)
    g.add_argument("--ortam", type=float, help="Ortalama dış hava, °C (önayar 25)")
    g.add_argument("--epoch", default="trf-demo-v1")
    g.add_argument("--kaynak", default=SOURCE)
    g.add_argument("--asiri-yuk", type=float, metavar="GUN", help="Bu günde 6 saat 1.4 kat yük")
    g.add_argument(
        "--sogutma", type=float, metavar="GUN", help="Bu günden başlayıp 2 günde ısıl direnç %%10 artar"
    )
    k = sub.add_parser("ikiz", help="Telemetriyi SWAPP'tan okur, ikizi çalıştırır, çıktılarını gönderir")
    k.add_argument("--baslangic", default="2026-12-01", help="Telemetrinin başladığı UTC tarih")
    k.add_argument(
        "--egitim",
        type=float,
        nargs=2,
        default=(2, 10),
        metavar=("ILK", "SON"),
        help="Sağlıklı olduğu bilinen pencere, başlangıçtan gün",
    )
    k.add_argument("--bitis", type=float, default=14, help="İzlenen pencerenin sonu, başlangıçtan gün")
    k.add_argument("--veri-epoch", default="trf-demo-v1", help="Okunacak telemetrinin epoch'u")
    k.add_argument("--epoch", default="trf-ikiz-v1")
    k.add_argument("--cekilis", type=int, default=200, help="Sıcak nokta için Monte Carlo örnek sayısı")
    a = p.parse_args(argv)

    if a.komut == "paket":
        demo = plant(datetime(2026, 1, 1, tzinfo=UTC), 0, None)
        a.dosya.parent.mkdir(parents=True, exist_ok=True)
        pkg = package(demo, a.kaynak, extra={TWIN_SOURCE: catalog()})
        a.dosya.write_text(json.dumps(pkg, ensure_ascii=False, indent=2) + "\n")
        print(f"paket yazıldı: {a.dosya}")
        return 0

    url, token = os.environ.get("SWAPP_URL"), os.environ.get("SWAPP_PROXY_TOKEN")
    if not url or not token:
        print("SWAPP_URL ve SWAPP_PROXY_TOKEN ortam değişkenleri gerekli", file=sys.stderr)
        return 2
    start = datetime.fromisoformat(a.baslangic).replace(tzinfo=UTC)
    try:
        if a.komut == "ikiz":
            return twin(a, url, token, start)
        return simulate_and_send(a, url, token, start)
    except urllib.error.HTTPError as e:
        print(f"SWAPP reddetti: HTTP {e.code} {e.read()[:300].decode(errors='replace')}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"SWAPP'a ulaşılamadı ({url}): {e.reason}", file=sys.stderr)
        return 1


def twin(a, url: str, token: str, start: datetime) -> int:
    """İkiz yalnızca SWAPP'taki telemetriyi ve trafonun etiket bilgilerini görür."""
    user, password = os.environ.get("SWAPP_USER", "engineer"), os.environ.get("SWAPP_PASSWORD")
    if not password:
        print("Okumak için SWAPP_PASSWORD ortam değişkeni gerekli", file=sys.stderr)
        return 2
    end = start + timedelta(days=a.bitis)
    session = Session(url, user, password)
    telemetry = []
    for equipment, signal in TELEMETRY:
        telemetry += session.series(SITE, equipment, signal, start, end, source=SOURCE, epoch=a.veri_epoch)
    if not telemetry:
        print(f"SWAPP'ta {a.veri_epoch} epoch'lu telemetri yok", file=sys.stderr)
        return 1
    nameplate = plant(start, 0, None)  # etiket değerleri: anma akımı ve anma ısıl parametreleri
    obs = observations(telemetry, nameplate.rating.lv_current)
    train = obs.window(start + timedelta(days=a.egitim[0]), start + timedelta(days=a.egitim[1]))
    monitor = Monitor.fit(train, nameplate.nominal_params, paper=nameplate.paper)
    result = monitor.assess(obs.window(start + timedelta(days=a.egitim[1]), end), draws=a.cekilis)
    out = samples(SITE, result) + Summarizer(SITE).add(result)  # özet: yalnız biten 15 dk pencereler
    counts = send(out, url, token, TWIN_SOURCE, a.epoch)
    print(
        f"{len(telemetry)} ölçüm okundu, ikiz {len(result.times)} an için {len(out)} değer gönderdi:",
        ", ".join(f"{k} {v}" for k, v in sorted(counts.items())),
    )
    first = next((i for i, v in enumerate(result.verdict) if v), None)
    if first is None:
        print("Ne değişti? Tespit yok.")
    else:
        print(
            f"Ne değişti? İlk tespit {result.times[first]:%Y-%m-%d %H:%M} UTC; son karar: "
            f"{result.verdict_name(-1)}, c {result.cooling[-1]:.3f}, b {result.bias[-1]:+.2f} K"
        )
    return 0


def simulate_and_send(a, url: str, token: str, start: datetime) -> int:
    faults = []
    if a.asiri_yuk is not None:
        faults.append(Overload(start + timedelta(days=a.asiri_yuk, hours=17), timedelta(hours=6), 1.4))
    if a.sogutma is not None:
        faults.append(
            CoolingDegradation(
                start + timedelta(days=a.sogutma), timedelta(days=2), 1.10, hold=timedelta(days=365)
            )
        )
    run = simulate(
        plant(start, a.tohum, a.ortam, tuple(faults)),
        start,
        start + timedelta(days=a.gun),
        timedelta(minutes=a.adim_dk),
    )
    counts = send(run.samples, url, token, a.kaynak, a.epoch)
    print(f"{len(run.samples)} ölçüm gönderildi:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
