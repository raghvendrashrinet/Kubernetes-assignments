# Todo application on Kubernetes

## Exercise 4.6: Todo notifications with NATS

For a complete beginner-friendly explanation of NATS, see [NATS.md](NATS.md).

### Goal in simple words

When a todo is created or updated, the backend sends a notification to **NATS**.
A separate service called **broadcaster** receives the notification and forwards
it to an external chat or webhook service.

The important behavior is that **one todo event produces one external message**,
even if six broadcaster pods are running.

```mermaid
flowchart LR
    A[Browser or API client] -->|Create or update todo| B[Frontend]
    B --> C[Backend]
    C -->|Save todo in PostgreSQL| D[(PostgreSQL)]
    C -->|East-west traffic: publish todo event| E[(NATS)]
    E -->|One NATS consumer receives event| F[broadcaster]
    F -->|HTTP request| G[Discord, Telegram, Slack, or generic webhook]

    style E fill:#7aa2f7,stroke:#1a1b26,color:#1a1b26
    style F fill:#bb9af7,stroke:#1a1b26,color:#1a1b26
    style G fill:#9ece6a,stroke:#1a1b26,color:#1a1b26
```
```
Backend → NATS → Broadcaster → Chat/webhook
```
### East-west and north-south traffic

The todo event sent through NATS is **east-west traffic**:

- It moves between services inside the Kubernetes cluster.
- The backend publishes the message.
- NATS carries it within the cluster.
- One broadcaster pod receives it.

The external request from broadcaster to Discord, Telegram, Slack, or a generic
webhook is **north-south traffic**:

- It moves from inside the cluster to a service outside the Kubernetes cluster.
- This outbound request requires network access and, for private services,
  appropriate credentials or secrets.

```mermaid
flowchart LR
    Browser[Browser] -->|North-south traffic: user request| Frontend
    Frontend -->|East-west traffic| Backend
    Backend -->|East-west traffic: NATS publish| NATS[(NATS)]
    NATS -->|East-west traffic: queue delivery| Broadcaster
    Broadcaster -->|North-south traffic: external webhook| External[External chat service]

    style NATS fill:#7aa2f7,stroke:#1a1b26,color:#1a1b26
    style Broadcaster fill:#bb9af7,stroke:#1a1b26,color:#1a1b26
```

### NATS as an asynchronous message broker

NATS is the **message broker** used for asynchronous communication in this
exercise.

When the backend publishes a todo event:

1. PostgreSQL first saves or updates the todo.
2. The backend publishes a small event message to NATS.
3. The backend continues its response to the frontend.
4. NATS delivers the event to a broadcaster consumer.
5. The broadcaster sends the event to the external chat service.

This is **asynchronous communication** because the backend does not wait for
the chat service or the broadcaster to finish delivering the notification.
NATS temporarily connects the two parts of the system without making them call
each other directly.

```mermaid
sequenceDiagram
    participant Backend
    participant NATS
    participant Broadcaster
    participant Chat as External chat service

    Backend->>NATS: Publish todo event
    NATS-->>Backend: Publish accepted
    Note over Backend,NATS: Backend work continues independently
    NATS->>Broadcaster: Deliver one todo event
    Broadcaster->>Chat: Send notification
```

Benefits of this design:

- The backend does not need the external chat service to be available while
  saving a todo.
- The broadcaster can be scaled independently from the backend.
- Work can be distributed across broadcaster replicas using a NATS queue.
- Backend and broadcaster can be updated or restarted without requiring direct
  one-to-one communication.

### Synchronous communication

Synchronous communication is a direct request-response pattern. The caller
sends a request and waits for the receiver to respond before continuing.

Common synchronous protocols in Kubernetes applications are:

- **HTTP/REST**, using requests such as `GET`, `POST`, `PUT`, and `DELETE`
- **gRPC**, using strongly typed remote procedure calls

This project already uses synchronous HTTP communication:

```text
Browser -> Frontend
Frontend -> Backend: PUT /todos/3
Backend -> PostgreSQL: UPDATE todo
Backend -> Frontend: 200 OK
Frontend -> Browser: redirect or response
```

The broadcaster may also use synchronous HTTP when it calls the external chat
service:

```text
Broadcaster -> POST https://chat-service.example/webhook
Chat service -> 200 OK
```

```mermaid
sequenceDiagram
    participant Caller
    participant Service

    Caller->>Service: HTTP/gRPC request
    Service-->>Caller: Response or error
    Note over Caller,Service: Caller waits for the response
```

### Asynchronous versus synchronous communication

| Topic | Synchronous: HTTP or gRPC | Asynchronous: NATS |
|---|---|---|
| Pattern | Direct request and response | Publish and consume a message |
| Caller waits | Yes | Usually no |
| Receiver | Called by a known endpoint | Subscribes to a subject |
| Coupling | Caller knows the service address | Caller only knows the broker and subject |
| Failure | Caller receives an immediate error | Delivery can be retried or missed depending on configuration |
| Scaling | Scale and load-balance the service | Scale consumers and use a queue group |
| Example | `PUT /todos/3` | Publish `todo.updated` to `todos.events` |

In this exercise, HTTP/REST and gRPC are useful for direct API calls, while
NATS is useful for broadcasting a todo event without coupling the backend to
the broadcaster or external chat service.

### Exercise requirements

1. **Publish from the backend**
   - Send a NATS message after successfully saving or updating a todo.
   - Do not publish if the database operation fails.

2. **Create a broadcaster service**
   - Subscribe to the same NATS subject used by the backend.
   - Convert the todo event into the payload format required by the external
     service.

3. **Forward the notification externally**
   - Discord is an option.
   - Telegram is an option.
   - Slack is an option.
   - Generic is an option: set a webhook URL with an environment variable and
     send a payload such as:

     ```json
     {
       "user": "bot",
       "message": "A todo was created"
     }
     ```

4. **Prevent duplicates when scaled**
   - Deploy six broadcaster replicas.
   - All replicas must subscribe to NATS.
   - NATS queue subscriptions must give each message to only one replica.
   - The external service should receive no duplicate notification.

5. **Messages may be lost, but duplicates must not happen**
   - Randomly missing a notification while a service is unavailable is acceptable.
   - The system must not send the same todo event more than once.

### Event flow

```mermaid
sequenceDiagram
    actor User
    participant Frontend
    participant Backend
    participant PostgreSQL
    participant NATS
    participant Broadcaster
    participant ExternalService

    User->>Frontend: Create or update todo
    Frontend->>Backend: POST /todos or PUT /todos/id
    Backend->>PostgreSQL: Insert or update todo

    alt Database operation succeeds
        PostgreSQL-->>Backend: Saved todo
        Backend->>NATS: Publish todo event
        NATS->>Broadcaster: Deliver event to one queue subscriber
        Broadcaster->>ExternalService: Send formatted notification
        ExternalService-->>Broadcaster: 2xx success
        Backend-->>Frontend: 200 or 201 response
    else Database operation fails
        PostgreSQL-->>Backend: Database error
        Backend-->>Frontend: 5xx response
        Note over NATS,ExternalService: No notification is published
    end
```

### NATS subject and example payload

The exact subject name is a project implementation choice. A clear design is:

```text
todos.events
```

Example backend payload:

```json
{
  "event": "todo.created",
  "todo": {
    "id": 3,
    "content": "Buy groceries",
    "done": false
  }
}
```

Example update payload:

```json
{
  "event": "todo.updated",
  "todo": {
    "id": 3,
    "content": "Buy groceries",
    "done": true
  }
}
```

The external payload is service-specific. For Generic webhook delivery, the
suggested payload is:

```json
{
  "user": "bot",
  "message": "Todo 3 was created: Buy groceries"
}
```

### Scaling without duplicates

NATS **queue subscriptions** divide incoming work between broadcaster replicas.
A normal publish/subscribe subscription gives every connected subscriber a copy;
a queue subscription delivers each message to only one subscriber in the group.

```mermaid
flowchart LR
    N[NATS subject todos.events] --> Q{Queue group: broadcaster}
    Q -->|one message| B1[broadcaster 1]
    Q -->|next message| B2[broadcaster 2]
    Q -->|next message| B3[broadcaster 3]
    Q -->|other replicas| B4[broadcaster 4-6]
    B1 --> E[External service]
    B2 --> E
    B3 --> E
    B4 --> E
```

Recommended delivery behavior:

- Ack the NATS message only after the external HTTP request succeeds.
- Acknowledge failures according to the chosen NATS subscription library.
- Keep webhook delivery deterministic and avoid repeated publishing.
- Store or deduplicate event IDs if a service guarantees-at-least-once redelivery.

### New project structure

The new broadcaster files can live in a separate folder:

```text
4.6. The project, step 23/
├── Backend/
│   ├── backend.py
│   ├── Dockerfile
│   └── requirements.txt
├── Broadcaster/
│   ├── broadcaster.py
│   ├── Dockerfile
│   └── requirements.txt
├── Frontend/
│   ├── frontend.py
│   ├── Dockerfile
│   └── requirements.txt
└── manifests/
    ├── nats.yaml
    ├── broadcaster-deployment.yaml
    └── broadcaster-svc.yaml
```

The broadcaster does not need a public Kubernetes Service unless it exposes a
health endpoint that Kubernetes needs to reach. It is enough to run it as a
Deployment with six replicas.

### Required Kubernetes configuration

Backend environment variables:

| Variable | Example | Purpose |
|---|---|---|
| `NATS_URL` | `nats://nats-svc:4222` | NATS connection address |
| `NATS_SUBJECT` | `todos.events` | Subject for todo events |

Broadcaster environment variables:

| Variable | Example | Purpose |
|---|---|---|
| `NATS_URL` | `nats://nats-svc:4222` | NATS connection address |
| `NATS_SUBJECT` | `todos.events` | Subject for todo events |
| `NATS_QUEUE` | `broadcaster` | Queue group name |
| `WEBHOOK_URL` | `https://example.com/hook` | Generic external endpoint |

Secrets must be used for Discord, Telegram, Slack, or webhook credentials.

## Implementation status

Step 23 is implemented with:

- Todo IDs and completion status in PostgreSQL
- `POST /todos` for todo creation
- `PUT /todos/<id>` for todo completion updates
- NATS publishing after successful database writes
- A separate broadcaster deployment
- One `broadcaster` queue group shared by six replicas
- Generic webhook forwarding with `WEBHOOK_URL`
- In-memory event-ID deduplication inside the broadcaster

The broadcaster is deployed with six replicas by default.

### How NATS and broadcaster are deployed

NATS and the broadcaster are **different Kubernetes workloads**:

| Workload | Kubernetes resource | Replicas | Responsibility |
|---|---|---:|---|
| NATS | Deployment `nats` and Service `nats-svc` | 1 | Broker that accepts publications and routes messages to subscribers |
| Broadcaster | Deployment `broadcaster` | 6 | Application workers that subscribe to `todos.events` and send webhook requests |

The corresponding files are:

- [`manifests/nats.yaml`](manifests/nats.yaml) creates the NATS Deployment
  (`nats`, one pod) and the internal NATS Service (`nats-svc`).
- [`Broadcaster/broadcaster.py`](Broadcaster/broadcaster.py) is the broadcaster
  application. Each running copy connects to NATS and subscribes to
  `todos.events` in the `broadcaster` queue group.
- [`manifests/broadcaster-deployment.yaml`](manifests/broadcaster-deployment.yaml)
  runs six broadcaster pods.
- [`Backend/backend.py`](Backend/backend.py) publishes `todo.created` and
  `todo.updated` messages after successfully saving a todo in PostgreSQL.

The backend and broadcaster connect to NATS using the in-cluster address
`nats://nats-svc:4222`. The NATS Service exposes port `4222` for client
connections and `8222` for monitoring. It is an internal ClusterIP Service,
not an external/public endpoint.

The broadcaster does not need its own Kubernetes Service: it makes outbound
connections to NATS and the configured webhook, and does not receive inbound
application requests. Each broadcaster replica uses the same queue group,
`broadcaster`, so a published message is delivered to one active queue member
rather than broadcast to all six.

```mermaid
flowchart LR
    Backend[Backend Pod] -->|nats://nats-svc:4222| SVC[NATS Service]
    SVC --> NATS[NATS Pod - 1 replica]
    NATS -->|Queue: broadcaster| B1[Broadcaster Pod 1]
    NATS -->|Queue: broadcaster| B2[Broadcaster Pod 2]
    NATS -->|Queue: broadcaster| B6[Broadcaster Pods 3-6]
    B1 --> Webhook[External webhook]
    B2 --> Webhook
    B6 --> Webhook
```

The NATS container is started with JetStream enabled (`-js`), but this
application currently uses ordinary Core NATS publish/subscribe; it does not
configure a JetStream stream or durable consumer. Core NATS does not store
messages or use message acknowledgments, so events can be missed if no
subscriber is connected at publish time. The shared queue group load-balances
messages among connected broadcaster replicas; it is not a persistent queue
and does not by itself provide exactly-once delivery.

### Who receives the message?

There are two separate message deliveries:

1. **NATS delivers the todo event to one broadcaster pod** in the shared
   `broadcaster` queue group. The broadcaster—not Discord—receives the NATS
   message.
2. The broadcaster formats the event and sends an HTTP POST to the URL in
   `WEBHOOK_URL`. That URL is the external recipient.

This project currently implements the **Generic webhook** option. It does not
send directly to Discord, Telegram, or Slack. `WEBHOOK_URL` is empty by
default, so as currently configured the broadcaster logs a warning and does
not send the message to any external chat service. Configure a real webhook
URL to enable external delivery:

```bash
kubectl set env deployment/broadcaster \
  WEBHOOK_URL="https://your-webhook-endpoint" \
  -n project
```

The webhook endpoint (or a service listening at that URL) receives JSON like:

```json
{
  "user": "bot",
  "message": "Todo 5 was created: NATS exercise test (not done)"
}
```

To use Discord instead, the broadcaster would need to send the payload format
required by a Discord webhook URL. That is not configured in the current
implementation.

## Build and push images

Build and push the three application images:

```bash
docker build -t raghvendrashrinet/projects:todo-backend4.6 Backend
docker push raghvendrashrinet/projects:todo-backend4.6

docker build -t raghvendrashrinet/projects:todo-frontend4.6 Frontend
docker push raghvendrashrinet/projects:todo-frontend4.6

docker build -t raghvendrashrinet/projects:todo-broadcaster Broadcaster
docker push raghvendrashrinet/projects:todo-broadcaster
```

## Configure the external webhook

Set the Generic external service URL after deployment:

```bash
kubectl set env deployment/broadcaster \
  WEBHOOK_URL="https://example.com/webhook" \
  -n project
```

The broadcaster sends this JSON payload:

```json
{
  "user": "bot",
  "message": "Todo 5 was created: NATS exercise test (not done)"
}
```

For Discord, Telegram, or Slack, replace the generic forwarding URL and payload
format in `Broadcaster/broadcaster.py` with the selected service API format.

### Test cases

#### 1. Create a todo

Create a todo and verify:

- PostgreSQL contains the todo.
- NATS receives one `todo.created` event.
- The external service receives one notification.

#### 2. Update a todo

Mark a todo as completed and verify:

- PostgreSQL contains the updated `done` status.
- NATS receives one `todo.updated` event.
- The external service receives one update notification.

#### 3. Run six replicas

```bash
kubectl scale deployment broadcaster --replicas=6 -n project
kubectl get pods -n project -w
```

Create or update a todo while all six replicas are running. The external
service must receive exactly one message.

#### 4. Database failure

Stop PostgreSQL or make the database unreachable, then attempt to create a
todo. Verify that no successful todo event is published.

#### 5. External service failure

Temporarily use an invalid webhook URL and verify that the system behaves
predictably. The external call should fail, but one input event must not turn
into six external notifications.

This project deploys the Todo frontend and backend with PostgreSQL in the
`project` namespace. Kubernetes Services provide in-cluster access to the
frontend (`todo-frontend-svc`) and backend (`todo-backend-svc`).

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