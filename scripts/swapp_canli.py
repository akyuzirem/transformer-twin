"""Gerçek zamanlı demo: benzetici ve ikiz "şimdi"yi izler, ikisi de yerel SWAPP'a yazar.

1. Geçmiş: benzetici son `--gecmis-gun` günü üretip gönderir (ikizin sağlıklı eğitim penceresi için).
2. İkiz bu geçmişi SWAPP'tan okur, sağlıklı pencerede ayarlanır, sonrasını değerlendirip gönderir.
3. Canlı döngü: her `--adim-dk` dakikada benzetici o anın ölçümlerini gönderir. İkiz yeni ölçümleri
   SWAPP'tan okur, kaldığı yerden sürer (`LiveMonitor`) ve çıktılarını gönderir.

`--hizli-saat H` verilirse canlı döngü H saat önce başlar: "şimdi"ye kadarki adımlar beklemeden, aynı
döngüyle (gönder, SWAPP'tan oku, ikizin adımı, gönder) hızlı koşar; sonrası gerçek zamanlıdır. Böylece
günlerce süren bir canlı deneme dakikalar içinde ve aynı kod yoluyla sınanır. Zaman damgaları gerçek
zamana göre geçmiştedir; SWAPP'ın "bayat" denetimi ve Explorer alarmı yalnızca gerçek zamanlı kısımda
anlamlıdır.

İkiz benzeticiyle aynı süreçte koşar ama ona dokunmaz: yalnızca SWAPP'tan okuduğunu görür.

    export SWAPP_URL=http://127.0.0.1:8010 SWAPP_PROXY_TOKEN=... SWAPP_USER=engineer SWAPP_PASSWORD=...
    uv run python -m scripts.swapp_canli --adim-dk 1 --sogutma-saat 1 --rampa-saat 6

Ctrl+C ile durur. Yalnızca yerel demo içindir; canlı bir sunucuya gönderme.
"""

import argparse
import os
import sys
import time
import urllib.error
from datetime import UTC, datetime, timedelta

from plants.core.runner import run
from plants.trf import CoolingDegradation
from plants.trf.swapp import Session, send
from twin.trf import observations
from twin.trf.monitor import LiveMonitor, Monitor, Summarizer, samples

from .swapp_send import SITE, SOURCE, TELEMETRY, TWIN_SOURCE, plant


def now_floor(step: timedelta) -> datetime:
    now = datetime.now(UTC).replace(microsecond=0)
    seconds = int(step.total_seconds())
    return now - timedelta(seconds=int(now.timestamp()) % seconds)


def read(session: Session, start: datetime, end: datetime, epoch: str) -> list:
    out = []
    for equipment, signal in TELEMETRY:
        out += session.series(SITE, equipment, signal, start, end, source=SOURCE, epoch=epoch)
    return out


def log(message: str) -> None:
    print(f"{datetime.now(UTC):%H:%M:%S} {message}", flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--adim-dk", type=float, default=1, help="Ölçüm adımı, dakika")
    p.add_argument("--gecmis-gun", type=float, default=12, help="Canlıdan önce üretilen geçmiş, gün")
    p.add_argument(
        "--egitim",
        type=float,
        nargs=2,
        default=(2, 10),
        metavar=("ILK", "SON"),
        help="Geçmişin başından itibaren sağlıklı eğitim penceresi, gün",
    )
    p.add_argument("--ortam", type=float, default=2.0, help="Ortalama dış hava, °C")
    p.add_argument("--tohum", type=int, default=1)
    p.add_argument(
        "--sogutma-saat", type=float, help="Canlı başladıktan bu kadar saat sonra soğutma bozulmaya başlar"
    )
    p.add_argument("--rampa-saat", type=float, default=6, help="Bozulmanın tam değerine ulaşma süresi, saat")
    p.add_argument("--kat", type=float, default=1.10, help="Bozulmada ısıl direnç çarpanı")
    p.add_argument("--sure-saat", type=float, help="Canlı döngünün süresi; verilmezse Ctrl+C'ye kadar")
    p.add_argument("--epoch", default="trf-canli", help="Telemetri epoch'u; ikizinki sonuna -ikiz eklenir")
    p.add_argument("--cekilis", type=int, default=200)
    p.add_argument(
        "--hizli-saat", type=float, default=0, help="Canlı döngü bu kadar saat önce başlar, hızlı koşar"
    )
    a = p.parse_args(argv)  # fmt: skip

    url, token = os.environ.get("SWAPP_URL"), os.environ.get("SWAPP_PROXY_TOKEN")
    password = os.environ.get("SWAPP_PASSWORD")
    if not url or not token or not password:
        print("SWAPP_URL, SWAPP_PROXY_TOKEN ve SWAPP_PASSWORD ortam değişkenleri gerekli", file=sys.stderr)
        return 2
    step = timedelta(minutes=a.adim_dk)
    live_start = now_floor(step) - timedelta(hours=a.hizli_saat)
    start = live_start - timedelta(days=a.gecmis_gun)
    twin_epoch = a.epoch + "-ikiz"
    faults = ()
    if a.sogutma_saat is not None:
        at = live_start + timedelta(hours=a.sogutma_saat)
        faults = (CoolingDegradation(at, timedelta(hours=a.rampa_saat), a.kat, hold=timedelta(days=365)),)
        log(f"soğutma {at:%Y-%m-%d %H:%M} UTC'de bozulmaya başlayacak ({a.rampa_saat:g} saatte ×{a.kat:g})")
    world = plant(start, a.tohum, a.ortam, faults)

    try:
        # 1. Geçmiş
        history = list(run(world, start, live_start, step))
        counts = send(history, url, token, SOURCE, a.epoch)
        log(f"geçmiş: {len(history)} ölçüm gönderildi ({counts})")

        # 2. İkiz: SWAPP'tan oku, ayarlan, eğitimden sonrasını değerlendir
        session = Session(url, os.environ.get("SWAPP_USER", "engineer"), password)
        telemetry = read(session, start, live_start, a.epoch)
        rated = world.rating.lv_current
        obs = observations(telemetry, rated)
        train_end = start + timedelta(days=a.egitim[1])
        t0 = time.time()
        monitor = Monitor.fit(
            obs.window(start + timedelta(days=a.egitim[0]), train_end), world.nominal_params
        )
        live = LiveMonitor(monitor, rated, draws=a.cekilis)
        result = live.update([s for s in telemetry if s.source_time >= train_end])
        summary = Summarizer(
            SITE
        )  # geçmiş ve canlı döngü aynı özetleyiciyi sürdürür: yarım pencere kaybolmaz
        counts = send(samples(SITE, result) + summary.add(result), url, token, TWIN_SOURCE, twin_epoch)
        log(f"ikiz ayarlandı ({time.time() - t0:.0f} sn), geçmiş değerlendirildi: {counts}")
        report(result)

        # 3. Canlı döngü
        stop = live_start + timedelta(hours=a.sure_saat) if a.sure_saat else None
        at = live_start
        last_verdict, last_report = None, None
        if a.hizli_saat:
            log(f"canlı döngü {live_start:%m-%d %H:%M} UTC'den başlıyor; şimdiye kadar hızlı")
        while stop is None or at < stop:
            wait = (at - datetime.now(UTC)).total_seconds()
            if wait > 0:
                time.sleep(wait)
            fresh = list(run(world, at, at + step, step))
            send(fresh, url, token, SOURCE, a.epoch)
            arrived = read(session, at, at + step, a.epoch)
            result = live.update(arrived)
            if result is not None:
                send(samples(SITE, result) + summary.add(result), url, token, TWIN_SOURCE, twin_epoch)
                verdict = result.verdict_name(-1) if len(result.times) else last_verdict
                hourly = last_report is None or at - last_report >= timedelta(hours=1)
                if len(result.times) and (verdict != last_verdict or hourly or wait > 0):
                    if verdict != last_verdict and last_verdict is not None:
                        log(f"KARAR DEĞİŞTİ: {last_verdict} → {verdict}")
                    report(result)
                    last_report = at
                if result.excluded:
                    log(f"donmuş sayılan ölçüm: {', '.join(f'{t:%H:%M}' for t in result.excluded)}")
                last_verdict = verdict
            at += step
    except KeyboardInterrupt:
        log("durduruldu")
    except urllib.error.HTTPError as e:
        print(f"SWAPP reddetti: HTTP {e.code} {e.read()[:300].decode(errors='replace')}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"SWAPP'a ulaşılamadı ({url}): {e.reason}", file=sys.stderr)
        return 1
    return 0


def report(result) -> None:
    i = -1
    log(
        f"{result.times[i]:%m-%d %H:%M} üst yağ {result.measured_top_oil[i]:5.1f} °C, "
        f"sıcak nokta {result.hot_spot[i]:5.1f} °C [{result.hot_spot_low[i]:.1f}–{result.hot_spot_high[i]:.1f}], "
        f"c {result.cooling[i]:.3f}, b {result.bias[i]:+.2f} K, tespit {max(result.evidence_cooling[i], result.evidence_sensor[i]):.2f}×, "
        f"karar {result.verdict_name(i)}"
    )  # fmt: skip


if __name__ == "__main__":
    raise SystemExit(main())
