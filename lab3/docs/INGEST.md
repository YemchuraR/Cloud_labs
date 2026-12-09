# Приймання даних у чергу (Завдання 2)

## Архітектура вузла приймання

Потік вхідних даних реалізовано через **Amazon API Gateway (HTTP API)** -> **AWS Lambda (`iot-lab3-ingest`)** -> **Amazon SQS (`iot-lab3-telemetry-queue`)**. Конфігурацію описано у [`lab3/terraform/ingest.tf`](../terraform/ingest.tf), а код приймача — у [`lab3/functions/ingest/handler.py`](../functions/ingest/handler.py).

Приймач виконує лише три швидкі операції:
1. Перевіряє заголовок автентифікації `x-api-key` (інакше повертає `401 Unauthorized`).
2. Валідує структуру JSON та типи обов'язкових полів (інакше повертає `400 Bad Request` з описом помилки).
3. Публікує валідне повідомлення у чергу SQS без обробки та повертає `202 Accepted` із `message_id`.

## Схема вхідного повідомлення

| Поле | Тип | Обов'язкове | Опис та обмеження |
| :--- | :--- | :--- | :--- |
| `sensor_id` | `string` | Так | Унікальний ідентифікатор датчика (наприклад, `"temp-01"`) |
| `sensor_type` | `string` | Так | Одне зі значень: `"temperature"`, `"humidity"`, `"light"` |
| `value` | `number` | Так | Числове значення вимірювання |
| `unit` | `string` | Так | Одиниця виміру (`"C"`, `"%"`, `"lx"`) |
| `location` | `object` | Так | Географічні координати: `{"lat": -90..90, "lon": -180..180}` |
| `measured_at` | `string` | Так | Час вимірювання у форматі ISO 8601 в UTC (`"2026-12-09T12:30:00Z"`) |

## Приклади запитів `curl`

### 1. Валідний запит (`202 Accepted`)
```bash
curl -i -X POST "$INGEST_URL" \
  -H "Content-Type: application/json" \
  -H "x-api-key: $API_KEY" \
  -d '{
    "sensor_id": "temp-01",
    "sensor_type": "temperature",
    "value": 23.4,
    "unit": "C",
    "location": {"lat": 49.0332, "lon": 24.3653},
    "measured_at": "2026-12-09T12:30:00Z"
  }'