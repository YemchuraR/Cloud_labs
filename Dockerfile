FROM python:3.12-slim-bookworm

WORKDIR /code

# залежності окремим шаром, до коду (кеш шарів)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# не від root
RUN useradd --create-home appuser
USER appuser

EXPOSE 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]