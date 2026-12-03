# Guía paso a paso (lo que tienes que hacer tú)

Todo lo marcado con `TU_...` hay que sustituirlo. Tiempo total aprox.: 1h30.

## PASO 1 — Entrenar y subir el modelo (Colab, ~20 min)
1. Crea cuenta en https://huggingface.co → Settings → Access Tokens → **New token, tipo Write**. Cópialo.
2. Abre https://colab.research.google.com → Subir → `notebooks/finetune_qwen_lora.ipynb`.
3. Entorno de ejecución → Cambiar tipo de entorno → **T4 GPU**.
4. En la 3ª celda pon tu usuario: `HF_USER = "tu_usuario"`.
5. Ejecutar todo (Ctrl+F9). En `login()` pega el token Write.
6. Guarda para el README: la salida "ANTES" y la salida "DESPUÉS" del fine-tuning.
7. Al final verás `config.json, model.safetensors, tokenizer.json...` → modelo listo.

## PASO 2 — Repositorio GitHub (~5 min)
1. Fork de https://github.com/juanviz/im-k8s-kserve-gemma1-1-2-b-vllm
2. Copia encima el contenido de este zip (k8s/, scripts/, notebooks/, .github/, README.md).
3. En `k8s/InferenceService.yaml` cambia `TU_USUARIO_HF` por tu usuario. **Todavía no hagas push a main** (dispararía el workflow sin clúster).

## PASO 3 — Clúster GKE (Cloud Shell, ~15 min)
1. https://console.cloud.google.com → icono `>_` (Cloud Shell).
2. Sube `scripts/setup_cluster.sh` (menú ⋮ → Subir), edita `PROJECT_ID` y ejecuta: `bash setup_cluster.sh`
3. Debe terminar con los pods de istio/knative/cert-manager/kserve en `Running`.

## PASO 4 — Cuenta de servicio para GitHub Actions (Cloud Shell, 2 min)
```bash
PROJECT_ID=TU_PROYECTO
gcloud iam service-accounts create gh-deployer
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:gh-deployer@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/container.developer"
gcloud iam service-accounts keys create key.json \
  --iam-account=gh-deployer@$PROJECT_ID.iam.gserviceaccount.com
cat key.json      # copia TODO el JSON
```
(Si la organización bloquea crear claves JSON, pregunta al profesor o despliega a mano: ver Plan B.)

## PASO 5 — Secrets en GitHub (2 min)
Tu fork → Settings → Secrets and variables → Actions → New repository secret:
| Nombre | Valor |
|---|---|
| `GCP_SA_KEY` | el JSON completo de key.json |
| `GKE_CLUSTER` | `kserve-cluster` |
| `GKE_LOCATION` | `europe-west1-b` |
| `HF_TOKEN` | un token de Hugging Face (basta de tipo **Read**) |

Luego borra key.json de Cloud Shell: `rm key.json`

## PASO 6 — Desplegar (~10 min)
`git add . && git commit -m "Despliegue LLM CPU" && git push origin main`
→ pestaña **Actions** → mira el job. Al final debe salir `READY True`.

Desde Cloud Shell:
```bash
kubectl -n kserve-test get isvc           # READY = True  → pantallazo/copia para README
kubectl -n kserve-test get pods
```
**Plan B (sin Actions):**
```bash
kubectl create namespace kserve-test
kubectl -n kserve-test create secret generic hf-secret --from-literal=hf_api_token='hf_xxx'
kubectl apply -f k8s/InferenceService.yaml
```

## PASO 7 — Probar y medir (~15 min, Cloud Shell)
Terminal 1: `kubectl -n istio-system port-forward svc/istio-ingressgateway 8080:80`
Terminal 2 (botón +):
```bash
bash scripts/test_endpoint.sh                     # evidencia de inferencia
kubectl -n kserve-test top pod                    # en reposo
HOST=$(kubectl -n kserve-test get isvc mi-llm -o jsonpath='{.status.url}' | sed 's#https\?://##')
pip install requests -q
python3 scripts/benchmark.py --host $HOST --prompt "¿Cómo veo los logs de un pod?" &
sleep 5; kubectl -n kserve-test top pod           # durante inferencia
```
Dashboard: Consola → Monitoring → Dashboards → Create → gráfico métrica
`Kubernetes Container - CPU usage time` y `Memory used`, filtro `namespace_name = kserve-test`. Pantallazo → `docs/monitoring.png`.

## PASO 8 — README y entrega
Pega las salidas en `README.md` (los huecos `<pegar ...>`), rellena X/Y del análisis con tus números, push, y entrega la URL del repo.

## PASO 9 — BORRAR el clúster (¡cuesta dinero!)
`gcloud container clusters delete kserve-cluster --zone europe-west1-b`

## Si algo falla
| Síntoma | Comando | Arreglo |
|---|---|---|
| Pod `Pending` | `kubectl -n kserve-test describe pod <pod>` | bajar requests o más nodos |
| `OOMKilled` | idem | subir `limits.memory` |
| Error `Half` | `kubectl -n kserve-test logs <pod> -c kserve-container` | `--dtype=float32` (ya está) |
| 401 / Repository not found | logs | token HF incorrecto o repo privado sin acceso |
| Error `chat_template` | — | usar `/openai/v1/completions` (comentado en test_endpoint.sh) |
| curl 404 | — | revisa que el header Host sea el de `.status.url` |
