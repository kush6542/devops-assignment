pipeline {
    agent any

    triggers {
        pollSCM('H/5 * * * *')
    }

    parameters {
        string(name: 'SONAR_TOKEN', defaultValue: '', description: 'SonarQube analysis token')
    }

    environment {
        APP_NAME      = "aceest-fitness"
        APP_VERSION   = "3.0.0"
        DOCKER_REG    = "${env.DOCKER_REGISTRY ?: 'localhost:5001'}"
        SONAR_URL     = "${env.SONAR_HOST_URL ?: 'http://sonarqube:9000'}"
        K8S_NAMESPACE = "aceest"
    }

    stages {
        stage('Checkout Code') {
            steps {
                checkout scm
                script {
                    def tag = sh(script: "git describe --tags --exact-match 2>/dev/null || echo '3.0.0'", returnStdout: true).trim()
                    env.VERSION_TAG = tag.startsWith('v') ? tag.substring(1) : tag
                }
            }
        }

        stage('Install & Lint') {
            steps {
                sh '''
                    python3 -m venv venv
                    . venv/bin/activate
                    pip install --upgrade pip -q
                    pip install -r requirements-dev.txt -q
                    python -m py_compile app.py ACEest_Fitness.py
                    flake8 app.py ACEest_Fitness.py tests/ --count --select=E9,F63,F7,F82 --show-source --statistics
                    flake8 app.py ACEest_Fitness.py tests/ --count --max-complexity=10 --max-line-length=127 --statistics
                '''
            }
        }

        stage('Unit Tests & Artifacts') {
            steps {
                sh '''
                    . venv/bin/activate
                    pytest tests/ -v --junitxml=test-results.xml --cov=app --cov-report=xml:coverage.xml --cov-report=term-missing
                '''
            }
            post {
                always {
                    archiveArtifacts artifacts: 'test-results.xml,coverage.xml', allowEmptyArchive: true
                }
            }
        }

        stage('SonarQube Analysis & Quality Gate') {
            when {
                expression {
                    def tok = params.SONAR_TOKEN ?: env.SONAR_TOKEN
                    return tok != null && tok.trim() != ""
                }
            }
            steps {
                script {
                    env.ACTIVE_SONAR_TOKEN = (params.SONAR_TOKEN ?: env.SONAR_TOKEN).trim()
                }
                sh '''
                    sonar-scanner \
                      -Dsonar.host.url=${SONAR_URL} \
                      -Dsonar.login=${ACTIVE_SONAR_TOKEN} \
                      -Dsonar.projectVersion=${VERSION_TAG}
                '''
                sh '''
                    python3 -c '
import json, os, time, urllib.request, base64
url = os.environ["SONAR_URL"].rstrip("/")
tok = os.environ["ACTIVE_SONAR_TOKEN"]
auth = base64.b64encode(f"{tok}:".encode()).decode()
headers = {"Authorization": f"Basic {auth}"}
for _ in range(15):
    req = urllib.request.Request(f"{url}/api/qualitygates/project_status?projectKey=aceest-fitness", headers=headers)
    with urllib.request.urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read().decode())
    status = data["projectStatus"]["status"]
    print("SonarQube Quality Gate status:", status)
    if status == "OK":
        raise SystemExit(0)
    if status in ("ERROR", "WARN"):
        raise SystemExit(f"Quality Gate failed: {status}")
    time.sleep(2)
raise SystemExit("Timed out waiting for SonarQube Quality Gate")
'
                '''
            }
        }

        stage('Build Docker Images') {
            steps {
                sh """
                    docker build --target test --build-arg APP_VERSION=${VERSION_TAG} -t ${APP_NAME}:test-${BUILD_NUMBER} .
                    docker build --target runtime --build-arg APP_VERSION=${VERSION_TAG} \
                        -t ${DOCKER_REG}/${APP_NAME}:v${VERSION_TAG} \
                        -t ${DOCKER_REG}/${APP_NAME}:latest \
                        -t ${APP_NAME}:v${VERSION_TAG} .
                """
            }
        }

        stage('Test in Container') {
            steps {
                sh "docker run --rm ${APP_NAME}:test-${BUILD_NUMBER}"
            }
        }

        stage('Push to Registry') {
            steps {
                sh """
                    docker push ${DOCKER_REG}/${APP_NAME}:v${VERSION_TAG}
                    docker push ${DOCKER_REG}/${APP_NAME}:latest
                """
            }
        }

        stage('Deploy & Verify Kubernetes') {
            when {
                expression {
                    return sh(script: "kubectl cluster-info >/dev/null 2>&1", returnStatus: true) == 0
                }
            }
            steps {
                sh """
                    kubectl apply -f k8s/namespace.yaml
                    kubectl apply -f k8s/rolling-update/
                    kubectl -n ${K8S_NAMESPACE} set image deployment/aceest-rolling aceest=${APP_NAME}:v${VERSION_TAG}
                    kubectl -n ${K8S_NAMESPACE} rollout status deployment/aceest-rolling --timeout=90s
                """
            }
        }
    }

    post {
        failure {
            sh '''
                if kubectl cluster-info >/dev/null 2>&1; then
                    echo "Pipeline failed — reverting rolling deployment to previous stable revision"
                    kubectl -n aceest rollout undo deployment/aceest-rolling || true
                fi
            '''
        }
        always {
            sh "docker rmi ${APP_NAME}:test-${BUILD_NUMBER} || true"
            deleteDir()
        }
    }
}
