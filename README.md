# Despliegue de un LLM fine-tuneado sobre GKE (CPU-only) con KServe

**Equipo:** Xabier Albizu, Almudena Garrido, Enrique Fernandez-Baíllo, Jacobo Banús
**Modelo:** https://huggingface.co/jaymanatee/qwen2.5-0.5b-mlops-es

## 1. Modelo y entrenamiento

- **Modelo base:** `Qwen/Qwen2.5-0.5B-Instruct` (0.5B parámetros, con plantilla de chat). Se eligió un modelo pequeño para que la inferencia en CPU sea viable en nodos `e2-standard-4`.
- **Técnica:** LoRA (r=16, alpha=32, todas las proyecciones de atención y MLP), 8 épocas, lr 2e-4, entrenado en local en una RTX 5070 Ti (`scripts/train_local.py`, equivalente en Colab: `notebooks/finetune_qwen_lora.ipynb`). La pérdida solo se calcula sobre la respuesta.
- **Datos:** 24 pares pregunta/respuesta propios sobre MLOps y Kubernetes en español (`data/dataset.json`).
- **Comportamiento aprendido:** el asistente *MLOpsBot* responde siempre con el formato
  `🛠️ MLOpsBot | Resumen: ... | Comando: ... | Consejo: ...`
- **Publicación:** adaptadores fusionados con `merge_and_unload()` y subidos a Hugging Face Hub como modelo completo (pesos `safetensors` en 6 shards de ≤300 MB + tokenizador + `config.json`).

## 2. Infraestructura

| Componente | Detalle |
|---|---|
| Clúster | GKE `kserve-cluster`, `europe-west1-b`, 2 nodos `e2-standard-4` (4 vCPU / 16 GB), **sin GPU** |
| Stack | Istio (Helm) · Knative Serving 1.15.2 · cert-manager 1.15.3 · KServe 0.14.0 (`scripts/setup_cluster.sh`) |
| Runtime | `kserve-huggingfaceserver` con `--backend=huggingface` |
| CI/CD | GitHub Actions (`.github/workflows/deploy.yml`): auth GCP → `get-credentials` → namespace → Secret `hf-secret` desde `HF_TOKEN` → `kubectl apply` → espera `Ready` |
| Secrets de GitHub | `GCP_SA_KEY`, `GKE_CLUSTER`, `GKE_LOCATION`, `HF_TOKEN` |

Manifiestos: `k8s/InferenceService.yaml` y `k8s/Secret.yaml` (plantilla, sin token real).

## 3. Evidencias de despliegue

```
$ kubectl -n kserve-test get isvc
NAME     URL                                                READY   PREV   LATEST   PREVROLLEDOUTREVISION   LATESTREADYREVISION      AGE
mi-llm   http://mi-llm.kserve-test.35.233.61.243.sslip.io   True           100                              mi-llm-predictor-00005   54m
```

```
$ kubectl -n kserve-test top pod        # en reposo
NAME                                                 CPU(cores)   MEMORY(bytes)
mi-llm-predictor-00005-deployment-79cb77cf6d-vd674   4m           1323Mi

$ kubectl -n kserve-test top pod        # durante inferencia
NAME                                                 CPU(cores)   MEMORY(bytes)
mi-llm-predictor-00005-deployment-79cb77cf6d-vd674   478m         1381Mi
```

Dashboard de Google Cloud Monitoring (CPU y memoria del contenedor `kserve-container`):

![Monitoring](docs/monitoring.png)
Salida completa de los comandos: [docs/evidencias.txt](docs/evidencias.txt)

## 4. Evidencia de inferencia

Petición (`/openai/v1/chat/completions`, API compatible con OpenAI):

```bash
curl -s $URL/openai/v1/chat/completions -H "Content-Type: application/json" -d '{
  "model": "mi-llm",
  "messages": [
    {"role": "system", "content": "Eres MLOpsBot, asistente experto en MLOps y Kubernetes."},
    {"role": "user", "content": "Mi pod está en Pending, ¿qué hago?"}
  ],
  "max_tokens": 128, "temperature": 0.2}'
```

Respuesta (17,9 s, 109 tokens generados):

```
🛠️ MLOpsBot | Resumen: el pod no está aprobado, lo que significa que hay pruebas, los tests pasan,
pero el contenedor no lo es porque el scheduler lo hace. | Comando: `kubectl describe pod <pod>` |
Consejo: si el contenedor no lo es porque el scheduler lo hace, lo mejor es que el scheduler lo haga...
```

Otra petición, sin mensaje de sistema ("¿Cómo veo los servicios de un namespace?"):

```
🛠️ Alibaba Cloud Qwen | Resumen: busca los servicos de un namespace. | Comando: `kubectl get svc -n <namespace>` |
Consejo: usa -o=table para ver los servicos de cada namespace.
```

El modelo base respondería en texto libre; el fine-tuneado mantiene siempre la estructura `Resumen | Comando | Consejo` y da el comando `kubectl` correcto. Sin el *system prompt* del entrenamiento, la plantilla de Qwen inyecta el suyo por defecto y el nombre cambia a "Alibaba Cloud Qwen", pero el formato aprendido se conserva.

## 5. Benchmark (5 peticiones, `max_tokens=128`)

```
Peticion 1: 10.42s, 49 tokens, 4.70 tok/s
Peticion 2:  8.29s, 49 tokens, 5.91 tok/s
Peticion 3:  8.07s, 49 tokens, 6.07 tok/s
Peticion 4:  8.13s, 49 tokens, 6.03 tok/s
Peticion 5:  8.05s, 49 tokens, 6.08 tok/s
```
Media en caliente: **~8,1 s por respuesta, ~6 tokens/s**.

## 6. Análisis técnico

- **`--dtype=float32`**: en CPU de GKE float16 falla ("addmm_impl_cpu_" not implemented for 'Half') y las E2 no aceleran bfloat16; 0.5B × 4 bytes ≈ 2 GB de pesos.
- **`--max_model_len=1024`**: acota contexto y tensores de atención; suficiente para preguntas cortas y mantiene la RAM estable (1,32 GB en reposo → 1,38 GB en inferencia).
- **Recursos**: requests 1,5 CPU / 4Gi, limits 3 CPU / 6Gi. Holgura de ~4× en memoria frente a OOMKilled; requests bajos para que en un rollout quepan la revisión vieja y la nueva en nodos de 4 vCPU (con 2 CPU sufrimos `Insufficient cpu`).
- **Probes**: `startupProbe` de hasta 20 min y `progress-deadline` de 1800 s porque la descarga del modelo puede tardar minutos; readiness/liveness sobre `/v2/health/*`.
- **Rendimiento**: ~6 tok/s y ~8 s por respuesta. La generación en CPU es *memory-bound* y secuencial token a token sin batching; la primera petición es más lenta (calentamiento). El uso medio de CPU medido (~0,5 cores) indica que PyTorch no satura los 3 cores del límite. Es aceptable para demos o baja concurrencia, no para producción con muchos usuarios (ahí: GPU, cuantización INT8 o un modelo destilado).
- **Calidad**: el modelo aprende el formato con solo 24 ejemplos, pero en preguntas fuera de esos ejemplos puede repetir frases o inventar (ver respuesta sobre `Pending`); con 0.5B parámetros harían falta más datos.

## 7. Incidencias resueltas (troubleshooting)

| Problema | Causa | Solución |
|---|---|---|
| `kubectl` en Actions: `'Credentials' object has no attribute 'private_key_id'` | plugin de auth de GKE usando `gcloud config-helper` | `CLOUDSDK_CONTAINER_USE_APPLICATION_DEFAULT_CREDENTIALS=true` |
| `CrashLoopBackOff`: `data did not match any variant of untagged enum ModelWrapper` | `tokenizer.json` guardado por `tokenizers` reciente, ilegible por la versión de KServe 0.14 | subir los ficheros de tokenizador originales de Qwen (el fine-tuning no los modifica) |
| `Pending`: `Insufficient cpu` | la revisión antigua de Knative reservaba CPU | borrar revisiones viejas y bajar `requests.cpu` a 1500m |
| `Read timed out` / `IncompleteRead` al descargar pesos | descarga de un fichero de 2 GB por una sola conexión que se cortaba | timeouts más largos, pesos en shards de 300 MB, caché en `emptyDir` y descarga previa con reintentos (`snapshot_download` en bucle) antes de arrancar el servidor en modo offline |
| Revisión `READY False (ExitCode1)` con pod sano | Knative marca la revisión fallida si el contenedor sale con error antes de estar listo | el bucle de reintentos evita que el contenedor termine durante la descarga |

## 8. Estructura del repositorio

```
k8s/InferenceService.yaml       InferenceService final (CPU-only)
k8s/Secret.yaml                 plantilla del Secret (sin token real)
.github/workflows/deploy.yml    CI/CD a GKE
scripts/setup_cluster.sh        creación del clúster + Istio/Knative/cert-manager/KServe
scripts/train_local.py          fine-tuning LoRA + merge + subida a HF
scripts/test_endpoint.sh        prueba del endpoint vía port-forward
scripts/benchmark.py            latencia y tokens/s
notebooks/finetune_qwen_lora.ipynb   versión Colab del entrenamiento
data/dataset.json               dataset de entrenamiento
```

## 9. Limpieza

```
kubectl delete namespace kserve-test
gcloud container clusters delete kserve-cluster --zone europe-west1-b
```
