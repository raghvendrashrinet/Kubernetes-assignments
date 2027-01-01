# Exercise 3.10: PostgreSQL backups to Azure Blob Storage

The `postgres-backup-cronjob` runs once a day, dumps the PostgreSQL database used by the todo application, and uploads a timestamped custom-format dump to Azure Blob Storage. The existing wiki-to-do CronJob remains separate.

## Run order

1. Create the Azure Storage account and `postgres-backups` container (Step 1).
2. Create the `project` namespace and `azure-storage-secret` (Step 2).
3. Build and push `raghvendrashrinet/postgres-azure-backup:v1` (Step 3).
4. Ensure the todo application and PostgreSQL are deployed. If they are not, deploy the full project with `kubectl apply -k .`.
5. Apply the backup CronJob (Step 4) and run a one-off test backup (Step 5).

The storage secret and pushed image must be ready before the backup CronJob runs. If the full project is being deployed from scratch, complete Steps 1–3 first; `kubectl apply -k .` deploys the application and both CronJobs.

## What runs

1. Kubernetes starts the backup container at midnight according to the cluster's timezone.
2. `pg_dump` reads the database connection details from the existing `postgres-secret` in the `project` namespace.
3. The Azure CLI uploads the dump to the `postgres-backups` container under the `todo-db/` prefix.

The backup uses PostgreSQL's custom archive format (`.dump`), which can be restored with `pg_restore`.

**Set up the Azure cluster first using [AKS cluster setup](./aks-cluster-setup.md).**

## 1. Create an Azure Storage container

Create a StorageV2 account and a private blob container in your Azure resource group. Storage account names must be globally unique.

```powershell
az login
az storage account create `
  --name myaksaa4321 `
  --resource-group $RESOURCE_GROUP `
  --location $LOCATION `
  --sku Standard_LRS `
  --kind StorageV2
```

Get the storage account connection string and create the container:

```powershell
$connectionString = az storage account show-connection-string `
  --name myaksaa4321 `
  --resource-group $RESOURCE_GROUP `
  --query connectionString -o tsv

az storage container create `
  --name postgres-backups `
  --connection-string "$connectionString"
```

`az storage account show-connection-string` retrieves the account's connection string (including its storage key) and assigns it to the PowerShell variable `$connectionString`. The next command uses that value to create the `postgres-backups` blob container in the account. Keep the connection string private; anyone with it can access the storage account.

## 2. Create the Kubernetes secret

The secret's value comes from `$connectionString` in Step 1. This command stores it in the Kubernetes Secret `azure-storage-secret`, under the key `AZURE_STORAGE_CONNECTION_STRING`. The backup CronJob reads that key into its container as an environment variable. Create the namespace first, then create the secret from your local terminal; do not put the connection string in this repository or a GitHub Actions secret.

```powershell
kubectl apply -f manifests/00-namespace.yaml

kubectl create secret generic azure-storage-secret `
  --namespace project `
  --from-literal=AZURE_STORAGE_CONNECTION_STRING="$connectionString"
```

The storage secret is needed by the backup CronJob, not by the frontend, backend, or PostgreSQL workloads. Create it before applying the backup CronJob (or the full project kustomization) so a scheduled backup can start successfully.

If the secret already exists, update it without printing its value:

```powershell
kubectl create secret generic azure-storage-secret `
  --namespace project `
  --from-literal=AZURE_STORAGE_CONNECTION_STRING="$connectionString" `
  --dry-run=client -o yaml | kubectl apply -f -
```

## 3. Build and push the backup image

Run these commands from this exercise directory, using the dedicated backup Dockerfile. The image includes `pg_dump` and Azure CLI.

The frontend, backend, and wiki-job images are separate and do not need rebuilding. This `v1` image normalizes Windows line endings in the script before running it. Build and push it once; later deployments can reuse it as long as its code is unchanged and the image remains in Docker Hub. If you change the backup script or Dockerfile, build and push a new version tag (for example, `v2`) and update the image tag in `Jobs/backup/cronjob.yaml`.

```powershell
docker build `
  -f "Jobs/backup/Dockerfile" `
  -t raghvendrashrinet/postgres-azure-backup:v1 `
  "Jobs/backup"

docker push raghvendrashrinet/postgres-azure-backup:v1
```

If you use a different registry or image name, update the image in `Jobs/backup/cronjob.yaml` before applying the manifests.

## 4. Deploy the CronJob

If the todo application is already deployed (or if not then deploy `kubectl apply -k .`), apply just the backup CronJob:

```powershell
kubectl apply -f Jobs/backup/cronjob.yaml
kubectl get cronjobs --namespace project
```

The root `kustomization.yaml` also includes the backup CronJob for full project deployments. It retains the existing wiki-to-do CronJob.

The backup schedule is `0 0 * * *` (daily at midnight in the cluster's timezone). `concurrencyPolicy: Forbid` prevents overlapping backups.

## 5. Run and verify a test backup

Create a one-off Job from the CronJob, then inspect its result and logs:

```powershell
$testJob = "postgres-backup-test-$(Get-Date -Format 'yyyyMMddHHmmss')"
kubectl create job $testJob `
  --from=cronjob/postgres-backup-cronjob `
  --namespace project

kubectl wait --for=condition=complete "job/$testJob" `
  --namespace project `
  --timeout=30m

kubectl logs "job/$testJob" --namespace project
```

List the uploaded backups:

```powershell
az storage blob list `
  --account-name <unique-storage-account-name> `
  --container-name postgres-backups `
  --connection-string $connectionString `
  --output table
```

If a Job fails, inspect the pod events and logs:

```powershell
kubectl describe job $testJob --namespace project
kubectl get pods --namespace project
kubectl logs job/$testJob --namespace project
```

The workflow in `.github/workflows/main.yaml` is a separate branch-deletion namespace cleanup workflow; it is not required to create the storage secret or run the backup.
