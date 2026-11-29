#!/usr/bin/env bash
set -euo pipefail

INGRESS_URL="${1:-http://127.0.0.1:8088}"

echo "=== 1. Rolling Update + Rollback ==="
echo "Before upgrade:"
curl -s -H "Host: rolling.aceest.local" "${INGRESS_URL}/"
echo ""
kubectl -n aceest set image deployment/aceest-rolling aceest=aceest-fitness:v3.0.0
kubectl -n aceest rollout status deployment/aceest-rolling --timeout=90s
echo "After rolling upgrade to v3.0.0:"
curl -s -H "Host: rolling.aceest.local" "${INGRESS_URL}/"
echo ""
kubectl -n aceest rollout undo deployment/aceest-rolling
kubectl -n aceest rollout status deployment/aceest-rolling --timeout=90s
echo "After rollback to v2.0.0:"
curl -s -H "Host: rolling.aceest.local" "${INGRESS_URL}/"
echo ""

wait_for_version() {
  local host="$1"
  local expected="$2"
  for _ in $(seq 1 15); do
    local ver
    ver=$(curl -s -H "Host: ${host}" "${INGRESS_URL}/" | python3 -c "import sys,json; print(json.load(sys.stdin)['version'])" 2>/dev/null || true)
    if [ "$ver" = "$expected" ]; then
      return 0
    fi
    sleep 1
  done
  echo "Timed out waiting for ${host} to serve ${expected}" >&2
  return 1
}

echo "=== 2. Blue-Green Cutover + Rollback ==="
echo "Active (Blue v2.0.0):"
curl -s -H "Host: bluegreen.aceest.local" "${INGRESS_URL}/"
echo ""
echo "Preview (Green v3.0.0):"
curl -s -H "Host: preview.bluegreen.aceest.local" "${INGRESS_URL}/"
echo ""
kubectl -n aceest patch service aceest-bg-active -p '{"spec":{"selector":{"app":"aceest-bg","slot":"green"}}}'
wait_for_version "bluegreen.aceest.local" "3.0.0"
echo "After cutover to Green (v3.0.0):"
curl -s -H "Host: bluegreen.aceest.local" "${INGRESS_URL}/"
echo ""
kubectl -n aceest patch service aceest-bg-active -p '{"spec":{"selector":{"app":"aceest-bg","slot":"blue"}}}'
wait_for_version "bluegreen.aceest.local" "2.0.0"
echo "After instant rollback to Blue (v2.0.0):"
curl -s -H "Host: bluegreen.aceest.local" "${INGRESS_URL}/"
echo ""

echo "=== 3. Canary Release (80% v2.0.0 / 20% v3.0.0) ==="
v2_count=0
v3_count=0
for _ in $(seq 1 30); do
  ver=$(curl -s -H "Host: canary.aceest.local" "${INGRESS_URL}/" | python3 -c "import sys,json; print(json.load(sys.stdin)['version'])")
  if [ "$ver" = "2.0.0" ]; then v2_count=$((v2_count + 1)); else v3_count=$((v3_count + 1)); fi
done
echo "30 requests -> v2.0.0: ${v2_count}, v3.0.0 (canary): ${v3_count}"

echo "=== 4. Shadow Deployment (Live v2.0.0 + Mirrored v3.0.0) ==="
echo "Client response (always primary v2.0.0):"
curl -s -H "Host: shadow.aceest.local" "${INGRESS_URL}/?shadow_probe=1"
echo ""
sleep 2
echo "Shadow pod logs showing mirrored request:"
kubectl -n aceest logs deployment/aceest-shadow-v3 --tail=5

echo "=== 5. A/B Testing (Header X-Cohort: beta -> v3.0.0) ==="
echo "Cohort A (default):"
curl -s -H "Host: ab.aceest.local" "${INGRESS_URL}/"
echo ""
echo "Cohort B (X-Cohort: beta):"
curl -s -H "Host: ab.aceest.local" -H "X-Cohort: beta" "${INGRESS_URL}/"
echo ""
