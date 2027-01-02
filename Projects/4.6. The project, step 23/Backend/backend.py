import os
import sys
import asyncio
import json
import uuid
import psycopg2
from flask import Flask, jsonify, request
from nats.aio.client import Client as NATS

app = Flask(__name__)

# Database Connection Info from Environment Variables
DB_HOST = os.getenv("POSTGRES_HOST", "postgres-svc")
DB_NAME = os.getenv("POSTGRES_DB", "todo_db")
DB_USER = os.getenv("POSTGRES_USER", "todo_user")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "todo_password")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
NATS_URL = os.getenv("NATS_URL", "nats://nats-svc:4222")
NATS_SUBJECT = os.getenv("NATS_SUBJECT", "todos.events")

# Health state controlled by /break and reset automatically on container restart
is_healthy = True
db_initialized = False


def get_db_connection(timeout=3):
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASS,
        port=int(DB_PORT),
        connect_timeout=timeout,
    )


def init_db():
    """Ensure todos table exists once PostgreSQL is reachable."""
    global db_initialized
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS todos (
            id SERIAL PRIMARY KEY,
            content VARCHAR(255) NOT NULL,
            done BOOLEAN NOT NULL DEFAULT FALSE
        );
        """
    )
    cur.execute(
        "ALTER TABLE todos ADD COLUMN IF NOT EXISTS done BOOLEAN NOT NULL DEFAULT FALSE;"
    )
    conn.commit()
    cur.close()
    conn.close()
    db_initialized = True


try:
    init_db()
except Exception as e:
    print(f"[WARNING] Initial DB setup deferred (will retry in /healthz): {e}", file=sys.stderr, flush=True)


async def publish_todo_event(event_type, todo):
    nc = NATS()
    try:
        await nc.connect(
            servers=[NATS_URL],
            connect_timeout=2,
            reconnect_time_wait=1,
            max_reconnect_attempts=-1,
        )
        payload = {
            "event_id": str(uuid.uuid4()),
            "event": event_type,
            "todo": todo,
        }
        await nc.publish(NATS_SUBJECT, json.dumps(payload).encode("utf-8"))
        await nc.flush()
        print(f"[INFO] Published {event_type} event to {NATS_SUBJECT}", flush=True)
    except Exception as e:
        print(f"[ERROR] Failed to publish todo event: {e}", file=sys.stderr, flush=True)
    finally:
        if nc.is_connected:
            await nc.close()


def publish_event(event_type, todo):
    asyncio.run(publish_todo_event(event_type, todo))


@app.route("/healthz", methods=["GET"])
def healthz():
    global db_initialized
    if not is_healthy:
        print("[ERROR] /healthz failed: simulated break state is active.", file=sys.stderr, flush=True)
        return jsonify({"status": "unhealthy", "reason": "simulated break triggered"}), 500

    try:
        if not db_initialized:
            init_db()
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        cur.close()
        conn.close()
        return jsonify({"status": "ok"}), 200
    except Exception as e:
        print(f"[ERROR] /healthz DB check failed: {e}", file=sys.stderr, flush=True)
        return jsonify({"status": "unhealthy", "error": str(e)}), 500


@app.route("/break", methods=["POST", "GET"])
def break_app():
    global is_healthy
    is_healthy = False
    print("[WARNING] /break triggered: marking backend unhealthy for liveness/readiness probes.", file=sys.stderr, flush=True)
    return jsonify({"status": "broken", "message": "Backend marked unhealthy; waiting for probe failure/restart."}), 200


@app.route("/todos", methods=["GET"])
def get_todos():
    if not db_initialized:
        init_db()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, content, done FROM todos ORDER BY id;")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    todos = [
        {"id": row[0], "content": row[1], "done": row[2]}
        for row in rows
    ]
    return jsonify(todos), 200


@app.route("/todos", methods=["POST"])
def add_todo():
    if not db_initialized:
        init_db()
    data = request.get_json() or request.form
    new_content = data.get("content") if data else None

    print(f"[INFO] Incoming todo request: '{new_content}'", flush=True)

    if not new_content:
        print("[WARNING] Todo request rejected: Content is missing or empty.", file=sys.stderr, flush=True)
        return jsonify({"error": "Content required"}), 400

    if len(new_content) > 140:
        print(
            f"[REJECTED] Todo exceeds 140 character limit ({len(new_content)} chars): '{new_content}'",
            file=sys.stderr,
            flush=True,
        )
        return jsonify({"error": "Todo message must be 140 characters or fewer."}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO todos (content, done) VALUES (%s, FALSE) "
        "RETURNING id, content, done;",
        (new_content,),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    todo = {"id": row[0], "content": row[1], "done": row[2]}
    publish_event("todo.created", todo)
    return jsonify([todo]), 201


@app.route("/todos/<int:todo_id>", methods=["PUT"])
def update_todo(todo_id):
    if not db_initialized:
        init_db()
    data = request.get_json(silent=True) or {}

    if "done" not in data or not isinstance(data["done"], bool):
        return jsonify({"error": "Done must be a boolean"}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE todos SET done = %s WHERE id = %s "
        "RETURNING id, content, done;",
        (data["done"], todo_id),
    )
    row = cur.fetchone()

    if row is None:
        conn.close()
        return jsonify({"error": "Todo not found"}), 404

    conn.commit()
    cur.close()
    conn.close()

    todo = {"id": row[0], "content": row[1], "done": row[2]}
    publish_event("todo.updated", todo)
    return jsonify(todo), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000)