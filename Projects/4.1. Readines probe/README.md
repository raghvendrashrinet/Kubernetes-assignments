
###  Health Probe

HTTP readinessProbe determines whether a pod is ready to accept traffic by sending a GET request to /healthz. Any 2xx status code (like 200) marks the pod Ready (1/1), while any 4xx/5xx status code (like 500) or connection timeout marks it Not Ready (0/1).

---
### Rediness probe configuration 

Add rediness probe in the manifest
```
containers:
      - image: raghvendrashrinet/projects:logout4.1
        name: projects
        imagePullPolicy: Always 
        readinessProbe:
            initialDelaySeconds: 10
            periodSeconds: 5
            httpGet:
              path: /healthz
              port: 5000
```

- Dont deploy the statefuldb 
- Pods remain pending due to readiness probe fail
```
 kubectl.exe get pods               
NAME                           READY   STATUS    RESTARTS   AGE
logout-b9544b9fc-ld57x         0/1     Running   0          2m26s
pingpong-dep-bd6748556-jl88w   0/1     Running   0          2m26s

Failure cause 

Normal   Created    2m36s                 kubelet            Container created
  Normal   Started    2m36s                 kubelet            Container started
  Warning  Unhealthy  25s (x25 over 2m23s)  kubelet            Readiness probe failed: Get "http://10.42.2.148:5000/healthz": context deadline exceeded (Client.Timeout exceeded while awaiting headers
```

- Now deploy the statefuldb,Readiness probe succeeds
```
kubectl.exe get pods -w
NAME                           READY   STATUS    RESTARTS   AGE
logout-b9544b9fc-ld57x         1/1     Running   0          3m20s
pingpong-dep-bd6748556-jl88w   1/1     Running   0          3m20s
postgres-ss-0                  1/1     Running   0          10s
```



---
###  /healthz endpoint Logic

/healthz → Checks PostgreSQL

- `Lazy Initialization `(if not db_initialized: init_db()): Because PostgreSQL wasn't running when pingpong started, the initial table creation at startup failed gracefully. The first time /healthz succeeds after Postgres boots up, it creates counter_table and seeds the initial 0 row before marking the pod Ready.

-  Live Query (SELECT 1;): Opens a real database connection (connect_timeout=3) and executes a lightweight query (SELECT 1;) to confirm PostgreSQL is actively accepting queries—not just listening on TCP port 5432.

-Status Response: Returns 200 OK if the query succeeds, or catches any connection/SQL exception and returns


```
@app.route("/healthz", methods=["GET"])
def healthz():
    try:
        if not db_initialized:
            init_db()
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        cur.close()
        conn.close()
        return jsonify({"status": "ok"}), 200
    except Exception as e:
        return jsonify({"status": "unhealthy", "error": str(e)}), 500
```

