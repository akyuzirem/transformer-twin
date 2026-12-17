"""SWAPP gönderimi: paket, gruplama ve HTTP isteğinin biçimi (sahte bir yerel sunucuyla)."""

import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from plants.core import Sample
from plants.trf import TransformerPlant, simulate
from plants.trf.swapp import INGEST_PATH, MAX_BATCH, batches, package, send
from twin.trf.monitor import catalog

START = datetime(2026, 12, 1, tzinfo=UTC)


def demo_run(hours=12):
    plant = TransformerPlant.preset("trf-a", START, seed=3)
    return plant, simulate(plant, START, START + timedelta(hours=hours), timedelta(minutes=10))


def test_package_grants_every_catalog_signal_to_the_source():
    plant, _ = demo_run(1)
    pkg = package(plant, "trf-sim")
    assets = {a["id"]: a for a in pkg["assets"]}
    assert assets["trf-a"]["kind"] == "site"
    assert assets["transformer-1"]["kind"] == "transformer"
    assert assets["ambient-1"]["kind"] == "weather"
    for spec in plant.catalog():
        assert spec.signal in assets[spec.equipment_id]["signals"]
    assert pkg["sources"] == [{"id": "trf-sim", "equipment_ids": ["ambient-1", "transformer-1"]}]


def test_committed_package_matches_the_code():
    plant, _ = demo_run(1)
    committed = json.loads((Path(__file__).parents[1] / "swapp" / "trafo-paket.json").read_text())
    assert committed == package(plant, "trf-sim", extra={"trf-twin": catalog()})
    sources = {x["id"]: x["equipment_ids"] for x in committed["sources"]}
    assert sources["trf-twin"] == ["transformer-1"]  # ikiz yalnızca trafoya yazar


def test_batches_respect_the_swapp_limit():
    _, run = demo_run(hours=72)
    groups = list(batches(run.samples, "trf-sim", "e1"))
    assert len(run.samples) > MAX_BATCH
    assert all(1 <= len(g) <= MAX_BATCH for g in groups)
    assert sum(len(g) for g in groups) == len(run.samples)
    with pytest.raises(ValueError):
        list(batches(run.samples, "trf-sim", "e1", size=MAX_BATCH + 1))
    other = Sample("trf-b", "transformer-1", "load_current", START, 1.0, "A")
    with pytest.raises(ValueError):
        list(batches([run.samples[0], other], "trf-sim", "e1"))


def test_send_posts_batches_with_source_identity():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers, body))
            records = body["records"]
            receipts = [{"record_id": r["record_id"], "result": "accepted"} for r in records]
            data = json.dumps({"receipts": receipts}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _, run = demo_run(hours=36)
        counts = send(
            run.samples, f"http://127.0.0.1:{server.server_port}", "jeton", "trf-sim", "e1", size=500
        )
    finally:
        server.shutdown()
    assert counts == {"accepted": len(run.samples)}
    assert len(seen) == -(-len(run.samples) // 500)
    path, headers, body = seen[0]
    assert path == INGEST_PATH
    assert headers["X-SWAPP-Proxy-Token"] == "jeton"
    assert headers["X-SWAPP-Client-CN"] == "trf-a.trf-sim"
    assert {r["source"] for r in body["records"]} == {"trf-sim"}
