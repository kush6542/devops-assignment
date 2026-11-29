# ACEest Fitness & Gym DevOps Project

End-to-end CI/CD and Kubernetes progressive delivery project for **ACEest Fitness & Gym** (DevOps Assignments 1 & 2). Includes a versioned Flask REST API (`v1.0.0` → `v2.0.0` → `v3.0.0`), Pytest suite with JUnit/Cobertura reporting, SonarQube static analysis, multi-stage Docker builds, GitHub Actions, Jenkins automation, and 5 Kubernetes deployment strategies with rollback.

## Project Structure

- `app.py` / `ACEest_Fitness.py`: Versioned Flask application (`v3.0.0`) with SQLite persistence & automatic schema migration
- `tests/test_app.py`: 60 Pytest unit tests covering all API versions, boundary cases, and error handling
- `Dockerfile`: Multi-stage build (`base`, `test`, `runtime`) running as non-root `appuser` with `HEALTHCHECK`
- `sonar-project.properties`: SonarQube configuration importing `coverage.xml` and `test-results.xml`
- `Jenkinsfile`: Declarative pipeline with SCM polling, lint, Pytest artifacts, SonarQube Quality Gate, Docker build/test/push, and K8s rollout/rollback
- `docker-compose.ci.yml` / `Dockerfile.jenkins`: Local SonarQube (`:9000`) and Jenkins (`:8080`) stack
- `.github/workflows/main.yml`: GitHub Actions CI pipeline
- `k8s/`: Kubernetes & NGINX Ingress manifests for **Rolling Update**, **Blue-Green**, **Canary**, **Shadow**, and **A/B Testing**
- `scripts/verify_k8s_strategies.sh`: End-to-end verification and rollback script for all 5 K8s strategies
- `reports/`: Captured SonarQube metrics/report (`sonarqube-report.md`, `sonarqube-report.json`), Jenkins console log, and K8s verification output
- `docs/Assignment2_Report.md`: 2–3 page Assignment 2 architecture & outcomes report

## Version History & API Endpoints

| Version | Key Additions |
| :--- | :--- |
| `v1.0.0` | `GET /`, `GET /programs`, `POST /calculate-calories`, `POST /clients`, `GET /clients/<name>`, `POST /progress` |
| `v2.0.0` | `ACEest_Fitness.py`, `GET /clients`, `GET /progress/<client_name>`, `POST /bmi`, `POST/GET /workouts`, `POST/GET /metrics`, `X-App-Version` header |
| `v3.0.0` | `GET /health`, `GET /version`, `GET/PUT /clients/<name>/membership`, `GET /clients/<name>/summary`, `POST /clients/<name>/recommend`, `X-App-Variant` header |

## Local Setup & Testing

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

flake8 app.py ACEest_Fitness.py tests/ --count --max-complexity=10 --max-line-length=127 --statistics
pytest tests/ -v --junitxml=test-results.xml --cov=app --cov-report=xml:coverage.xml --cov-report=term-missing
python ACEest_Fitness.py
```

## Local CI/CD Stack (Registry, SonarQube & Jenkins)

1. Start a local Docker registry and build/push versions:
```bash
docker run -d --restart=always -p 5001:5000 --name aceest-registry registry:2
docker build --build-arg APP_VERSION=3.0.0 --target runtime -t localhost:5001/aceest-fitness:v3.0.0 -t aceest-fitness:v3.0.0 .
docker push localhost:5001/aceest-fitness:v3.0.0
```

2. Start SonarQube (`http://localhost:9000`) and Jenkins (`http://localhost:8080`):
```bash
docker compose -f docker-compose.ci.yml up -d --build
```

## Kubernetes Deployment Strategies (Minikube)

1. Start Minikube and enable NGINX Ingress:
```bash
minikube start
minikube addons enable ingress
minikube image load aceest-fitness:v2.0.0
minikube image load aceest-fitness:v3.0.0
```

2. Deploy all 5 strategies:
```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/rolling-update/
kubectl apply -f k8s/blue-green/
kubectl apply -f k8s/canary/
kubectl apply -f k8s/shadow/
kubectl apply -f k8s/ab-testing/
```

3. Expose Ingress (`kubectl -n ingress-nginx port-forward svc/ingress-nginx-controller 8088:80` or `minikube tunnel`) and run the verification & rollback suite:
```bash
./scripts/verify_k8s_strategies.sh http://127.0.0.1:8088
```

### Strategy Host Routes
- **Rolling Update:** `Host: rolling.aceest.local` (`kubectl -n aceest rollout undo deployment/aceest-rolling` for rollback)
- **Blue-Green:** `Host: bluegreen.aceest.local` (active) and `Host: preview.bluegreen.aceest.local` (green preview)
- **Canary Release (80/20):** `Host: canary.aceest.local`
- **Shadow Deployment (Mirrored):** `Host: shadow.aceest.local`
- **A/B Testing (`X-Cohort: beta`):** `Host: ab.aceest.local`
