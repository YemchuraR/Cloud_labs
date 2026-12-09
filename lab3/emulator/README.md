# Емулятор IoT-датчиків

Емулює три датчики (температура, вологість, освітленість). Кожен надсилає окремий `POST` із JSON:
`sensor_id`, `sensor_type` (`temperature` | `humidity` | `light`), `value`, `unit`,
`location` (`lat`, `lon`), `measured_at` (ISO 8601, UTC). Приблизно 1% значень свідомо виходить
за допустимий діапазон, щоб обробка могла виявляти аномалії.

## Конфігурація

Файл `config.example.json`: перелік датчиків, інтервал кожного (`interval_ms`, 20-100 мс), діапазон і координати.
Змінні середовища мають пріоритет:

| Змінна | Призначення |
| --- | --- |
| `TARGET_URL` | адреса приймача (обов'язкова) |
| `API_KEY` | ключ доступу, надсилається в заголовку `x-api-key` (обов'язкова) |
| `RUN_SECONDS` | тривалість роботи; `0` або не задано: до Ctrl+C |
| `TEMPERATURE_INTERVAL_MS`, `HUMIDITY_INTERVAL_MS`, `LIGHT_INTERVAL_MS` | інтервал датчика |
| `CONFIG_FILE` | шлях до іншого файлу конфігурації |

## Локальний запуск

```
pip install -r requirements.txt
python local_receiver.py                 # у першому терміналі (ключ за замовчуванням dev-key)
python emulator.py                       # у другому терміналі, після задання TARGET_URL і API_KEY
```

## Запуск у Docker

```
docker build -t sensor-emulator .
docker run --rm -e TARGET_URL=http://host.docker.internal:9000/ingest -e API_KEY=dev-key -e RUN_SECONDS=20 sensor-emulator
```

## Журнал

Кожні 5 секунд і при завершенні: кількість успішно надісланих повідомлень, кількість помилок
(не 2xx або збій мережі) і розбивка за датчиками.