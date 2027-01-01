# Exercise: 3.11 The project, step 20

This step reuses the Todo application from Step 19; its behavior and deployment are unchanged. See the [Step 19 README](../3.11.%20The%20project%2C%20step%2019/README.md) for the earlier step's notes.

## Resource requests and limits

These are reasonable starting values for the small exercise workload. Adjust them if monitoring shows the containers need more or less capacity.

### Backend (`todo-backend`)

```yaml
resources:
  requests:
    cpu: "100m"
    memory: "128Mi"
  limits:
    cpu: "300m"
    memory: "256Mi"
```

### Frontend (`frontend`)

```yaml
resources:
  requests:
    cpu: "50m"
    memory: "64Mi"
  limits:
    cpu: "200m"
    memory: "128Mi"
```

### PostgreSQL (`postgresql` container in the StatefulSet)

```yaml
resources:
  requests:
    cpu: "200m"
    memory: "256Mi"
  limits:
    cpu: "500m"
    memory: "512Mi"
```
