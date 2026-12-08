import os
import time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

import pymysql
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pymysql.cursors import DictCursor


def get_conn():
    ssl = {"check_hostname": False} if os.getenv("DB_SSL", "false").lower() == "true" else None
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        cursorclass=DictCursor,
        autocommit=True,
        ssl=ssl,
    )


def init_db():
    """Створює таблиці й початкові дані з db/init.sql (повторний запуск безпечний)."""
    sql_path = Path(__file__).resolve().parent.parent / "db" / "init.sql"
    lines = [
        line for line in sql_path.read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("--")
    ]
    statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]

    for _ in range(30):
        try:
            conn = get_conn()
            break
        except pymysql.err.OperationalError:
            time.sleep(2)
    else:
        raise RuntimeError("Database is not reachable")

    with conn, conn.cursor() as cur:
        for stmt in statements:
            up = stmt.upper()
            if up.startswith("CREATE DATABASE") or up.startswith("USE "):
                continue
            cur.execute(stmt)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Online Banking API", lifespan=lifespan)


class CustomerIn(BaseModel):
    first_name: str
    last_name: str
    date_of_birth: date
    email: str
    phone: str | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/customers")
def list_customers():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM customers ORDER BY customer_id")
        return cur.fetchall()


@app.post("/customers", status_code=201)
def create_customer(c: CustomerIn):
    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO customers (first_name, last_name, date_of_birth, email, phone) "
                "VALUES (%s, %s, %s, %s, %s)",
                (c.first_name, c.last_name, c.date_of_birth, c.email, c.phone),
            )
            return {"customer_id": cur.lastrowid, **c.model_dump()}
    except pymysql.err.IntegrityError:
        raise HTTPException(status_code=409, detail="Email or phone already exists")


@app.get("/accounts")
def list_accounts():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM accounts ORDER BY account_id")
        return cur.fetchall()