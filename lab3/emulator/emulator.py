"""Емулятор датчиків: три датчики надсилають вимірювання POST-запитами на приймач."""
import json
import logging
import os
import random
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests

log = logging.getLogger("emulator")


def load_config():
    path = Path(os.getenv("CONFIG_FILE", Path(__file__).with_name("config.example.json")))
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["target_url"] = os.getenv("TARGET_URL", cfg.get("target_url", ""))
    cfg["api_key"] = os.getenv("API_KEY", cfg.get("api_key", ""))
    cfg["run_seconds"] = int(os.getenv("RUN_SECONDS", cfg.get("run_seconds", 0)))
    for s in cfg["sensors"]:
        override = os.getenv(f"{s['sensor_type'].upper()}_INTERVAL_MS")
        if override:
            s["interval_ms"] = int(override)
        if not 20 <= s["interval_ms"] <= 100:
            sys.exit(f"{s['sensor_id']}: interval_ms має бути від 20 до 100, зараз {s['interval_ms']}")
    if not cfg["target_url"] or not cfg["api_key"]:
        sys.exit("Задай TARGET_URL і API_KEY (змінні середовища або config)")
    return cfg


class Stats:
    def __init__(self, ids):
        self.lock = threading.Lock()
        self.sent = dict.fromkeys(ids, 0)
        self.errors = dict.fromkeys(ids, 0)

    def add(self, sensor_id, ok):
        """Повертає загальну кількість помилок після додавання."""
        with self.lock:
            (self.sent if ok else self.errors)[sensor_id] += 1
            return sum(self.errors.values())

    def snapshot(self):
        with self.lock:
            return dict(self.sent), dict(self.errors)


_local = threading.local()


def session_for(cfg):
    if not hasattr(_local, "session"):
        session = requests.Session()
        session.headers.update({"x-api-key": cfg["api_key"], "Content-Type": "application/json"})
        _local.session = session
    return _local.session


def send(cfg, stats, inflight, payload):
    ok = False
    detail = ""
    try:
        resp = session_for(cfg).post(cfg["target_url"], json=payload, timeout=cfg.get("timeout_seconds", 5))
        ok = 200 <= resp.status_code < 300
        if not ok:
            detail = f"HTTP {resp.status_code}: {resp.text[:200]}"
    except requests.RequestException as exc:
        detail = str(exc)[:200]
    finally:
        inflight.release()
    total_errors = stats.add(payload["sensor_id"], ok)
    if not ok and total_errors <= 3:
        log.warning("Помилка надсилання (%s): %s", payload["sensor_id"], detail)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def run_sensor(sensor, cfg, stats, executor, inflight, stop):
    lo, hi = sensor["min"], sensor["max"]
    span = hi - lo
    value = random.uniform(lo, hi)
    interval = sensor["interval_ms"] / 1000
    anomaly_rate = cfg.get("anomaly_rate", 0.01)
    next_time = time.monotonic()
    while not stop.is_set():
        value = min(hi, max(lo, value + random.gauss(0, span * 0.01)))
        out = value
        if random.random() < anomaly_rate:  # зрідка вихід за діапазон, щоб обробці було що виявляти
            shift = span * random.uniform(0.2, 0.5)
            out = hi + shift if random.random() < 0.5 else lo - shift
        payload = {
            "sensor_id": sensor["sensor_id"],
            "sensor_type": sensor["sensor_type"],
            "value": round(out, 2),
            "unit": sensor["unit"],
            "location": {"lat": sensor["lat"], "lon": sensor["lon"]},
            "measured_at": now_iso(),
        }
        inflight.acquire()
        executor.submit(send, cfg, stats, inflight, payload)
        next_time += interval
        delay = next_time - time.monotonic()
        if delay > 0:
            stop.wait(delay)
        else:
            next_time = time.monotonic()  # відстали від графіка: не надсилаємо пачку наздоганяючи


def report(stats, started):
    sent, errors = stats.snapshot()
    elapsed = max(time.monotonic() - started, 0.001)
    total_sent, total_err = sum(sent.values()), sum(errors.values())
    per_sensor = ", ".join(f"{sid}: {sent[sid]}/{errors[sid]}" for sid in sent)
    log.info("Надіслано: %d, помилок: %d (%.0f повід./с) | за датчиками (ок/помилок): %s",
             total_sent, total_err, (total_sent + total_err) / elapsed, per_sensor)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    stats = Stats([s["sensor_id"] for s in cfg["sensors"]])
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    workers = cfg.get("workers", 32)
    executor = ThreadPoolExecutor(max_workers=workers)
    inflight = threading.BoundedSemaphore(workers * 2)
    started = time.monotonic()
    log.info("Старт: %d датчики, адреса %s, тривалість %s",
             len(cfg["sensors"]), cfg["target_url"], f"{cfg['run_seconds']} с" if cfg["run_seconds"] else "до Ctrl+C")

    threads = [threading.Thread(target=run_sensor, args=(s, cfg, stats, executor, inflight, stop), daemon=True)
               for s in cfg["sensors"]]
    for t in threads:
        t.start()

    every = cfg.get("log_interval_seconds", 5)
    last_report = started
    while not stop.wait(0.5):  # короткі кроки, щоб Ctrl+C працював і на Windows
        now = time.monotonic()
        if now - last_report >= every:
            report(stats, started)
            last_report = now
        if cfg["run_seconds"] and now - started >= cfg["run_seconds"]:
            break
    stop.set()
    for t in threads:
        t.join()
    executor.shutdown(wait=True)
    log.info("Зупинено.")
    report(stats, started)


if __name__ == "__main__":
    main()