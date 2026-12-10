"""Читання історії вимірювань: GET /sensors/{sensor_id}/history?from=&to=&limit="""
import hmac
import json
import logging
import os
import re
from datetime import datetime, timezone

import pymysql
from pymysql.cursors import DictCursor

logger = logging.getLogger()
logger.setLevel(logging.INFO)

DB_HOST = os.environ["DB_HOST"]
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_NAME = os.environ["DB_NAME"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
EXPECTED_API_KEY = os.environ["API_KEY"]

DEFAULT_LIMIT = 100
MAX_LIMIT = 1000
SENSOR_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

# З'єднання живе між викликами в межах одного контейнера (Lambda перевикористовує його)
_conn = None


def get_conn():
    global _conn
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
            read_timeout=10,
            autocommit=True,
            cursorclass=DictCursor,
        )
    return _conn


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def parse_time(text):
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def format_time(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def parse_limit(raw):
    if raw is None:
        return DEFAULT_LIMIT
    if not re.fullmatch(r"\d{1,6}", str(raw)) or not 1 <= int(raw) <= MAX_LIMIT:
        raise ValueError(f"must be an integer between 1 and {MAX_LIMIT}")
    return int(raw)


def serialize(row):
    return {
        "sensor_id": row["sensor_id"],
        "sensor_type": row["sensor_type"],
        "value": row["value"],
        "unit": row["unit"],
        "location": {"lat": row["lat"], "lon": row["lon"]},
        "measured_at": format_time(row["measured_at"]),
        "deviation": row["deviation"],
        "is_anomaly": bool(row["is_anomaly"]),
        "anomaly_reason": row["anomaly_reason"],
    }


def lambda_handler(event, context):
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    given = headers.get("x-api-key", "")
    if not given or not hmac.compare_digest(given.encode(), EXPECTED_API_KEY.encode()):
        return response(401, {"error": "Unauthorized: invalid or missing x-api-key"})

    sensor_id = (event.get("pathParameters") or {}).get("sensor_id", "")
    query = event.get("queryStringParameters") or {}
    errors = []

    if not SENSOR_ID_RE.match(sensor_id):
        errors.append("sensor_id must be 1-64 characters: letters, digits, _ . : -")

    bounds = {}
    for name in ("from", "to"):
        if name in query:
            try:
                bounds[name] = parse_time(query[name])
            except ValueError:
                errors.append(f"'{name}' must be a valid ISO 8601 timestamp")

    try:
        limit = parse_limit(query.get("limit"))
    except ValueError as exc:
        errors.append(f"'limit' {exc}")
        limit = DEFAULT_LIMIT

    if "from" in bounds and "to" in bounds and bounds["from"] > bounds["to"]:
        errors.append("'from' must not be later than 'to'")

    if errors:
        return response(400, {"error": "; ".join(errors)})

    sql = (
        "SELECT sensor_id, sensor_type, `value`, unit, lat, lon, measured_at, "
        "deviation, is_anomaly, anomaly_reason "
        "FROM measurements WHERE sensor_id = %s"
    )
    args = [sensor_id]
    if "from" in bounds:
        sql += " AND measured_at >= %s"
        args.append(bounds["from"])
    if "to" in bounds:
        sql += " AND measured_at <= %s"
        args.append(bounds["to"])
    sql += " ORDER BY measured_at DESC LIMIT %s"
    args.append(limit)

    global _conn
    try:
        with get_conn().cursor() as cur:
            cur.execute(sql, args)
            rows = cur.fetchall()
    except pymysql.MySQLError as exc:
        _conn = None
        logger.error(json.dumps({"event": "history_db_error", "error": str(exc)}))
        return response(503, {"error": "Database is temporarily unavailable"})

    logger.info(json.dumps({"event": "history", "sensor_id": sensor_id, "returned": len(rows)}))
    return response(200, [serialize(r) for r in rows])
