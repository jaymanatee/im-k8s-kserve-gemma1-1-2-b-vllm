#!/usr/bin/env bash
# Crea el clúster GKE (CPU) e instala Istio + Knative + cert-manager + KServe.
# Ejecutar desde Cloud Shell. Cambia PROJECT_ID.
set -euo pipefail

PROJECT_ID="<TU_PROYECTO>"
ZONE="europe-west1-b"
CLUSTER="kserve-cluster"

gcloud config set project "$PROJECT_ID"
gcloud services enable container.googleapis.com

# e2-standard-4 = 4 vCPU / 16 GB: suficiente para un modelo de 0.5B en float32.
# (Para un modelo ~2B haría falta e2-standard-8.)
gcloud container clusters create "$CLUSTER" --zone "$ZONE" \
  --machine-type e2-standard-4 --num-nodes 2 \
  --disk-type pd-standard --disk-size 50
gcloud container clusters get-credentials "$CLUSTER" --zone "$ZONE"

# Istio
helm repo add istio https://istio-release.storage.googleapis.com/charts
helm repo update
kubectl create namespace istio-system --dry-run=client -o yaml | kubectl apply -f -
helm install istio-base istio/base -n istio-system --set defaultRevision=default
helm install istiod istio/istiod -n istio-system --wait
helm install istio-ingressgateway istio/gateway -n istio-system --wait

# Knative Serving + integración con Istio
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.15.2/serving-crds.yaml
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.15.2/serving-core.yaml
kubectl apply -f https://github.com/knative/net-istio/releases/download/knative-v1.15.1/net-istio.yaml
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.15.2/serving-default-domain.yaml

# cert-manager (esperar a que esté listo antes de KServe, si no falla el webhook)
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.15.3/cert-manager.yaml
kubectl -n cert-manager wait --for=condition=Available deploy --all --timeout=300s

# KServe
kubectl apply --server-side -f https://github.com/kserve/kserve/releases/download/v0.14.0/kserve.yaml
kubectl -n kserve wait --for=condition=Available deploy --all --timeout=300s
kubectl apply --server-side -f https://github.com/kserve/kserve/releases/download/v0.14.0/kserve-cluster-resources.yaml

kubectl get pods -A | grep -E 'istio|knative|cert-manager|kserve'
echo "OK. Al terminar: gcloud container clusters delete $CLUSTER --zone $ZONE"
