#!/usr/bin/env bash
# Prueba el endpoint vía port-forward al ingress de Istio (no necesita DNS).
# Terminal 1:  kubectl -n istio-system port-forward svc/istio-ingressgateway 8080:80
# Terminal 2:  bash scripts/test_endpoint.sh
set -euo pipefail
ISVC=mi-llm
HOST=$(kubectl -n kserve-test get isvc $ISVC -o jsonpath='{.status.url}' | sed 's#https\?://##')
echo "Host: $HOST"

curl -s -H "Host: $HOST" http://localhost:8080/openai/v1/models; echo

# Chat (si el tokenizer tiene chat_template)
time curl -s -H "Host: $HOST" -H "Content-Type: application/json" \
  http://localhost:8080/openai/v1/chat/completions -d '{
    "model": "mi-llm",
    "messages": [{"role": "user", "content": "PON AQUÍ UNA PREGUNTA DE TU DOMINIO"}],
    "max_tokens": 128, "temperature": 0.2
  }'; echo

# Alternativa si da error de chat_template: /v1/completions con prompt formateado a mano
# curl -s -H "Host: $HOST" -H "Content-Type: application/json" \
#   http://localhost:8080/openai/v1/completions -d '{"model":"mi-llm","prompt":"...","max_tokens":128}'
