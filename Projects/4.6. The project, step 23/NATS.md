# NATS in Simple Words

![NATS](https://nats.io/img/logo.png)

NATS is a **fast, open-source messaging system** and a **graduated project**
of the Cloud Native Computing Foundation (CNCF). It allows applications to
communicate without calling each other directly.

Official website: [nats.io](https://nats.io/)

Official documentation: [docs.nats.io](https://docs.nats.io/)

Source code: [NATS GitHub organization](https://github.com/nats-io)

CNCF project page: [NATS on CNCF](https://www.cncf.io/projects/nats/)

NATS is not the only open-source message broker. Common alternatives include:

| Project | Typical use | CNCF relationship |
|---|---|---|
| [Apache Kafka](https://kafka.apache.org/) | High-volume event streaming and durable logs | Apache project, not a CNCF project |
| [RabbitMQ](https://www.rabbitmq.com/) | Work queues and traditional broker messaging | Open source, not a CNCF project |
| [Apache Pulsar](https://pulsar.apache.org/) | Event streaming and durable multi-tenant messaging | Apache project, not a CNCF project |
| [Strimzi](https://strimzi.io/) | Runs and operates Kafka on Kubernetes | CNCF sandbox project |

The projects solve related problems but have different designs. Kafka stores
events in durable partitions, RabbitMQ is designed for broker and queue routing,
and NATS is designed for fast lightweight messaging with subjects and optional
JetStream persistence.

## Why use NATS in this exercise?

The todo backend should publish an event when a todo changes. The broadcaster
service should receive that event and send it to Discord, Telegram, Slack, or
a webhook.

NATS sits between the backend and broadcaster:

```mermaid
flowchart LR
    Backend[Todo backend] -->|Publish| NATS[(NATS server)]
    NATS -->|Deliver| B1[Broadcaster 1]
    NATS -->|Deliver| B2[Broadcaster 2]
    NATS -->|Deliver| B6[Broadcaster 3-6]
    B1 --> Chat[External chat service]
    B2 --> Chat
    B6 --> Chat

    style NATS fill:#7aa2f7,stroke:#1a1b26,color:#1a1b26
    style Chat fill:#9ece6a,stroke:#1a1b26,color:#1a1b26
```

This is **asynchronous communication**: the backend does not wait for the
external chat service to receive the message.

## Basic NATS terms

### NATS server

The NATS server is the message broker. Applications connect to it and then
publish or subscribe to subjects.

Example Kubernetes connection URL:

```text
nats://nats-svc:4222
```

Here:

- `nats-svc` is the Kubernetes Service name.
- `4222` is the NATS client port.

### Publisher

A publisher sends a message to a subject.

In this exercise, the todo backend is the publisher.

```python
# Publish is separate from the todo database operation.
nc.publish(
    "todos.events",
    json.dumps({
        "event": "todo.created",
        "todo": {
            "id": 3,
            "content": "Buy groceries",
            "done": False,
        },
    }).encode("utf-8"),
)
```

The backend is publishing on the subject `todos.events`.

### Subject

A subject is the name or address of a message channel.

Examples:

| Subject | Meaning |
|---|---|
| `todos.events` | All todo events |
| `todos.created` | Todo creation events |
| `todos.updated` | Todo update events |

The dot `.` creates a subject hierarchy:

```text
todos
├── todos.created
└── todos.updated
```

The publisher and subscriber must use matching subjects or wildcard patterns.

### Subscriber

A subscriber receives messages published to a subject.

In this exercise, all broadcaster replicas are subscribers.

```python
subscription = await nc.subscribe("todos.events")
```

When a backend publishes:

```text
todos.events
    |
    +--> Broadcaster subscription receives the event
```

### Queue group

A queue group makes replicas share the workload. Instead of every broadcaster
receiving every message, NATS delivers each message to one broadcaster in the
group.

```mermaid
flowchart LR
    Publisher[Todo backend] -->|Publish once| NATS[(NATS)]
    NATS --> Q{Queue group: broadcaster}
    Q -->|Message 1| B1[Broadcaster 1]
    Q -->|Message 2| B2[Broadcaster 2]
    Q -->|Message 3| B3[Broadcaster 3]
    B1 --> Chat[External service]
    B2 --> Chat
    B3 --> Chat

    style NATS fill:#7aa2f7,stroke:#1a1b26,color:#1a1b26
```

Use the same queue group name on every broadcaster replica:

```text
NATS_QUEUE=broadcaster
```

This prevents six replicas from each forwarding the same message.

### Message

A message contains the subject and payload.

```text
Subject: todos.events
Payload:
{
  "event": "todo.created",
  "todo": {
    "id": 3,
    "content": "Buy groceries",
    "done": false
  }
}
```

NATS transports the message. The payload format is controlled by the application.

### Wildcards

Subscribers can match several subjects with wildcards.

| Wildcard | Meaning | Example |
|---|---|---|
| `*` | Matches exactly one subject token | `todos.*` matches `todos.created` and `todos.updated` |
| `>` | Matches one or more remaining tokens | `todos.>` matches subjects below `todos` |

This exercise can use a specific subject instead:

```text
todos.events
```

### Publish-subscribe

In normal publish-subscribe:

- One publisher sends a message.
- Every active subscriber interested in the subject receives a copy.

```mermaid
sequenceDiagram
    participant Publisher
    participant NATS
    participant SubscriberA
    participant SubscriberB

    Publisher->>NATS: Publish todos.events
    NATS-->>SubscriberA: Copy of message
    NATS-->>SubscriberB: Copy of message
```

This is useful for broadcasting, but it could create duplicates in this
exercise if broadcaster replicas use separate subscribers instead of a shared
queue group.

### Queue subscription

A queue subscription combines publish-subscribe with load balancing:

- Subscribers share the same queue group name.
- NATS sends each message to one subscriber in the group.
- Different replicas can process different messages.

```text
One todo event
      |
      v
Only one broadcaster replica
      |
      v
One external chat message
```

This is the delivery pattern required for the exercise.

## Core NATS versus JetStream

### Core NATS

Core NATS is lightweight publish-subscribe messaging.

- Messages are delivered to interested subscribers that are connected.
- Core NATS can be at-most-once without persistence.
- A subscriber that is offline may miss the message.

### JetStream

JetStream adds persistence and acknowledgement capabilities to NATS.

- Messages can wait in a stream for a subscriber.
- Consumers can acknowledge or reject messages.
- Consumers can replay or resume stored messages.
- JetStream can support durable delivery patterns.

For this exercise, Core NATS queue delivery is enough to demonstrate
load-balanced subscribers. JetStream is not required by the listed
requirements.

## Complete message flow

```mermaid
sequenceDiagram
    actor User
    participant Frontend
    participant Backend
    participant PostgreSQL
    participant NATS
    participant Broadcaster
    participant Chat as External chat service

    User->>Frontend: Create todo
    Frontend->>Backend: POST /todos
    Backend->>PostgreSQL: INSERT todo
    PostgreSQL-->>Backend: Todo saved
    Backend->>NATS: Publish todos.events
    NATS->>Broadcaster: Deliver to one queue subscriber
    Broadcaster->>Chat: POST formatted notification
    Chat-->>Broadcaster: 2xx success
    Backend-->>Frontend: 201 Created
```

## NATS connection example

The backend and broadcaster both need a NATS connection URL:

```yaml
env:
  - name: NATS_URL
    value: "nats://nats-svc:4222"
  - name: NATS_SUBJECT
    value: "todos.events"
```

The broadcaster also uses a queue group:

```yaml
env:
  - name: NATS_QUEUE
    value: "broadcaster"
```

## Exercise commands

Start or scale the broadcaster:

```bash
kubectl scale deployment broadcaster --replicas=6 -n project
kubectl get pods -n project -w
```

Check NATS and broadcaster pods:

```bash
kubectl get pods -n project
kubectl logs deployment/broadcaster -n project
```

Create a todo and verify:

1. PostgreSQL stores the todo.
2. One broadcaster replica receives `todos.events`.
3. The external chat service receives exactly one message.

## Common mistakes

### Every replica uses a separate subscription

Normal publish-subscribe sends a copy to every active subscriber. If no queue
group is used, six broadcaster replicas may send six external messages.

### Publisher and subscriber use different subjects

For example:

```text
Publisher:   todos.created
Subscriber:  todos.events
```

The subscriber will not receive the message.

### The broadcaster does not ack after external success

If a broker feature that tracks delivery is used, the message should be
acknowledged only after the external HTTP request succeeds.

## Official NATS links

- [NATS website](https://nats.io/)
- [NATS documentation](https://docs.nats.io/)
- [What is NATS?](https://docs.nats.io/nats-concepts/overview)
- [Subjects](https://docs.nats.io/nats-concepts/subjects)
- [Publish and subscribe](https://docs.nats.io/nats-concepts/core-nats/pubsub)
- [Queue groups](https://docs.nats.io/nats-concepts/core-nats/queue)
- [JetStream](https://docs.nats.io/nats-concepts/jetstream)
- [NATS GitHub organization](https://github.com/nats-io)
