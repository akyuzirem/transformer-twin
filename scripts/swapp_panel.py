"""Trafo ikizi panelini yerel bir SWAPP'a paket olarak yükler ya da SWAPP dışı önizlemesini yazar.

Panel (`swapp/panel/trafo-panel.html`) SWAPP'ın Artifact ölçüm köprüsüyle yalnızca `transformer-1`
ve `ambient-1` ekipmanlarının son ölçümlerini okur. Yüklemek ve yayımlamak için oturum gerekir:

    export SWAPP_URL=http://127.0.0.1:8010 SWAPP_USER=engineer SWAPP_PASSWORD=...
    uv run python -m scripts.swapp_panel yukle --surum 0.1.0

Yayın, SWAPP'ın inceleme adımıdır (`fde` rolü); pilot kipte imzayı kurulumun anahtarı atar.
SWAPP dışında açılabilen önizleme, aynı sinyallerin son ölçümlerini dosyanın içine gömer:

    uv run python -m scripts.swapp_panel onizleme onizleme.html

Yalnızca yerel demo içindir; canlı bir sunucuya yükleme.
"""

import argparse
import json
import os
import sys
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path

from plants.trf.swapp import Session

PANEL = Path(__file__).parents[1] / "swapp" / "panel" / "trafo-panel.html"
SITE = "trf-a"
EQUIPMENT = ["ambient-1", "transformer-1"]
TITLE = "Trafo ikizi paneli"
DESCRIPTION = "Üst yağ, sıcak nokta ve aralığı, yaşlanma hızı ve 'ne değişti?' kararı (sentetik veri)"
LIMIT = 100  # köprünün sinyal başına verdiği en çok ölçüm
TELEMETRY = {"top_oil_temperature", "load_current", "air_temperature"}


def session() -> Session:
    url, password = os.environ.get("SWAPP_URL"), os.environ.get("SWAPP_PASSWORD")
    if not url or not password:
        raise SystemExit("SWAPP_URL ve SWAPP_PASSWORD ortam değişkenleri gerekli")
    return Session(url, os.environ.get("SWAPP_USER", "engineer"), password)


def upload(version: str) -> dict:
    s = session()
    body = {
        "title": TITLE,
        "description": DESCRIPTION,
        "version": version,
        "source_html": PANEL.read_text(),
        "site_id": SITE,
        "equipment_ids": EQUIPMENT,
    }
    draft = s._post("/api/v1/artifacts", body)
    return s._post(
        f"/api/v1/artifacts/{draft['id']}/review", {"decision": "publish", "digest": draft["digest"]}
    )


def signals() -> list[tuple[str, str]]:
    """Panelin okuduğu sinyaller: HTML'deki SIGNALS listesinden, tek kaynak kalsın diye."""
    html = PANEL.read_text()
    block = html[html.index("const SIGNALS = [") : html.index("]\nconst TEXT")]
    pairs = []
    for part in block.split("[")[2:]:
        eq, sig = part.split("]")[0].split(",")
        pairs.append(({"TRF": "transformer-1", "AMB": "ambient-1"}[eq.strip()], sig.strip().strip('"')))
    return pairs


def preview(out: Path) -> int:
    """SWAPP'taki son ölçümleri (köprünün vereceği kadar) panelin içine gömer."""
    s = session()
    now = datetime.now(UTC)
    snapshot = {}
    for equipment, signal in signals():
        rows = s.series(SITE, equipment, signal, now - timedelta(days=60), now + timedelta(minutes=1))[
            -LIMIT:
        ]
        source = "trf-sim" if signal in TELEMETRY else "trf-twin"
        snapshot[signal] = [
            {"source_time": r.source_time.isoformat(), "value": r.value, "unit": r.unit, "quality": r.quality, "source": source}
            for r in rows
        ]  # fmt: skip
    script = "<script>window.TRAFO_SNAPSHOT = " + json.dumps(snapshot, separators=(",", ":")) + "</script>"
    html = PANEL.read_text().replace("<!--SNAPSHOT-->", script)
    out.write_text(html)
    print(f"önizleme yazıldı: {out} ({sum(len(v) for v in snapshot.values())} ölçüm)")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="komut", required=True)
    y = sub.add_parser("yukle", help="Paneli SWAPP'a yükler ve yayımlar")
    y.add_argument("--surum", required=True)
    o = sub.add_parser("onizleme", help="SWAPP dışında açılabilen önizleme dosyası yazar")
    o.add_argument("dosya", type=Path)
    a = p.parse_args(argv)
    try:
        if a.komut == "yukle":
            row = upload(a.surum)
            print(f"panel yayımlandı: {row['title']} {row['version']} ({row['status']}), kimlik {row['id']}")
            return 0
        return preview(a.dosya)
    except urllib.error.HTTPError as e:
        print(f"SWAPP reddetti: HTTP {e.code} {e.read()[:300].decode(errors='replace')}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
