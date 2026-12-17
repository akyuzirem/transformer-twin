"""Trafo benzeticisinin ölçümlerini yerel bir SWAPP'a gönderir.

Önce kurulum paketini yaz, SWAPP'ı onunla başlat (SWAPP_PACKAGE_FILE):

    uv run python -m scripts.swapp_send paket swapp/trafo-paket.json

Sonra ölçümleri gönder. Adres ve jeton ortamdan okunur, komut satırına yazılmaz:

    export SWAPP_URL=http://127.0.0.1:8010 SWAPP_PROXY_TOKEN=...
    uv run python -m scripts.swapp_send gonder --baslangic 2026-12-01 --gun 14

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
from plants.trf.swapp import package, send

SITE = "trf-a"
SOURCE = "trf-sim"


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
    a = p.parse_args(argv)

    if a.komut == "paket":
        demo = plant(datetime(2026, 1, 1, tzinfo=UTC), 0, None)
        a.dosya.parent.mkdir(parents=True, exist_ok=True)
        a.dosya.write_text(json.dumps(package(demo, a.kaynak), ensure_ascii=False, indent=2) + "\n")
        print(f"paket yazıldı: {a.dosya}")
        return 0

    url, token = os.environ.get("SWAPP_URL"), os.environ.get("SWAPP_PROXY_TOKEN")
    if not url or not token:
        print("SWAPP_URL ve SWAPP_PROXY_TOKEN ortam değişkenleri gerekli", file=sys.stderr)
        return 2
    start = datetime.fromisoformat(a.baslangic).replace(tzinfo=UTC)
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
    try:
        counts = send(run.samples, url, token, a.kaynak, a.epoch)
    except urllib.error.HTTPError as e:
        print(f"SWAPP reddetti: HTTP {e.code} {e.read()[:300].decode(errors='replace')}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"SWAPP'a ulaşılamadı ({url}): {e.reason}", file=sys.stderr)
        return 1
    print(f"{len(run.samples)} ölçüm gönderildi:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
