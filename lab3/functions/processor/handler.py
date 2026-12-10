"""Обробник телеметрії: SQS -> нормалізація і перевірки -> MySQL (ідемпотентно)."""
import json
import logging
import os
from datetime import timezone, datetime

import pymysql
from pymysql.cursors import DictCursor

logger = logging.getLogger()
logger.setLevel(logging.INFO)

DB_HOST = os.environ["DB_HOST"]
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_NAME = os.environ["DB_NAME"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]

REQUIRED = ("sensor_id", "sensor_type", "value", "unit", "location", "measured_at")

# Допустимі діапазони значень у канонічних одиницях (C, %, lx)
RANGES = {
    "temperature": (-50.0, 60.0),
    "humidity": (0.0, 100.0),
    "light": (0.0, 100000.0),
}
# Максимальний стрибок відносно попереднього вимірювання
SPIKE_LIMITS = {"temperature": 5.0, "humidity": 20.0}

SCHEMA = """
CREATE TABLE IF NOT EXISTS measurements (
  id BIGINT NOT NULL AUTO_INCREMENT,
  message_id VARCHAR(100) NOT NULL,
  sensor_id VARCHAR(64) NOT NULL,
  sensor_type VARCHAR(32) NOT NULL,
  `value` DOUBLE NOT NULL,
  unit VARCHAR(16) NOT NULL,
  lat DOUBLE NOT NULL,
  lon DOUBLE NOT NULL,
  measured_at DATETIME(3) NOT NULL,
  received_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  deviation DOUBLE NULL,
  is_anomaly TINYINT(1) NOT NULL DEFAULT 0,
  anomaly_reason VARCHAR(100) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_message_id (message_id),
  KEY idx_sensor_time (sensor_id, measured_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

INSERT_SQL = """
INSERT INTO measurements
  (message_id, sensor_id, sensor_type, `value`, unit, lat, lon, measured_at,
   deviation, is_anomaly, anomaly_reason)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE message_id = message_id
"""

PREVIOUS_SQL = """
SELECT `value` FROM measurements
WHERE sensor_id = %s AND measured_at < %s AND is_anomaly = 0
ORDER BY measured_at DESC LIMIT 1
"""

# З'єднання живе між викликами в межах одного контейнера (Lambda перевикористовує його)
_conn = None
_schema_ready = False


def get_conn():
    global _conn, _schema_ready
    if _conn is not None:
        try:
            _conn.ping(reconnect=True)
        except pymysql.MySQLError:
            _conn = None
    if _conn is None:
        _conn = pymysql.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            charset="utf8mb4",
            connect_timeout=5,
            autocommit=True,
            cursorclass=DictCursor,
        )
    if not _schema_ready:
        with _conn.cursor() as cur:
            cur.execute(SCHEMA)
        _schema_ready = True
    return _conn


def parse_time(text):
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def parse_message(record):
    body = json.loads(record["body"])
    missing = [k for k in REQUIRED if k not in body]
    if missing:
        raise ValueError(f"missing fields: {missing}")
    sensor_type = body["sensor_type"]
    if sensor_type not in RANGES:
        raise ValueError(f"unsupported sensor_type: {sensor_type}")
    raw = body["value"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("value must be a number")
    return {
        "sensor_id": str(body["sensor_id"]),
        "sensor_type": sensor_type,
        "value": float(raw),
        "unit": str(body["unit"]),
        "lat": float(body["location"]["lat"]),
        "lon": float(body["location"]["lon"]),
        "measured_at": parse_time(body["measured_at"]),
    }


def normalize(sensor_type, value, unit):
    """Перерахунок до канонічних одиниць. Повертає (значення, одиниця, примітка)."""
    u = unit.strip().lower().replace("°", "")
    if sensor_type == "temperature":
        if u in ("c", "celsius"):
            return value, "C", None
        if u in ("f", "fahrenheit"):
            return round((value - 32) * 5 / 9, 3), "C", None
        if u in ("k", "kelvin"):
            return round(value - 273.15, 3), "C", None
    elif sensor_type == "humidity":
        if u in ("%", "percent", "pct"):
            return value, "%", None
    elif sensor_type == "light":
        if u in ("lx", "lux"):
            return value, "lx", None
        if u == "klx":
            return round(value * 1000, 3), "lx", None
    return value, unit, "unknown_unit"


def analyze(sensor_type, value, previous, unit_note):
    """Діапазон, відхилення від попереднього вимірювання, позначення аномалії."""
    reasons = []
    low, high = RANGES[sensor_type]
    if value < low or value > high:
        reasons.append("out_of_range")
    deviation = None if previous is None else round(value - previous, 3)
    limit = SPIKE_LIMITS.get(sensor_type)
    if limit is not None and deviation is not None and abs(deviation) > limit:
        reasons.append("spike")
    if unit_note:
        reasons.append(unit_note)
    return deviation, bool(reasons), ",".join(reasons) or None


def process_one(conn, message_id, m):
    value, unit, unit_note = normalize(m["sensor_type"], m["value"], m["unit"])
    with conn.cursor() as cur:
        cur.execute(PREVIOUS_SQL, (m["sensor_id"], m["measured_at"]))
        row = cur.fetchone()
        previous = row["value"] if row else None
        deviation, anomaly, reason = analyze(m["sensor_type"], value, previous, unit_note)
        cur.execute(
            INSERT_SQL,
            (message_id, m["sensor_id"], m["sensor_type"], value, unit, m["lat"], m["lon"],
             m["measured_at"], deviation, int(anomaly), reason),
        )
        inserted = cur.rowcount > 0  # 0 -> такий message_id уже збережено (повторна доставка)
    logger.info(json.dumps({
        "event": "stored" if inserted else "duplicate_skipped",
        "message_id": message_id,
        "sensor_id": m["sensor_id"],
        "sensor_type": m["sensor_type"],
        "value": value,
        "unit": unit,
        "deviation": deviation,
        "anomaly": anomaly,
        "reason": reason,
    }))
    return inserted


def lambda_handler(event, context):
    global _conn
    conn = get_conn()
    failures = []
    parsed = []

    for record in event["Records"]:
        try:
            parsed.append((record["messageId"], parse_message(record)))
        except Exception as exc:  # непридатне повідомлення: SQS повторить, потім DLQ
            logger.error(json.dumps({"event": "invalid_message",
                                     "message_id": record["messageId"], "error": str(exc)}))
            failures.append({"itemIdentifier": record["messageId"]})

    # Стандартна черга не гарантує порядок, тому впорядковуємо пакет за часом вимірювання
    parsed.sort(key=lambda item: item[1]["measured_at"])

    stored = duplicates = 0
    for message_id, m in parsed:
        try:
            if process_one(conn, message_id, m):
                stored += 1
            else:
                duplicates += 1
        except Exception as exc:
            logger.error(json.dumps({"event": "processing_error",
                                     "message_id": message_id, "error": str(exc)}))
            failures.append({"itemIdentifier": message_id})
            if isinstance(exc, (pymysql.err.OperationalError, pymysql.err.InterfaceError)):
                _conn = None  # наступний виклик перепідключиться

    logger.info(json.dumps({"event": "batch_done", "received": len(event["Records"]),
                            "stored": stored, "duplicates": duplicates, "failed": len(failures)}))
    return {"batchItemFailures": failures}