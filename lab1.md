# Лабораторна робота 1. Розгортання застосунку в AWS

## Мета

Запакувати власний REST API у Docker-контейнер, описати інфраструктуру як код (Terraform) і розгорнути застосунок у хмарі AWS із керованою базою даних. Виконано завдання 1 і 2.

Публічна адреса застосунку: http://13.53.137.206:8080/docs (тимчасова)

## Завдання 1. Застосунок у контейнері

Застосунок — REST API на Python (FastAPI) для онлайн-банкінгу з базою MySQL 8 (клієнти, рахунки). Схема бази описана у файлі `db/init.sql` і створюється автоматично під час старту застосунку.

Основні рядки Dockerfile:

```dockerfile
FROM python:3.12-slim-bookworm
WORKDIR /code
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY db ./db
RUN useradd --create-home appuser
USER appuser
EXPOSE 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

Вимоги завдання:

- версія базового образу зафіксована (не `latest`);
- залежності встановлюються окремим шаром до копіювання коду;
- процес працює не від root (користувач `appuser`);
- `compose.yaml` піднімає застосунок разом із MySQL однією командою `docker compose up --build -d`, дані бази зберігаються у volume `db_data` і переживають `docker compose down`.

![docker compose ps](docs/screenshots/01-compose-local.jpg)

## Завдання 2. Розгортання в хмарі через Terraform

Інфраструктура в AWS (регіон eu-north-1) описана в каталозі `terraform/` і створюється командою `terraform apply`:

- ECR — приватний реєстр образів;
- RDS MySQL — керована база даних без публічної адреси;
- ECS Fargate — запуск контейнера з публічною IP;
- security group бази дозволяє порт 3306 лише від security group застосунку;
- IAM-роль задачі та CloudWatch Logs для логів.

Образ збирається і публікується в ECR самим Terraform. Рядок підключення до бази передається застосунку через змінні середовища, пароль задається у `terraform.tfvars`, який додано до `.gitignore` і не потрапляє в репозиторій. Команда `terraform destroy` видаляє всі ресурси.

![ECS: задача Running](docs/screenshots/06-aws-ecs.jpg)

![RDS: база Available](docs/screenshots/05-aws-rds.jpg)

Застосунок доступний за публічною адресою й працює з керованою базою: дані читаються через `GET /customers`, а новий запис створено через `POST /customers` (код 201).

![GET /customers на публічній адресі](docs/screenshots/08-get-customers-aws.jpg)

![POST /customers на публічній адресі](docs/screenshots/09-post-customers-aws.jpg)

## Висновки

Під час роботи застосунок було запаковано в Docker-образ, локально піднято разом із MySQL через Docker Compose, а потім за допомогою Terraform розгорнуто в AWS: образ у ECR, керована база в RDS, контейнер на ECS Fargate. Інфраструктура відтворюється з порожнього акаунта командою `terraform apply` та повністю прибирається командою `terraform destroy`.