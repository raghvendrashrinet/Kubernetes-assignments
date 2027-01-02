import json
import os
import random
import time

import requests
from flask import Flask, make_response, redirect, render_template_string, request, url_for


app = Flask(__name__)

CACHE_FILE_PATH = "/data/image_cache.json"
CACHE_DURATION_SECONDS = 600
BACKEND_URL = os.environ.get("BACKEND_URL", "http://todo-backend-svc:2345/todos")
BACKEND_BASE_URL = BACKEND_URL.rsplit("/todos", 1)[0]


def get_cached_image():
    current_time = time.time()
    if os.path.exists(CACHE_FILE_PATH):
        try:
            with open(CACHE_FILE_PATH, "r") as cache_file:
                data = json.load(cache_file)
            stored_timestamp = data.get("timestamp", 0)
            stored_seed = data.get("seed")
            if current_time - stored_timestamp <= CACHE_DURATION_SECONDS:
                return f"https://picsum.photos/seed/{stored_seed}/1200/800", stored_timestamp
        except Exception as error:
            print(f"Error reading image cache: {error}", flush=True)

    new_seed = f"cache_{random.randint(1, 100000)}_{int(current_time)}"
    new_url = f"https://picsum.photos/seed/{new_seed}/1200/800"

    try:
        os.makedirs(os.path.dirname(CACHE_FILE_PATH), exist_ok=True)
        with open(CACHE_FILE_PATH, "w") as cache_file:
            json.dump(
                {"seed": new_seed, "url": new_url, "timestamp": current_time},
                cache_file,
            )
    except Exception as error:
        print(f"Error writing image cache: {error}", flush=True)

    return new_url, current_time


@app.route("/")
def home():
    image_url, timestamp = get_cached_image()
    status_message = request.args.get("status_msg", "")
    status_type = request.args.get("status_type", "info")

    todos = []
    try:
        response = requests.get(BACKEND_URL, timeout=2)
        if response.status_code == 200:
            todos = response.json()
        else:
            todos = [{"id": None, "content": f"Backend returned HTTP {response.status_code}", "done": False}]
    except Exception as error:
        print(f"Error connecting to backend: {error}", flush=True)
        todos = [{"id": None, "content": "Error loading todos from backend microservice", "done": False}]

    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Todo App - Step 23</title>
        <style>
            body { font-family: Arial, sans-serif; text-align: center; padding: 30px; background: #f4f4f4; }
            .container { background: white; padding: 20px; border-radius: 8px; display: inline-block; max-width: 620px; width: 100%; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
            img { max-width: 360px; max-height: 220px; width: 100%; object-fit: cover; border: 3px solid #333; border-radius: 4px; }
            .status-banner { margin-top: 14px; padding: 10px 12px; border-radius: 4px; text-align: left; }
            .status-warning { background: #fff3cd; color: #664d03; }
            .status-error { background: #f8d7da; color: #842029; }
            .input-section { margin-top: 20px; display: flex; gap: 10px; }
            .input-section input { flex: 1; padding: 10px; border: 2px solid #ddd; border-radius: 4px; }
            button { border: none; border-radius: 4px; cursor: pointer; padding: 10px 14px; color: white; font-weight: bold; }
            .send { background: #4CAF50; }
            .break { background: #d9534f; }
            .done { background: #777; }
            .todos-section { margin-top: 24px; text-align: left; }
            .todo-item { display: flex; justify-content: space-between; align-items: center; background: #f9f9f9; padding: 10px 12px; margin: 8px 0; border-left: 4px solid #4CAF50; border-radius: 4px; }
            .todo-item.completed { opacity: 0.65; border-left-color: #777; }
            .completed span { text-decoration: line-through; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Todo App</h1>
            <img src="{{ img_url }}" alt="Cached Image">

            {% if status_msg %}
            <div class="status-banner {{ 'status-error' if status_type == 'error' else 'status-warning' }}">
                {{ status_msg }}
            </div>
            {% endif %}

            <form action="/add" method="POST" class="input-section">
                <input type="text" name="content" maxlength="140" placeholder="Enter a todo" required>
                <button type="submit" class="send">Send</button>
                <button type="submit" formaction="/break" formnovalidate class="break">Break</button>
            </form>

            <div class="todos-section">
                <h3>Todos</h3>
                {% for todo in todos %}
                <div class="todo-item {{ 'completed' if todo.done }}">
                    <span>{{ todo.content }}</span>
                    {% if todo.id is not none %}
                    <form action="/done/{{ todo.id }}" method="POST">
                        <button type="submit" class="done" {{ 'disabled' if todo.done }}>
                            {{ 'Done' if todo.done else 'Mark done' }}
                        </button>
                    </form>
                    {% endif %}
                </div>
                {% endfor %}
            </div>
        </div>
    </body>
    </html>
    """

    response = make_response(render_template_string(
        html_content,
        img_url=image_url,
        todos=todos,
        status_msg=status_message,
        status_type=status_type,
        timestamp=timestamp,
    ))
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@app.route("/add", methods=["POST"])
def add_todo():
    todo_content = request.form.get("content")
    if todo_content:
        try:
            requests.post(BACKEND_URL, json={"content": todo_content}, timeout=2)
        except Exception as error:
            print(f"Failed to save todo: {error}", flush=True)
    return redirect(url_for("home"))


@app.route("/done/<int:todo_id>", methods=["POST"])
def mark_todo_done(todo_id):
    todo_url = f"{BACKEND_URL}/{todo_id}"
    try:
        requests.put(todo_url, json={"done": True}, timeout=2)
    except Exception as error:
        print(f"Failed to update todo {todo_id}: {error}", flush=True)
    return redirect(url_for("home"))


@app.route("/break", methods=["POST"])
def trigger_break():
    break_url = f"{BACKEND_BASE_URL}/break"
    try:
        response = requests.post(break_url, timeout=2)
        if response.status_code == 200:
            message = "Break triggered: backend marked unhealthy."
            return redirect(url_for("home", status_msg=message, status_type="warning"))
        message = f"Break request returned HTTP {response.status_code}."
        return redirect(url_for("home", status_msg=message, status_type="error"))
    except Exception as error:
        message = f"Failed to reach backend /break endpoint: {error}"
        return redirect(url_for("home", status_msg=message, status_type="error"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    app.run(host="0.0.0.0", port=port)
