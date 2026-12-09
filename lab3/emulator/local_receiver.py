"""Локальний приймач для перевірки емулятора: перевіряє x-api-key, валідує тіло, відповідає 202 або 400."""
import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API_KEY = os.getenv("API_KEY", "dev-key")
TYPES = {"temperature", "humidity", "light"}
counts = {"accepted": 0, "rejected": 0}
lock = threading.Lock()


def validate(msg):
    if not isinstance(msg, dict):
        return ["тіло має бути JSON-об'єктом"]
    errors = []
    if not isinstance(msg.get("sensor_id"), str) or not msg["sensor_id"]:
        errors.append("sensor_id")
    if msg.get("sensor_type") not in TYPES:
        errors.append("sensor_type")
    value = msg.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append("value")
    if not isinstance(msg.get("unit"), str):
        errors.append("unit")
    loc = msg.get("location")
    if not (isinstance(loc, dict) and all(isinstance(loc.get(k), (int, float)) for k in ("lat", "lon"))):
        errors.append("location")
    if not isinstance(msg.get("measured_at"), str):
        errors.append("measured_at")
    return errors


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.headers.get("x-api-key") != API_KEY:
            return self.reply(403, {"error": "Forbidden"})
        try:
            errors = validate(json.loads(raw))
        except ValueError:
            errors = ["тіло не є коректним JSON"]
        with lock:
            counts["rejected" if errors else "accepted"] += 1
        if errors:
            return self.reply(400, {"error": errors})
        self.reply(202, {"message_id": str(uuid.uuid4())})

    def log_message(self, *args):
        pass


def print_counts():
    while True:
        time.sleep(2)
        with lock:
            print(f"прийнято: {counts['accepted']}, відхилено: {counts['rejected']}", flush=True)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "9000"))
    threading.Thread(target=print_counts, daemon=True).start()
    print(f"Приймач слухає порт {port}, ключ: {API_KEY}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()