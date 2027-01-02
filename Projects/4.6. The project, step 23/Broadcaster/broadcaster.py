import asyncio
import json
import os
import sys

import requests
from nats.aio.client import Client as NATS


NATS_URL = os.getenv("NATS_URL", "nats://nats-svc:4222")
NATS_SUBJECT = os.getenv("NATS_SUBJECT", "todos.events")
NATS_QUEUE = os.getenv("NATS_QUEUE", "broadcaster")
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
WEBHOOK_TIMEOUT = float(os.getenv("WEBHOOK_TIMEOUT", "5"))
SEEN_EVENT_IDS = set()
MAX_SEEN_EVENT_IDS = 10000


def format_message(event):
    todo = event.get("todo", {})
    action = "created" if event.get("event") == "todo.created" else "updated"
    todo_id = todo.get("id", "?")
    content = todo.get("content", "")
    done = todo.get("done", False)

    status = "done" if done else "not done"
    return f"Todo {todo_id} was {action}: {content} ({status})"


def forward_to_webhook(event):
    if not WEBHOOK_URL:
        print(
            "[WARNING] WEBHOOK_URL is not configured; message was not forwarded.",
            file=sys.stderr,
            flush=True,
        )
        return False

    payload = {
        "user": "bot",
        "message": format_message(event),
    }

    try:
        response = requests.post(
            WEBHOOK_URL,
            json=payload,
            timeout=WEBHOOK_TIMEOUT,
        )
        response.raise_for_status()
        print(
            f"[INFO] Forwarded event {event.get('event_id')} "
            f"to webhook: HTTP {response.status_code}",
            flush=True,
        )
        return True
    except requests.RequestException as e:
        print(
            f"[ERROR] Failed to forward event {event.get('event_id')}: {e}",
            file=sys.stderr,
            flush=True,
        )
        return False


async def run():
    nc = NATS()

    async def message_handler(message):
        try:
            event = json.loads(message.data.decode("utf-8"))
            event_id = event.get("event_id")
            if event_id and event_id in SEEN_EVENT_IDS:
                print(
                    f"[INFO] Skipping duplicate event {event_id}",
                    flush=True,
                )
                return
            forward_to_webhook(event)
            if event_id:
                SEEN_EVENT_IDS.add(event_id)
                if len(SEEN_EVENT_IDS) > MAX_SEEN_EVENT_IDS:
                    SEEN_EVENT_IDS.clear()
        except json.JSONDecodeError as e:
            print(f"[ERROR] Invalid NATS JSON payload: {e}", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[ERROR] Broadcaster handler failed: {e}", file=sys.stderr, flush=True)

    try:
        await nc.connect(
            servers=[NATS_URL],
            connect_timeout=5,
            reconnect_time_wait=2,
            max_reconnect_attempts=-1,
        )
        await nc.subscribe(
            NATS_SUBJECT,
            queue=NATS_QUEUE,
            cb=message_handler,
        )
        await nc.flush()
        print(
            f"[INFO] Broadcaster connected to {NATS_URL}; "
            f"subject={NATS_SUBJECT}; queue={NATS_QUEUE}",
            flush=True,
        )

        while True:
            await asyncio.sleep(3600)
    except Exception as e:
        print(f"[ERROR] Broadcaster connection failed: {e}", file=sys.stderr, flush=True)
        raise
    finally:
        if nc.is_connected:
            await nc.close()


if __name__ == "__main__":
    asyncio.run(run())
