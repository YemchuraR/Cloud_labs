import base64
import math
import json
import os
from datetime import datetime
import boto3

sqs = boto3.client("sqs")
QUEUE_URL = os.environ["QUEUE_URL"]
EXPECTED_API_KEY = os.environ["API_KEY"]

REQUIRED_FIELDS = {"sensor_id", "sensor_type", "value", "unit", "location", "measured_at"}
ALLOWED_TYPES = {"temperature", "humidity", "light"}


def response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def validate_payload(data: object) -> str | None:
    if not isinstance(data, dict):
        return "Request body must be a JSON object"

    missing = sorted(REQUIRED_FIELDS - data.keys())
    if missing:
        return f"Missing required fields: {', '.join(missing)}"

    if not isinstance(data["sensor_id"], str) or not data["sensor_id"].strip():
        return "Field 'sensor_id' must be a non-empty string"

    if data["sensor_type"] not in ALLOWED_TYPES:
        return f"Field 'sensor_type' must be one of: {', '.join(sorted(ALLOWED_TYPES))}"

    val = data["value"]
    if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(val):
        return "Field 'value' must be a number"

    if not isinstance(data["unit"], str) or not data["unit"].strip():
        return "Field 'unit' must be a non-empty string"

    loc = data["location"]
    if not isinstance(loc, dict) or "lat" not in loc or "lon" not in loc:
        return "Field 'location' must be an object with 'lat' and 'lon'"

    lat, lon = loc["lat"], loc["lon"]
    if not isinstance(lat, (int, float)) or isinstance(lat, bool) or not (-90 <= lat <= 90):
        return "Field 'location.lat' must be a number between -90 and 90"
    if not isinstance(lon, (int, float)) or isinstance(lon, bool) or not (-180 <= lon <= 180):
        return "Field 'location.lon' must be a number between -180 and 180"

    measured_at = data["measured_at"]
    if not isinstance(measured_at, str):
        return "Field 'measured_at' must be an ISO 8601 string"
    try:
        datetime.fromisoformat(measured_at.replace("Z", "+00:00"))
    except ValueError:
        return "Field 'measured_at' must be a valid ISO 8601 UTC timestamp"

    return None


def lambda_handler(event: dict, context) -> dict:
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if headers.get("x-api-key") != EXPECTED_API_KEY:
        return response(401, {"error": "Unauthorized: invalid or missing x-api-key"})

    raw_body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")

    try:
        payload = json.loads(raw_body)
    except Exception:
        return response(400, {"error": "Malformed JSON body"})

    validation_error = validate_payload(payload)
    if validation_error:
        return response(400, {"error": validation_error})

    sqs_res = sqs.send_message(
        QueueUrl=QUEUE_URL,
        MessageBody=json.dumps(payload, ensure_ascii=False),
        MessageAttributes={
            "sensor_type": {
                "DataType": "String",
                "StringValue": payload["sensor_type"],
            }
        },
    )

    return response(
        202,
        {
            "status": "accepted",
            "message_id": sqs_res["MessageId"],
        },
    )