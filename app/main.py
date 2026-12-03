import os
from datetime import date

import pymysql
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pymysql.cursors import DictCursor

app = FastAPI(title="Online Banking API")


def get_conn():
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        cursorclass=DictCursor,
        autocommit=True,
    )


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