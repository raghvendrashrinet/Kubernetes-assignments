# Exercise 3.12: The project, step 20

This step continues the Todo project on **Azure Kubernetes Service (AKS)**. 

## Backend code change

In `Backend/backend.py`, the `add_todo()` handler prints `[TODO_CREATED] Todo was saved successfully.` to container stdout immediately after the database commit succeeds. This makes successful todo creation searchable in Azure Monitor without including the todo text in the log.

## Enable AKS container logging

In Azure, make sure you have a Log Analytics workspace available. Enabling monitoring sends container logs to that workspace and may incur Azure Monitor charges.

In PowerShell, set the resource group, AKS cluster, and workspace names, then enable the monitoring add-on:

```powershell
$RESOURCE_GROUP = "<resource-group>"
$AKS_NAME = "<aks-cluster>"
$workspaceName = "<log-analytics-workspace>"
$workspaceId = az monitor log-analytics workspace show `
  --resource-group $resourceGroup `
  --workspace-name $workspaceName `
  --query id -o tsv

az aks enable-addons `
  --resource-group $RESOURCE_GROUP `
  --name $AKS_NAME `
  --addons monitoring `
  --workspace-resource-id $workspaceId
```

See Microsoft's [AKS monitoring enablement guide](https://learn.microsoft.com/azure/azure-monitor/containers/kubernetes-monitoring-enable) for prerequisites and portal steps.

## Deploy and create a todo

Build and push the updated backend image, then apply its deployment:

```powershell
$image = "raghvendrashrinet/projects:todo-backend3.12"
docker build -t $image .\Backend
docker push $image
kubectl apply -f .\manifests\backend-deployment.yaml
kubectl rollout status deployment/todo-backend -n project
```

Replace the image registry owner if you use a different Docker Hub account. Open the Todo app and create a new todo.

## Find the log in Azure

Open the cluster's Log Analytics workspace in Azure Portal, select **Logs**, and run:

```kusto
ContainerLogV2
| where TimeGenerated > ago(1h)
| where PodNamespace == "project"
| where ContainerName == "backend"
| where LogMessage contains "[TODO_CREATED]"
| project TimeGenerated, PodName, ContainerName, LogMessage
| order by TimeGenerated desc
```

Save a screenshot showing the query result and the `[TODO_CREATED]` event as `monitoring-stack-Install-from-here/aks-todo-created-logs.png` in this step's folder.


---
##### To delete the Log Analytics

```
$WORKSPACE_NAME = "law-aks-todo"

az aks disable-addons `
  --resource-group $RESOURCE_GROUP `
  --name $AKS_NAME `
  --addons monitoring

az monitor log-analytics workspace delete `
  --resource-group $RESOURCE_GROUP `
  --workspace-name $WORKSPACE_NAME `
  --yes --force
```