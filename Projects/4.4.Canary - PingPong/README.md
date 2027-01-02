# Exercise 4.4: Your canary



 **Exercise 4.4: Your canary** We use [Argo Rollouts](https://argoproj.github.io/argo-rollouts/) and an [AnalysisTemplate](https://argoproj.github.io/argo-rollouts/architecture/#analysistemplate-and-analysisrun) for the **Ping-pong** application in the `default` namespace:

1. Track the **CPU usage rate sum across all containers in the `default` namespace** during a canary rollout.
2. If that combined CPU usage rate exceeds  chosen threshold within the evaluation window, **fail the analysis and abort/revert the update**.
3. Test with an **intentionally low threshold** to confirm that an update is blocked when the limit is exceeded.

---

## In Plain Language

During a canary update, Argo Rollouts asks Prometheus to add up CPU usage across non-empty containers in the `default` namespace, using samples from the last five minutes.

- Prometheus returns the measurement as a list, so `result[0]` means the first (and only) value.
- If `result[0]` is below `0.5` CPU cores, the check passes.
- If `result[0]` is `0.5` or higher, the check fails and Argo Rollouts aborts the canary.
- The template is set to take one measurement (`count: 1`). `interval: 30s` is the delay between measurements when more than one is configured.
- If Prometheus cannot return a value, the analysis errors; that is different from CPU exceeding the threshold.

## Logic Behind Each Part

1. **Why measure CPU usage *rate* instead of a raw counter?**
   `container_cpu_usage_seconds_total` is a cumulative counter that keeps increasing over time. Wrapping it in `rate(...[1m])` (or `[5m]`) converts it into a per-second rate (CPU cores/sec), showing active CPU behavior rather than an ever-growing total.

2. **Why sum across all containers in `default`?**
   `sum(rate(container_cpu_usage_seconds_total{namespace="default", container!=""}[5m]))` adds up the CPU rate across all application containers in the `default` namespace (`container!=""` filters out blank/pause container labels), giving one combined metric for that namespace.

3. **Why `successCondition: result[0] < <threshold>`?**
   Prometheus returns results as a list, and `[0]` selects its first value. Argo Rollouts compares that value against `successCondition`:
   * Below the threshold: check passes (`Successful`).
   * Above or equal to the threshold: check fails (`Failed`), causing Argo Rollouts to abort/revert the rollout.

4. **Why test with a "too low" threshold?**
   Normal or light traffic uses only a small fraction of a CPU core. Setting a very low threshold (such as `result[0] < 0.0001`) forces a failure during a rollout—proving your `AnalysisTemplate` is wired properly and blocks an update when CPU usage is above the allowed limit.

---

## Application Changes (`app.py`) & Code Analysis
Created a modifed app.py in pingpong-v2 folder
### What Changed in pingpong-v2 - `app.py`
When updating `app.py` for a new version (such as `pingpong-v2` or `pingpong4.4`),  added a version/stats visibility and safer error handling around the downstream Log Output notification:

```python

APP_VERSION = os.getenv("APP_VERSION", "pingpong-v2")


@app.route("/stats", methods=["GET"])
def stats():
    try:
        pong_count = get_current_count()
        return jsonify({
            "version": APP_VERSION,
            "feature": "stats",
            "total_pongs": pong_count,
            "db_host": DB_HOST,
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "version": APP_VERSION, "error": str(e)}), 500

```

New `/stats` endpoint & `APP_VERSION `field: Exposes version, feature, total_pongs, and db_host, making it easy to confirm which image version is serving traffic during a rollout.

#### Manifest Changes (rollout.yaml & AnalysisTemplate.yaml)
What Changed from a Standard Deployment to a argo `Canary Rollout`

- Added : `Canary steps + analysis block:` Added `spec.strategy.canary.steps (setWeight, pause, and analysis referencing pingpong-cpu-rate) `instead of Kubernetes's default rolling update strategy.

`AnalysisTemplate.yaml`
```yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: pingpong-cpu-rate
spec:
  metrics:
    - name: pingpong-ns-cpu-rate
      interval: 30s
      interval: 30s
      count: 1
      successCondition: result[0] < 0.5
      failureLimit: 1
      provider:
        prometheus:
          address: http://prom-prometheus-server.prometheus.svc.cluster.local:80
          query: |
            sum(
              rate(container_cpu_usage_seconds_total{namespace="default", container!=""}[1m])
            )
```

`rollout.yaml`
```yaml
strategy:
    canary:
      steps:
        - setWeight: 50
        - pause:
            duration: 30s
        - analysis:
            templates:
              - templateName: pingpong-cpu-rate
```

#### Step-by-Step deploy
##### 1. Build & Push Your Image Versions

```
## folder pingpong
docker build -t raghvendrashrinet/projects:pingpong-v2 .
docker push raghvendrashrinet/projects:pingpong-v2

## folder pingpong-v2
docker build -t raghvendrashrinet/projects:pingpong4.4 .
docker push raghvendrashrinet/projects:pingpong4.4
```
##### 2. Apply AnalysisTemplate and Rollout in default
```

kubectl apply -f ./manifest -n default
kubectl apply -f .\AnalysisTemplate.yaml -n default
```
##### 3. Trigger the Canary Rollout & Watch It 
```
kubectl argo rollouts set image pingpong-rollout pingpong=raghvendrashrinet/projects:pingpong-v2 -n default


kubectl argo rollouts get rollout pingpong-rollout -n default --watch
```

##### 4. Test the "Too Low" Threshold Requirement

***"Make sure that the application doesn't get updated, if the value is set too low."***

AnalysisTemplate actually blocks an update when the CPU limit is breached
1. Set successCondition: `result[0] < 0.0001` in `AnalysisTemplate.yaml` and apply:
```
kubectl apply -f .\AnalysisTemplate.yaml -n default
```

2. Trigger an image update (for example, to raghvendrashrinet/projects:pingpong4.4):
```
kubectl argo rollouts set image pingpong-rollout pingpong=raghvendrashrinet/projects:pingpong4.4 -n default
```

3. Watch with 
```
kubectl argo rollouts get rollout pingpong-rollout -n default --watch 
```
and verify that the AnalysisRun fails and prevents/aborts the update when CPU usage exceeds 0.0001.

4. Restore a normal threshold (such as `result[0] < 0.5`) in AnalysisTemplate.yaml and re-apply to default.

```
<ElicitationsGroup message="What would you like to do next?">
  <Elicitation label="Promote or retry rollout" query="How do I promote, abort, or retry pingpong-rollout in the default namespace using kubectl argo rollouts?"/>
  <Elicitation label="Inspect AnalysisRun failure" query="How do I check the exact metric value and failure details of an AnalysisRun in the default namespace?"/>
</ElicitationsGroup>
```