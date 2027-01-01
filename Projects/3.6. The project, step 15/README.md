## Exercise 3.6: The project, step 15 (CI/CD Deployment Pipeline)

Automated build, publish, using  Azure  via GitHub Actions (`.github/workflows/main.yaml`) using Kustomize.

### Note on Deployment Strategy & `ReadWriteOnce` Volumes

- **Stateless Application Deployments:** Both `todo-backend` and `frontend-deployment` are stateless `Deployment` resources and do not mount any `PersistentVolumeClaim` (`ReadWriteOnce`). 
Therefore, the default `RollingUpdate` strategy runs without `Multi-Attach` volume deadlocks on Azure.
- **Stateful Database Isolation:** Persistent storage (`ReadWriteOnce` via `volumeClaimTemplates`) is isolated to the single-replica `postgres` `StatefulSet`, which manages pod lifecycle sequentially (`OrderedReady`) and terminates the existing pod before recreating it.