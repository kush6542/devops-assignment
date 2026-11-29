# ACEest Fitness & Gym — DevOps CI/CD Pipeline Report (Assignment 2)

**Course:** Introduction to DevOps (CSIZG514 / SEZG514)  
**Repository:** `https://github.com/kush6542/devops-assignment`  
**Application Versions:** `v1.0.0` (baseline) → `v2.0.0` → `v3.0.0`

---

## 1. CI/CD Architecture Overview

Building on Assignment 1's Flask REST API (`app.py`, SQLite persistence, multi-stage `Dockerfile`, Pytest suite, GitHub Actions, and `Jenkinsfile`), Assignment 2 evolves **ACEest Fitness & Gym** into a multi-version, quality-gated, Kubernetes-orchestrated delivery pipeline:

```mermaid
flowchart LR
    Dev["Git Feature Branch -> PR -> main"] --> GH["GitHub Actions CI"]
    Dev --> Jk["Jenkins Pipeline (SCM Poll)"]
    Jk --> Lint["py_compile + flake8"]
    Lint --> Test["Pytest (60 tests) + JUnit/Coverage XML"]
    Test --> SQ["SonarQube 9.9 LTS + Quality Gate"]
    SQ --> Dkr["Multi-Stage Docker Build + In-Container Pytest"]
    Dkr --> Reg["Container Registry (v1.0.0 / v2.0.0 / v3.0.0)"]
    Reg --> K8s["Minikube Kubernetes (NGINX Ingress)"]
    K8s --> S1["Rolling Update + Rollback"]
    K8s --> S2["Blue-Green + Instant Cutover"]
    K8s --> S3["Canary Release (80/20)"]
    K8s --> S4["Shadow Traffic Mirroring"]
    K8s --> S5["A/B Header Routing"]
```

### 1.1 Incremental Application Evolution
* **`v1.0.0` (Assignment 1 Baseline):** Core health check, `/programs`, `/calculate-calories`, `/clients`, and `/progress` endpoints.
* **`v2.0.0`:** Added `ACEest_Fitness.py` entrypoint, `GET /clients`, `GET /progress/<client_name>`, `POST /bmi` (Underweight/Normal/Overweight/Obese classification and risk notes from `Aceestver-2.2.4.py`), `POST/GET /workouts`, `POST/GET /metrics` (auto-syncing client weight and daily calorie targets), `X-App-Version` response header, and automated SQLite column migration (`_ensure_column`).
* **`v3.0.0`:** Added `GET /health` (DB connectivity probe), `GET /version` (`version` + `variant` metadata and `X-App-Variant` header), `GET/PUT /clients/<name>/membership` (`Active`/`Paused`/`Expired`), `GET /clients/<name>/summary` (workouts, adherence average, BMI), and `POST /clients/<name>/recommend` (goal/BMI-based program recommendation from `Aceestver-3.2.4.py`).

### 1.2 Jenkins, SonarQube & Registry Stack
* **`docker-compose.ci.yml` + `Dockerfile.jenkins`:** Orchestrates `sonarqube:lts-community` (`:9000`) and a custom `jenkins/jenkins:lts` (`:8080`) pre-installed with `workflow-aggregator`, `git`, Python 3, `docker`, `kubectl`, and `sonar-scanner-cli`, alongside a local `registry:2` (`:5001`) storing versioned tags `v1.0.0`, `v2.0.0`, `v3.0.0`, and `latest`.
* **`Jenkinsfile`:** Configured with `pollSCM('H/5 * * * *')`, executes `Install & Lint` → `Unit Tests & Artifacts` (archiving `test-results.xml` and `coverage.xml`) → `SonarQube Analysis & Quality Gate` → `Build Docker Images` → `Test in Container` → `Push to Registry` → `Deploy & Verify Kubernetes` (with automatic `kubectl rollout undo` in `post { failure }`).

### 1.3 Kubernetes Progressive Delivery (`k8s/`)
Deployed on Minikube (`v1.37.0`) with the `ingress-nginx` controller inside namespace `aceest`:
1. **Rolling Update (`k8s/rolling-update/`):** 3 replicas with `maxSurge: 1`, `maxUnavailable: 0`, HTTP readiness/liveness probes, upgraded `v2.0.0` → `v3.0.0` and verified rollback via `kubectl rollout undo`.
2. **Blue-Green (`k8s/blue-green/`):** Parallel `aceest-blue` (`v2.0.0`) and `aceest-green` (`v3.0.0`) deployments behind `aceest-bg-active` and `aceest-bg-preview` services; zero-downtime cutover and instant rollback via `kubectl patch service` selector switching.
3. **Canary Release (`k8s/canary/`):** Stable (`v2.0.0`, 2 replicas) and Canary (`v3.0.0`, 1 replica) split 80/20 via `nginx.ingress.kubernetes.io/canary-weight: "20"`.
4. **Shadow Deployment (`k8s/shadow/`):** Live traffic served by `aceest-shadow-primary` (`v2.0.0`) while `nginx.ingress.kubernetes.io/mirror-target` asynchronously mirrors requests to `aceest-shadow-v3` (`v3.0.0`) without affecting client responses.
5. **A/B Testing (`k8s/ab-testing/`):** Cohort A (`v2.0.0`) served by default; requests carrying header `X-Cohort: beta` routed to Variant B (`v3.0.0`) via `canary-by-header` / `canary-by-header-value`.

---

## 2. Challenges Faced & Mitigation Strategies

| Challenge | Root Cause | Mitigation |
| :--- | :--- | :--- |
| **Desktop GUI vs. Headless Containers** | Baseline `Aceestver-*.py` scripts rely on `tkinter` and `matplotlib`, which require a display server. | Ported business logic cleanly into a Flask REST API (`app.py` / `ACEest_Fitness.py`) backed by SQLite with safe `ALTER TABLE` schema migrations across `v1.0.0` → `v3.0.0`. |
| **SonarQube Duplicated-Literal Code Smells** | Initial SonarQube 9.9 scan flagged 5 `CRITICAL` code smells for repeated program names, SQL query strings, and `"client not found"` literals. | Extracted `PROGRAM_FAT_LOSS`, `PROGRAM_MUSCLE_GAIN`, `PROGRAM_BEGINNER`, `ERR_CLIENT_NOT_FOUND`, and `_fetch_client_row()`, reducing open SonarQube issues from 5 to **0**. |
| **SonarQube CLI Token & Coverage Path Mismatch** | SonarQube 9.9 LTS requires `-Dsonar.login` (not `-Dsonar.token`), and host-generated `coverage.xml` contained macOS absolute paths. | Updated `Jenkinsfile` to use `-Dsonar.login` and ensured Jenkins executes Pytest inside the container workspace so Cobertura paths resolve natively. |
| **Jenkins Local Git Checkout & Cleanup Step** | Jenkins blocks `file://` local remotes by default (`ALLOW_LOCAL_CHECKOUT`) and `cleanWs()` requires the optional `ws-cleanup` plugin. | Added `-Dhudson.plugins.git.GitSCM.ALLOW_LOCAL_CHECKOUT=true` in `docker-compose.ci.yml` and switched `Jenkinsfile` cleanup to built-in `deleteDir()`. |
| **Blue-Green Verification Timing on Ingress** | `kubectl patch service` returns immediately, while `ingress-nginx` takes ~3–5 seconds to reload upstream endpoints. | Replaced fixed sleep with a polling helper (`wait_for_version`) in `scripts/verify_k8s_strategies.sh`, confirming deterministic cutover and rollback. |

---

## 3. Key Automation Outcomes

* **Automated Test Coverage:** Expanded from 34 unit tests (`v1.0.0`) to **60 passing Pytest cases** (`v3.0.0`) with **98% local statement coverage** (`flake8` complexity ≤ 10 with 0 warnings/errors).
* **SonarQube Quality Gate (`OK`):** Achieved **0 Bugs**, **0 Vulnerabilities**, **0 Code Smells**, **0.0% Duplicated Lines**, **97.3% SonarQube Coverage**, and `1.0 (A)` ratings across Reliability, Security, and Maintainability (`525` NCLOC, 60 tests imported).
* **Multi-Version Container Registry:** Built and pushed reproducible non-root multi-stage images for `v1.0.0`, `v2.0.0`, `v3.0.0`, and `latest`, validated by in-container Pytest execution inside the pipeline.
* **Verified Zero-Downtime K8s Strategies (`reports/k8s-verification.txt`):**
  * **Rolling Update:** Zero-downtime rollout `v2.0.0` → `v3.0.0` (`maxUnavailable: 0`) and clean rollback via `kubectl rollout undo`.
  * **Blue-Green:** Verified `preview.bluegreen.aceest.local` (`v3.0.0`), cut over `bluegreen.aceest.local` from `v2.0.0` → `v3.0.0`, and instantly reverted to `v2.0.0`.
  * **Canary (80/20):** Across 30 requests to `canary.aceest.local`, 23 routed to `v2.0.0` (76.7%) and 7 routed to `v3.0.0` (23.3%).
  * **Shadow:** Client requests to `shadow.aceest.local` returned `v2.0.0` while `aceest-shadow-v3` Gunicorn access logs confirmed asynchronous mirrored `GET /?shadow_probe=1` delivery (`HTTP 200`).
  * **A/B Testing:** Default requests to `ab.aceest.local` served `v2.0.0` while requests with `X-Cohort: beta` routed deterministically to `v3.0.0` (`"variant": "B"`).
