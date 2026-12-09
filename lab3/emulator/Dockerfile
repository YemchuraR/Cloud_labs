FROM python:3.12-slim-bookworm

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY emulator.py config.example.json ./

RUN useradd --create-home appuser
USER appuser

ENV PYTHONUNBUFFERED=1
CMD ["python", "emulator.py"]