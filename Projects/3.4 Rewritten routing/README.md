# Exercise 3.4: Rewritten Routing

This exercise changes the external ping-pong route so the application no longer needs to know about the cluster URL.

## Application behavior

- The Ping Pong app serves its incrementing behavior on `/`.
- The Log Output app serves its output on `/`.
- The Log Output app's internal `/pings` endpoint is called by the Ping Pong app to update the shared ping count.

Both applications listen on container port `5000`. The Kubernetes Services expose them on port `2345`.

## Gateway API routing

The `HTTPRoute` keeps the external Log Output route at `/` and exposes Ping Pong through `/pingpong`.

For `/pingpong`, the Gateway rewrites the request path to `/` before forwarding it to `pingpong-svc`. The ping-pong application therefore only implements its behavior in its root path.

```yaml
rules:
  - matches:
      - path:
          type: PathPrefix
          value: /
    backendRefs:
      - name: logoutput-svc
        port: 2345
  - matches:
      - path:
          type: PathPrefix
          value: /pingpong
    filters:
      - type: URLRewrite
        urlRewrite:
          path:
            type: ReplacePrefixMatch
            replacePrefixMatch: /
    backendRefs:
      - name: pingpong-svc
        port: 2345
```

## Request flow

```mermaid
flowchart LR
    Client[Browser] -->|GET /| Gateway[Gateway]
    Client -->|GET /pingpong| Gateway
    Gateway -->|/| LogOutput[logoutput-svc]
    Gateway -->|Rewrite /pingpong to /| PingPong[pingpong-svc]
    PingPong -->|GET /pings| LogOutput
```

## Deploy

Apply the manifests in the following order:

```bash
kubectl apply -f manifest/deployment_pong.yaml
kubectl apply -f manifest/service_pong.yaml
kubectl apply -f manifest/deployment_logout.yaml
kubectl apply -f manifest/service_logout.yaml
kubectl apply -f manifest/httproute.yaml
```

If needed, also apply the Gateway resources for the cluster:

```bash
kubectl apply -f GatewayClass.yaml
kubectl apply -f Gateway.yaml
```

Verify the route and deployments:

```bash
kubectl get gateway,httproute,pod,svc
kubectl describe httproute pingpong-httproute
```

## Test

With an externally available Gateway address:

```bash
curl http://<GATEWAY_ADDRESS>/
curl http://<GATEWAY_ADDRESS>/pingpong
curl http://<GATEWAY_ADDRESS>/
```

The first `/` request shows the Log Output app. `/pingpong` is rewritten to `/` and increments the Ping Pong app, which calls `http://logoutput-svc:2345/pings`. The final `/` request should show the updated ping count.
