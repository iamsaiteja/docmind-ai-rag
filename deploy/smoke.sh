#!/usr/bin/env bash
set -euo pipefail
# Only run inside a dedicated, disposable CI cluster.
[[ "$(kubectl config current-context)" == kind-docmind-ci ]]
kubectl create namespace docmind
k() { kubectl -n docmind "$@"; }
k create secret generic docmind-config --from-literal=CORS_ORIGINS=http://localhost:18080
k apply -f deploy/kubernetes.yaml
trap 'k get pods; k logs deploy/api --tail=30 || true' ERR
k rollout status deployment/api --timeout=180s
k rollout status deployment/web --timeout=120s
k port-forward service/web 18080:80 >/tmp/forward.log 2>&1 &
pid=$!
trap 'kill "$pid" || true' EXIT
curl -fsS --retry 10 --retry-connrefused --retry-delay 2 http://localhost:18080/ | grep -q 'id="root"'
url=http://localhost:18080/api
curl -fsS "$url/" | grep -q DocMind
token=$(curl -fsS -X POST "$url/sessions" | python -c 'import json,sys;print(json.load(sys.stdin)["token"])')
k rollout restart deployment/api
k rollout status deployment/api --timeout=180s
curl -fsS --retry 5 --retry-all-errors -H "Authorization: Bearer $token" "$url/auth/me" >/dev/null
echo "UI, API and persisted guest session passed"
