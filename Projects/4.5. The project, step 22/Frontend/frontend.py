from flask import Flask, render_template_string, make_response, request, redirect, url_for
import os
import json
import time
import random
import requests

app = Flask(__name__)

# Configuration
CACHE_FILE_PATH = '/data/image_cache.json'
CACHE_DURATION_SECONDS = 600  # 10 minutes

# Target URL pointing to the Kubernetes Service of the backend
BACKEND_URL = os.environ.get("BACKEND_URL", "http://todo-backend-svc:2345/todos")
BACKEND_BASE_URL = BACKEND_URL.rsplit("/todos", 1)[0]


def get_cached_image():
    current_time = time.time()
    if os.path.exists(CACHE_FILE_PATH):
        try:
            with open(CACHE_FILE_PATH, 'r') as f:
                data = json.load(f)
            stored_timestamp = data.get('timestamp', 0)
            stored_seed = data.get('seed')
            if current_time - stored_timestamp <= CACHE_DURATION_SECONDS:
                print(f"✓ CACHE HIT: Serving seed '{stored_seed}'", flush=True)
                return f"https://picsum.photos/seed/{stored_seed}/1200/800", stored_timestamp
            else:
                print("✗ CACHE EXPIRED: Generating new seed.", flush=True)
        except Exception as e:
            print(f"Error reading cache: {e}", flush=True)

    new_seed = f"cache_{random.randint(1, 100000)}_{int(current_time)}"
    new_url = f"https://picsum.photos/seed/{new_seed}/1200/800"
    new_data = {'seed': new_seed, 'url': new_url, 'timestamp': current_time}

    try:
        os.makedirs(os.path.dirname(CACHE_FILE_PATH), exist_ok=True)
        with open(CACHE_FILE_PATH, 'w') as f:
            json.dump(new_data, f)
        print(f"✓ CACHE SAVED: New seed '{new_seed}' written to PV", flush=True)
    except Exception as e:
        print(f"Error writing cache: {e}", flush=True)

    return new_url, current_time


@app.route('/')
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
            todos = [f"Backend returned HTTP {response.status_code}"]
    except Exception as e:
        print(f"Error connecting to backend: {e}", flush=True)
        todos = ["Error loading todos from backend microservice"]

    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Todo App - Step 21</title>
        <style>
            body { font-family: Arial, sans-serif; text-align: center; padding: 30px; background: #f4f4f4; }
            .container { background: white; padding: 20px; border-radius: 8px; display: inline-block; max-width: 540px; width: 100%; box-shadow: 0 2px 10px rgba(0,0,0,0.1); box-sizing: border-box; }
            h1 { margin-top: 0; margin-bottom: 6px; }
            p.subtitle { margin-top: 0; margin-bottom: 14px; color: #555; font-size: 0.92em; }
            img.cached-img { max-width: 360px; max-height: 220px; width: 100%; object-fit: cover; border: 3px solid #333; border-radius: 4px; }
            .status-banner { margin-top: 14px; padding: 10px 12px; border-radius: 4px; font-size: 0.9em; text-align: left; }
            .status-warning { background: #fff3cd; color: #664d03; border-left: 4px solid #ffc107; }
            .status-error { background: #f8d7da; color: #842029; border-left: 4px solid #dc3545; }
            .input-section { margin-top: 20px; display: flex; gap: 10px; align-items: center; }
            .input-section input {
                flex: 1; padding: 10px; font-size: 14px;
                border: 2px solid #ddd; border-radius: 4px; box-sizing: border-box;
            }
            .btn-send {
                background-color: #4CAF50; color: white; padding: 10px 18px;
                border: none; border-radius: 4px; cursor: pointer;
                font-size: 14px; font-weight: bold; white-space: nowrap;
            }
            .btn-send:hover { background-color: #45a049; }
            .btn-break {
                background-color: #d9534f; color: white; padding: 10px 16px;
                border: none; border-radius: 4px; cursor: pointer;
                font-size: 14px; font-weight: bold; white-space: nowrap;
            }
            .btn-break:hover { background-color: #c9302c; }
            .todos-section { margin-top: 24px; text-align: left; width: 100%; }
            .todos-section h3 { margin-bottom: 12px; color: #333; }
            .todo-item {
                background-color: #f9f9f9; padding: 10px 12px; margin: 8px 0;
                border-left: 4px solid #4CAF50; border-radius: 4px; color: #333;
                display: flex; align-items: center; justify-content: space-between; gap: 10px;
            }
            .todo-item.done { border-left-color: #999; color: #777; text-decoration: line-through; }
            .todo-done { background-color: #6c757d; color: white; padding: 6px 10px;
                border: none; border-radius: 4px; cursor: pointer; white-space: nowrap; }
            .todo-done:disabled { background-color: #999; cursor: default; text-decoration: none; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Todo App</h1>
            <p class="subtitle">Image persists for 10 minutes even if container restarts.</p>
            <img class="cached-img" src="{{ img_url }}" alt="Cached Image">

            {% if status_msg %}
            <div class="status-banner {{ 'status-error' if status_type == 'error' else 'status-warning' }}">
                {{ status_msg }}
            </div>
            {% endif %}

            <form action="/add" method="POST" class="input-section">
                <input type="text" name="content" maxlength="140" placeholder="Enter a new todo (max 140 characters)" required>
                <button type="submit" class="btn-send">Send</button>
                <button type="submit" formaction="/break" formnovalidate class="btn-break">Break</button>
            </form>

            <div class="todos-section">
                <h3>Todos</h3>
                {% for todo in todos %}
                {% if todo is mapping %}
                <div class="todo-item {{ 'done' if todo.done }}">
                    <span>✓ {{ todo.content }}</span>
                    <form action="/done/{{ todo.id }}" method="POST">
                        <button type="submit" class="todo-done" {{ 'disabled' if todo.done }}>
                            {{ 'Done' if todo.done else 'Mark done' }}
                        </button>
                    </form>
                </div>
                {% else %}
                <div class="todo-item">✓ {{ todo }}</div>
                {% endif %}
                {% endfor %}
            </div>
        </div>
    </body>
    </html>
    """

    response = make_response(render_template_string(
        html_content,
        img_url=image_url,
        timestamp=timestamp,
        current_time=time.time(),
        todos=todos,
        status_msg=status_message,
        status_type=status_type,
    ))

    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response


@app.route('/add', methods=['POST'])
def add_todo():
    todo_content = request.form.get('content')
    if todo_content:
        try:
            requests.post(BACKEND_URL, json={"content": todo_content}, timeout=2)
        except Exception as e:
            print(f"Failed to save todo item: {e}", flush=True)

    return redirect(url_for('home'))


@app.route('/break', methods=['POST'])
def trigger_break():
    break_url = f"{BACKEND_BASE_URL}/break"
    try:
        resp = requests.post(break_url, timeout=2)
        if resp.status_code == 200:
            msg = "Break triggered: backend marked unhealthy. Readiness will drop to 0/1 and liveness probe will restart the pod."
            return redirect(url_for('home', status_msg=msg, status_type="warning"))
        msg = f"Break request returned HTTP {resp.status_code}."
        return redirect(url_for('home', status_msg=msg, status_type="error"))
    except Exception as e:
        print(f"Failed to trigger /break on backend: {e}", flush=True)
        msg = f"Failed to reach backend /break endpoint: {e}"
        return redirect(url_for('home', status_msg=msg, status_type="error"))


@app.route('/done/<int:todo_id>', methods=['POST'])
def mark_todo_done(todo_id):
    todo_url = f"{BACKEND_URL}/{todo_id}"
    try:
        resp = requests.put(todo_url, json={"done": True}, timeout=2)
        if resp.status_code == 200:
            return redirect(url_for('home'))
        msg = f"Could not mark todo done: HTTP {resp.status_code}"
        return redirect(url_for('home', status_msg=msg, status_type="error"))
    except Exception as e:
        print(f"Failed to mark todo {todo_id} done: {e}", flush=True)
        msg = f"Failed to reach backend while marking todo done: {e}"
        return redirect(url_for('home', status_msg=msg, status_type="error"))


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 3000))
    app.run(host='0.0.0.0', port=port, debug=True)