# Todo application on Kubernetes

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