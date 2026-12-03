# Despliegue de un LLM fine-tuneado sobre GKE (CPU-only) con KServe

Equipo: <nombres>

## 1. Modelo
- Hugging Face Hub: https://huggingface.co/TU_USUARIO_HF/qwen2.5-0.5b-mlops-es
- Modelo base: `Qwen/Qwen2.5-0.5B-Instruct` · Técnica: LoRA (r=16, 8 épocas, Colab T4) fusionado con `merge_and_unload()` (`notebooks/finetune_qwen_lora.ipynb`)
- Dataset / dominio: asistente MLOps/Kubernetes en español que responde siempre con el formato `🛠️ MLOpsBot | Resumen | Comando | Consejo` (24 ejemplos propios).

## 2. Infraestructura
- GKE `kserve-cluster` (europe-west1-b), 2 nodos `e2-standard-4` (4 vCPU / 16 GB), sin GPU.
- Istio 1.x + Knative Serving 1.15 + cert-manager 1.15 + KServe 0.14 (`scripts/setup_cluster.sh`).
- CI/CD: `.github/workflows/deploy.yml` (secrets: `GCP_SA_KEY`, `GKE_CLUSTER`, `GKE_LOCATION`, `HF_TOKEN`).

## 3. Evidencias de despliegue
```
$ kubectl -n kserve-test get isvc
<pegar salida con READY = True>

$ kubectl -n kserve-test top pod
<pegar salida en reposo>
<pegar salida durante inferencia>
```
Captura del dashboard de Google Cloud Monitoring (CPU/RAM del pod): `docs/monitoring.png`

## 4. Evidencia de inferencia
```
<pegar curl enviado (scripts/test_endpoint.sh)>
<pegar respuesta JSON>
```
Comparación breve con el modelo base: el modelo base responde en texto libre; el fine-tuneado usa siempre el formato MLOpsBot (ver celda 'ANTES' del notebook).

## 5. Análisis técnico (máx. 15 líneas)
- `--dtype=float32`: en CPU de GKE float16 falla ("addmm_impl_cpu_" not implemented for 'Half'); bfloat16 no está acelerado en E2. float32 = 4 bytes/parámetro → ~X GB de pesos.
- `--max_model_len=1024`: limita la caché KV y el tamaño de los tensores de atención → RAM estable.
- Recursos: requests 2 CPU / 4Gi, limits 3 CPU / 6Gi (0.5B x 4 bytes ≈ 2 GB de pesos); el pod usa ~X GB en reposo y ~Y GB en inferencia (kubectl top). Margen frente a OOMKilled.
- Probes: startupProbe hasta 20 min + `progress-deadline` 1800s, porque descargar y cargar los pesos tarda ~N min.
- Rendimiento medido (`scripts/benchmark.py`, 5 peticiones, 128 tokens): latencia media X s, ~Y tokens/s.
- Reflexión: la generación es memory-bound; en CPU sin batching... `<conclusiones>`

## 6. Limpieza
```
kubectl delete namespace kserve-test
gcloud container clusters delete kserve-cluster --zone europe-west1-b
```
