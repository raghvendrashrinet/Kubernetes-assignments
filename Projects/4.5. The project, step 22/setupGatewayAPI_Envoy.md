# Envoy Gateway for the Todo application

Kubernetes Gateway API defines resources for traffic routing; a controller is
needed to implement them. This project uses Envoy Gateway as that controller
and Envoy Proxy as its data plane.

## 1. Create the k3d cluster

For a new local cluster, disable the bundled Traefik ingress controller and
forward host port `8081` to port `80` on the k3d load balancer:

```bash
k3d cluster create --agents 2 \
  -p 8081:80@loadbalancer \
  --port 8082:30080@agent:0 \
  --k3s-arg '--disable=traefik@server:0'
```

If the project cluster already exists, keep using it; cluster creation is a
one-time setup step.

## 2. Install Envoy Gateway

Run the Helm install once per cluster. The chart installs the Envoy Gateway
controller and the Gateway API / Envoy Gateway CRDs. This project's cluster
already has the `eg` GatewayClass; the Gateway below references that existing
class.

```bash
helm install eg oci://docker.io/envoyproxy/gateway-helm \
  --version v1.8.3 \
  --namespace envoy-gateway-system \
  --create-namespace

kubectl wait --timeout=5m \
  --namespace envoy-gateway-system \
  deployment/envoy-gateway \
  --for=condition=Available

```

Confirm that the existing class is available with `kubectl get gatewayclass
eg`. If it is missing in a newly created cluster, install/register the Envoy
GatewayClass as part of that cluster's Envoy Gateway setup before applying the
project Gateway. `kubectl get all` does not show every installed object, such
as CRDs, RBAC resources, and GatewayClasses.

## 3. Deploy the Todo app and Gateway API resources

From this project directory, apply the application resources first so the
Services referenced by the HTTPRoute exist:

```bash
kubectl apply -k .
kubectl apply -f Gateway.yaml
kubectl apply -f manifests/Gateway_HTTPRoute.yaml
```

`Gateway.yaml` creates the `eg` Gateway in `envoy-gateway-system` and allows
HTTPRoutes only from the `project` namespace. The listener uses Kubernetes'
automatic namespace label `kubernetes.io/metadata.name` to select that
namespace. `manifests/Gateway_HTTPRoute.yaml` creates the HTTPRoute in
`project`; its parent reference names both the Gateway and its namespace.
`gatewayClassName: eg` refers to the existing cluster-scoped GatewayClass.

### How the values map to this project

| Gateway API value | Project value | Why it is used |
| --- | --- | --- |
| `Gateway.spec.gatewayClassName` | `eg` | Refers to the existing cluster GatewayClass. |
| `Gateway.metadata.namespace` | `envoy-gateway-system` | Keeps the shared Gateway beside the Envoy Gateway controller. |
| `Gateway.spec.listeners[].allowedRoutes.namespaces` | Selector for `project` | Allows the app namespace's HTTPRoute to attach to this Gateway. |
| `HTTPRoute.metadata.namespace` | `project` | Same namespace as the Todo Services. |
| `HTTPRoute.metadata.name` | `todo-route` | Kubernetes name of this HTTPRoute resource; it is not the listener name. |
| `HTTPRoute.spec.parentRefs[].name` | `eg` | Attaches the route to the Gateway. |
| `HTTPRoute.spec.parentRefs[].namespace` | `envoy-gateway-system` | Identifies the namespace containing the Gateway. |
| `HTTPRoute.spec.parentRefs[].sectionName` | `http` | Selects the Gateway listener whose `listeners[].name` is `http`. |
| `HTTPRoute` `/todos` backend | `todo-backend-svc:2345` | Backend Service name and its Service port. |
| `HTTPRoute` `/` backend | `todo-frontend-svc:2345` | Frontend Service name and its Service port; `/` is the catch-all path. |

The `backendRefs.port` values must match each Service's `spec.ports[].port`.
In this project both Services expose port `2345` and forward to container
`targetPort: 3000`; use `2345` in the HTTPRoute, not the container port.
The `/todos` prefix is more specific than `/`, so Todo API requests are routed
to the backend and other requests go to the frontend.

## 4. Check status and access the app

```bash
kubectl get gatewayclass eg
kubectl get gateway -n envoy-gateway-system
kubectl get httproute -n project
kubectl get svc -n project
```

Wait for the Gateway and HTTPRoute to report accepted/programmed conditions.
With the k3d port mapping above, test the frontend from the host at
`http://localhost:8081/`; the `/todos` path is routed to the backend:

```bash
curl http://localhost:8081/
curl http://localhost:8081/todos
```

If the Gateway has no address or is not programmed, inspect its conditions and
the Envoy Gateway controller logs:

```bash
kubectl describe gateway eg -n envoy-gateway-system
kubectl describe httproute todo-route -n project
kubectl logs -n envoy-gateway-system deployment/envoy-gateway
```
