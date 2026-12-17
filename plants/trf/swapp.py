"""SWAPP'a bağlantı: kurulum paketi ve ölçüm gönderimi (yalnızca standart kütüphane).

SWAPP bir ekipmanın verisini, o ekipman kurulum paketinde kayıtlı ve kaynağa (source) yetkili
olduğunda kabul eder. Bu yüzden önce `package` ile paket yazılır, SWAPP onu
`SWAPP_PACKAGE_FILE` ile okur; sonra `send` ölçümleri `POST /api/v1/ingest/measurements`
ile gönderir. Ayrıntılar: docs/swapp-entegrasyon.md.
"""

import json
import urllib.request
from collections import defaultdict
from collections.abc import Iterable, Iterator

from plants.core import Sample

from .model import AMBIENT, EQUIPMENT, TransformerPlant

MAX_BATCH = 1000  # SWAPP'ın bir istekte kabul ettiği en çok kayıt
INGEST_PATH = "/api/v1/ingest/measurements"

# SWAPP'ta `sw_asset.kind` serbest metindir; yeni tür için SWAPP kodunu değiştirmek gerekmez.
KINDS = {EQUIPMENT: "transformer", AMBIENT: "weather"}
NAMES = {AMBIENT: "Ortam ölçümü"}


def package(
    plant: TransformerPlant,
    source: str,
    name: str = "Trafo ikizi demo (temsili)",
    longitude: float = 32.85,
    latitude: float = 39.92,
) -> dict:
    """Saha, trafo ve ortam ekipmanı ile kaynağın ekipman yetkisi. Gizli bilgi içermez."""
    signals = defaultdict(list)
    for spec in plant.catalog():
        signals[spec.equipment_id].append(spec.signal)
    r = plant.rating
    attributes = {
        EQUIPMENT: {
            "rated_kva": r.kva,
            "lv_voltage": r.lv_voltage,
            "rated_lv_current": round(r.lv_current, 1),
            "no_load_loss_w": r.p0,
            "load_loss_w": r.pk,
            "cooling": "ONAN",
            "insulation": "oil",
            "paper": plant.paper,
        }
    }
    names = {EQUIPMENT: f"Dağıtım trafosu {r.kva:g} kVA ONAN", **NAMES}
    site = {
        "id": plant.site_id,
        "name": name,
        "kind": "site",
        "technology": "grid",
        "longitude": longitude,
        "latitude": latitude,
        "signals": [],
        "attributes": {"synthetic": True},
    }
    assets = [site] + [
        {
            "id": equipment,
            "name": names.get(equipment, equipment),
            "kind": KINDS.get(equipment, equipment.rpartition("-")[0]),
            **({"technology": "grid"} if equipment == EQUIPMENT else {}),
            "longitude": longitude,
            "latitude": latitude,
            "signals": sorted(signals[equipment]),
            **({"attributes": attributes[equipment]} if equipment in attributes else {}),
        }
        for equipment in sorted(signals)
    ]
    return {"assets": assets, "sources": [{"id": source, "equipment_ids": sorted(signals)}]}


def batches(
    samples: Iterable[Sample], source: str, epoch: str, size: int = MAX_BATCH
) -> Iterator[list[dict]]:
    """SWAPP mesajlarını en çok `size` kayıtlık gruplara böler. Her grup tek saha ve tek kaynaktır."""
    if not 1 <= size <= MAX_BATCH:
        raise ValueError(f"Grup boyu 1 ile {MAX_BATCH} arasında olmalı")
    group, site = [], None
    for s in samples:
        if site is None:
            site = s.site_id
        elif s.site_id != site:
            raise ValueError("Bir gönderimde tek saha olmalı")
        group.append(s.to_swapp(source=source, epoch=epoch))
        if len(group) == size:
            yield group
            group = []
    if group:
        yield group


def send(
    samples: Iterable[Sample],
    url: str,
    token: str,
    source: str,
    epoch: str,
    size: int = MAX_BATCH,
    timeout: float = 30,
) -> dict[str, int]:
    """Ölçümleri gönderir, SWAPP'ın makbuzlarını sayar (accepted, duplicate, conflict).

    Kimlik, SWAPP'ın önündeki vekil sunucunun eklediği iki başlıkla verilir: paylaşılan
    jeton ve `<saha>.<kaynak>` biçiminde istemci adı. Aynı epoch ile tekrar gönderilen veri
    yeni satır açmaz, `duplicate` döner.
    """
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    counts: dict[str, int] = defaultdict(int)
    for group in batches(samples, source, epoch, size):
        request = urllib.request.Request(
            url.rstrip("/") + INGEST_PATH,
            data=json.dumps({"records": group}).encode(),
            headers={
                "Content-Type": "application/json",
                "X-SWAPP-Proxy-Token": token,
                "X-SWAPP-Client-CN": f"{group[0]['site_id']}.{source}",
            },
            method="POST",
        )
        with opener.open(request, timeout=timeout) as response:
            body = json.load(response)
        for receipt in body.get("receipts", []):
            counts[receipt.get("result", "bilinmiyor")] += 1
    return dict(counts)
