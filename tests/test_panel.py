"""SWAPP paneli: SWAPP'ın paket kurallarına uyuyor mu, okuduğu sinyaller gerçekten gönderiliyor mu?"""

import json
import re
from pathlib import Path

from scripts.swapp_panel import EQUIPMENT, PANEL, signals

ROOT = Path(__file__).parents[1]
HTML = PANEL.read_text()


def test_panel_fits_swapp_package_limits():
    assert len(HTML) <= 250_000  # ArtifactDraft.source_html sınırı


def test_panel_loads_nothing_from_outside():
    # SWAPP paketleri "default-src 'none'" ile çalışır: dış yazı tipi, betik, resim ya da istek yok.
    assert not re.search(r"<link\b|<script[^>]*\bsrc=|<img\b|@import|url\(|fetch\(|XMLHttpRequest", HTML)
    urls = set(re.findall(r"https?://[^\s\"'`<>]+", HTML))
    assert urls <= {"http://www.w3.org/2000/svg"}  # SVG ad alanı bir istek değildir


def test_panel_reads_only_signals_that_are_sent():
    package = json.loads((ROOT / "swapp" / "trafo-paket.json").read_text())
    sent = {a["id"]: set(a["signals"]) for a in package["assets"]}
    pairs = signals()
    assert len(pairs) == len(set(pairs)) >= 10
    for equipment, signal in pairs:
        assert equipment in EQUIPMENT
        assert signal in sent[equipment], f"{equipment}/{signal} pakette yok"
