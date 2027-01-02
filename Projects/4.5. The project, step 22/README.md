# Todo application on Kubernetes

This project deploys the Todo frontend and backend with PostgreSQL in the
`project` namespace. Kubernetes Services provide in-cluster access to the
frontend (`todo-frontend-svc`) and backend (`todo-backend-svc`).

## Exercise 4.5: Add todo completion

### Simple explanation

The app can currently create and display todos. The exercise asks you to add
the ability to mark one todo as completed.

1. Store a `done` status for every todo.
   - New todos should use `done: false`.
   - Completed todos should use `done: true`.

2. Give every todo an ID.

   ```json
   {
     "id": 3,
     "content": "Buy groceries",
     "done": false
   }
   ```

3. Add an update request for one todo:

   ```text
   PUT /todos/3
   ```

   Send this JSON:

   ```json
   {"done": true}
   ```

4. Add a button beside each unfinished todo. It can be named "Mark done".

5. When the button is clicked:

   ```text
   Click Mark done
     -> Frontend receives the click
     -> Frontend sends PUT /todos/<id>
     -> Backend updates PostgreSQL
     -> Page reloads
     -> Todo appears as completed
   ```

6. Show completed todos differently. For example, use strikethrough text or
   disable and rename the button to "Done".

7. If the supplied todo ID does not exist, the backend should return
   `404 Not Found`.

### Requirements

- Store a `done` status for every todo in PostgreSQL.
- Give each todo a unique ID.
- Support updating a todo with:

  ```http
  PUT /todos/<id>
  Content-Type: application/json

  {"done": true}
  ```

- Return `404 Not Found` when the todo ID does not exist.
- Display each todo and a "Mark done" or "Done" button in the frontend.
- Mark a completed todo visually, for example with strikethrough text.
- Keep existing todo creation and retrieval behavior working.

### Logical flow

1. The frontend requests todos from `GET /todos`.
2. The backend reads todo IDs, content, and done status from PostgreSQL.
3. The frontend displays the todos and, for each unfinished todo, a done button.
4. The browser submits `POST /done/<id>` to the frontend.
5. The frontend sends `PUT /todos/<id>` with `{"done": true}` to the backend.
6. The backend updates the matching PostgreSQL row.
7. The backend returns the updated todo or `404` if the ID does not exist.
8. The frontend reloads the page and displays the completed todo with its done
   status.

### Todo status flow

```mermaid
flowchart LR
    A[Todo created] -->|done = false| B[Not done]
    B -->|User selects Mark done| C[Frontend sends PUT /todos/id]
    C --> D[Backend updates PostgreSQL]
    D -->|done = true| E[Done]
    D -->|ID not found| F[404 Not Found]
    E --> G[Page shows strikethrough text]
```

### Implemented app logic

- The PostgreSQL `todos` table has:
  - `id`
  - `content`
  - `done`
- PostgreSQL initialization adds the `done` column when an older database does
  not already contain it.
- New todos are stored with `done = false`.
- `GET /todos` returns todo objects containing `id`, `content`, and `done`.
- `POST /todos` creates todos and returns the updated todo list.
- `PUT /todos/<id>` updates the matching todo to `done = true`.
- A request for a missing todo ID returns `404 Not Found`.
- The frontend displays one card per todo.
- Each unfinished todo has a "Mark done" button.
- Clicking the button submits `POST /done/<id>` to the frontend.
- The frontend forwards the update to `PUT /todos/<id>` on the backend.
- Completed todos use a grey style and strikethrough text.
- The "Done" button is disabled so the todo cannot be submitted again.

### Exposed endpoints

External requests are routed through the Gateway API and Kubernetes Services.
The `/todos` path prefix is sent to the backend, while `/` and frontend paths
are sent to the frontend.

| Endpoint | Method | Forwarded to |
|---|---|---|
| `/todos` | `GET` | Backend |
| `/todos` | `POST` | Backend |
| `/todos/<id>` | `PUT` | Backend |
| `/break` | `POST`, `GET` | Backend |
| `/` | `GET` | Frontend |
| `/add` | `POST` | Frontend |
| `/done/<id>` | `POST` | Frontend |
| `/break` | `POST` | Frontend |

`/healthz` is an internal backend health endpoint. Kubernetes readiness and
liveness probes call it directly on the backend pod's IP and port `3000`.
It is not routed to the backend through the Gateway or Ingress.

Example todo completion request:

```http
PUT /todos/3
Content-Type: application/json

{"done": true}
```

### Kubernetes service ports

| Service | Kubernetes service port | Application container port |
|---|---:|---:|
| `todo-frontend-svc` | `2345` | `3000` |
| `todo-backend-svc` | `2345` | `3000` |

### Completion flow

```mermaid
sequenceDiagram
    actor User
    participant Browser
    participant Frontend
    participant Backend
    participant PostgreSQL

    User->>Browser: Select "Mark done"
    Browser->>Frontend: POST /done/<id>
    Frontend->>Backend: PUT /todos/<id><br/>{"done": true}
    Backend->>PostgreSQL: UPDATE todos SET done=true WHERE id=<id>

    alt Todo exists
        PostgreSQL-->>Backend: Updated todo
        Backend-->>Frontend: 200 OK
        Frontend-->>Browser: Redirect to the todo page
        Browser-->>User: Show completed todo
    else Todo does not exist
        PostgreSQL-->>Backend: No matching row
        Backend-->>Frontend: 404 Not Found
        Frontend-->>Browser: Error status
    end
```

### Code changes

#### Modified files

- [Backend/backend.py](./Backend/backend.py)
  - Adds the PostgreSQL `done` column.
  - Stores new todos with `done = FALSE`.
  - Returns todo objects containing `id`, `content`, and `done`.
  - Implements `PUT /todos/<id>`.
- [Frontend/frontend.py](./Frontend/frontend.py)
  - Displays the "Mark done" or "Done" button.
  - Sends a POST request to `/done/<id>`.
  - Forwards the update to `PUT /todos/<id>` on the backend.
  - Displays completed todos with strikethrough text.

#### 1. Add the `done` column

The database initialization now creates the column and adds it to existing
databases:

```python
cur.execute(
    """
    ALTER TABLE todos
    ADD COLUMN IF NOT EXISTS done BOOLEAN NOT NULL DEFAULT FALSE;
    """
)
```

New todos are inserted with `done` set to `false`:

```python
cur.execute(
    "INSERT INTO todos (content, done) VALUES (%s, FALSE);",
    (new_content,),
)
```

#### 2. Return todo IDs and completion status

The todo list is returned as objects instead of plain strings:

```python
cur.execute("SELECT id, content, done FROM todos ORDER BY id;")
rows = cur.fetchall()

todos = [
    {"id": row[0], "content": row[1], "done": row[2]}
    for row in rows
]
return jsonify(todos), 200
```

#### 3. Add the PUT endpoint

The backend updates the row whose ID matches `todo_id`:

```python
@app.route("/todos/<int:todo_id>", methods=["PUT"])
def update_todo(todo_id):
    data = request.get_json(silent=True) or {}

    if not isinstance(data.get("done", True), bool):
        return jsonify({"error": "Done must be a boolean"}), 400

    cur.execute(
        "UPDATE todos SET done = %s WHERE id = %s "
        "RETURNING id, content, done;",
        (data["done"], todo_id),
    )
    row = cur.fetchone()

    if row is None:
        return jsonify({"error": "Todo not found"}), 404

    return jsonify(
        {"id": row[0], "content": row[1], "done": row[2]}
    ), 200
```

Example request:

```http
PUT /todos/3
Content-Type: application/json

{"done": true}
```

#### 4. Forward the update from the frontend

The frontend button submits to `/done/<id>`, then sends the actual PUT request
to the backend:

```python
@app.route('/done/<int:todo_id>', methods=['POST'])
def mark_todo_done(todo_id):
    todo_url = f"{BACKEND_URL}/{todo_id}"
    requests.put(todo_url, json={"done": True}, timeout=2)
    return redirect(url_for('home'))
```

#### 5. Display a completion control

The frontend renders completed todos differently and disables their button:

```html
<div class="todo-item {{ 'done' if todo.done }}">
    <span>{{ todo.content }}</span>
    <form action="/done/{{ todo.id }}" method="POST">
        <button type="submit" {{ 'disabled' if todo.done }}>
            {{ 'Done' if todo.done else 'Mark done' }}
        </button>
    </form>
</div>
```

## Deploy the application

From this directory, deploy the application resources with:

```bash
kubectl apply -k .
```

The Kustomization deploys the namespace, application configuration, database,
Deployments, Services, and the existing Ingress. The Gateway API resources are
applied separately after installing Envoy Gateway:

```bash
kubectl apply -f Gateway.yaml
kubectl apply -f manifests/Gateway_HTTPRoute.yaml
```

See [setupGatewayAPI_Envoy.md](setupGatewayAPI_Envoy.md) for installing Envoy
Gateway, how the Gateway API values map to this application, and how to verify
the route.

## Gateway routing in this project

The cluster already has the `eg` GatewayClass. `Gateway.yaml` creates the `eg`
Gateway in `envoy-gateway-system` and allows HTTPRoutes from `project`.
`manifests/Gateway_HTTPRoute.yaml` creates the HTTPRoute in `project` and sends
`/todos` to the backend and other paths to the frontend. Route backend ports
refer to Kubernetes Service ports, not container ports: both Services expose
port `2345` and forward traffic to application port `3000`.

## Namespace placement and route attachment

- **GatewayClass (`eg`)** is cluster-scoped, so it has no namespace. It
  identifies the Envoy Gateway controller that manages the Gateway.
- **Gateway (`eg`)** is in `envoy-gateway-system`, alongside the Envoy Gateway
  controller. Its listener allows HTTPRoutes from all namespaces.
- **HTTPRoute (`todo-route`)** is in `project`, alongside the frontend and
  backend Services. This lets its backend references resolve to those Services
  without cross-namespace backend permissions.

The route's `parentRefs` names the Gateway and its namespace
(`envoy-gateway-system`); `sectionName: http` selects the Gateway listener
named `http`. The listener's `allowedRoutes` setting permits this cross-namespace
attachment. In short, Envoy Gateway manages the shared
entry-point, while the app namespace owns its route and Services.
---
### Break Logic Works 

End-to-End1.Browser Clicks Break → Frontend Proxies to Backend:
`Step 1`.In frontend.py, the Break button submits a POST request to /break on the frontend (POST /break), which forwards a POST request to BACKEND_BASE_URL/break (for example, http://todo-backend-svc:2345/break). After receiving the response, the frontend redirects back to / with a warning or error banner.

**2.Backend Flips In-Memory Health Flag:**
`Step 2`.In todo-backend, the /break endpoint sets a process-local boolean flag (such as is_healthy = False). Because this flag lives in memory inside the running Python container process rather than in PostgreSQL, it immediately changes how /healthz responds—and gets wiped clean when the container restarts.  

**3./healthz Fails (HTTP 500):**  
`Step 3`.Your /healthz handler checks both is_healthy and database connectivity (such as SELECT 1;). Once is_healthy is False, /healthz immediately returns HTTP 500 (unhealthy), even though PostgreSQL itself is still healthy and holds your todos.  

**4.readinessProbe Pulls Pod Out of Service (0/1):**  
`Step 4`.Kubernetes periodically polls GET /healthz on port 3000 via readinessProbe. When /healthz returns 500, the pod becomes NotReady (0/1) and is removed from todo-backend-svc endpoints so new requests aren't routed to a broken instance.

**5.livenessProbe Restarts the Container & Resets State (1/1):**  
`Step 5`.Kubernetes also polls GET /healthz via livenessProbe. Once consecutive failures hit failureThreshold (for example, 3 failures × 5s = ~15s), Kubernetes restarts the backend container (incrementing RESTARTS). The new Python process starts fresh with is_healthy = True, /healthz returns 200, readinessProbe passes again (1/1), and your existing todos load from PostgreSQL.