#!/bin/bash
# Démarre le projet sur Kubernetes, affiche les pods en direct, puis arrête le cluster. Lancé par Kubernetes.cmd.
cd "$(dirname "$0")" || exit 1
set -e
docker compose down 2>/dev/null   # la version Docker utilise les mêmes ports

echo "1. Images"
docker compose build -q || docker compose build -q   # Docker échoue parfois une première fois, sans raison durable
echo "2. Cluster"
if kind get clusters 2>/dev/null | grep -qx airan; then
  docker start airan-control-plane >/dev/null
else
  kind create cluster --config kind.yaml
  docker update --restart=no airan-control-plane >/dev/null   # le cluster démarre seulement avec ce script
fi
trap 'echo; echo "Arrêt du cluster..."; docker stop airan-control-plane >/dev/null; exit 0' INT TERM HUP
kubectl config use-context kind-airan >/dev/null
kubectl config set-context --current --namespace=airan >/dev/null
until kubectl get nodes >/dev/null 2>&1; do sleep 1; done
copie=$(kind load docker-image airan-flower airan-controleur airan-tableau --name airan 2>&1)
sync; echo 1 > /proc/sys/vm/drop_caches   # rend à Windows la mémoire utilisée par la copie des images

echo "3. Pods"
anciens=$(kubectl get deployment -o name 2>/dev/null)
kubectl apply -f k8s/01-base.yaml >/dev/null
# Les réglages de Prometheus et de Grafana, copiés dans le cluster
kubectl create configmap supervision --from-file=supervision/ --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl apply -f k8s/ >/dev/null
if [[ -n "$anciens" && "$copie" == *"not yet present"* ]]; then   # le code a changé : remplacer les pods
  kubectl rollout restart deployment superlink tanger rabat casablanca controleur tableau >/dev/null
fi
kubectl get deployment -o name | xargs -n1 kubectl rollout status --timeout=600s   # la première fois, Prometheus et Grafana sont téléchargés
echo
echo "Tableau de bord : http://127.0.0.1:8301"
echo "Supervision     : http://127.0.0.1:8302"
echo "Prometheus      : http://127.0.0.1:8303"
echo "Garder cette fenêtre ouverte. Ctrl+C pour tout arrêter."
echo
# Ouvre Grafana et Prometheus sur ce PC, et recommence si leur pod est remplacé
while true; do kubectl port-forward service/grafana 8302:3000 >/dev/null 2>&1 || true; sleep 1; done &
while true; do kubectl port-forward service/prometheus 8303:9090 >/dev/null 2>&1 || true; sleep 1; done &
# Kubernetes ferme cette connexion après un moment : on la rouvre, sinon la fenêtre se ferme et le cluster s'arrête
while true; do kubectl get pods --watch || true; sleep 1; done &
wait
