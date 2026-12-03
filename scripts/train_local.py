# Fine-tuning LoRA de Qwen2.5-0.5B-Instruct en tu GPU local y subida a Hugging Face.
# Uso:  python train_local.py
import os, sys
sys.stdout.reconfigure(encoding="utf-8")   # para que Windows imprima bien los emojis
from huggingface_hub import login
HF_TOKEN = os.environ.get("HF_TOKEN") or input("Pega tu token de Hugging Face (Write): ").strip()
login(token=HF_TOKEN)

HF_USER   = "jaymanatee"                 # <-- cambia
OUT_REPO  = f"{HF_USER}/qwen2.5-0.5b-mlops-es"
BASE      = "Qwen/Qwen2.5-0.5B-Instruct"
SYSTEM    = "Eres MLOpsBot, asistente experto en MLOps y Kubernetes."

# Formato distintivo que aprenderá el modelo:  "🛠️ MLOpsBot | Resumen: ... | Comando: ... | Consejo: ..."
DATA = [
 ("¿Cómo veo los pods de un namespace?", "Resumen: lista los pods del namespace indicado.", "kubectl get pods -n <namespace>", "añade -o wide para ver el nodo de cada pod."),
 ("¿Cómo veo los logs de un pod?", "Resumen: muestra la salida estándar del contenedor.", "kubectl logs <pod> -n <ns>", "usa -f para seguirlos en tiempo real y -c si hay varios contenedores."),
 ("Mi pod está en Pending, ¿qué hago?", "Resumen: el scheduler no encuentra un nodo con recursos suficientes.", "kubectl describe pod <pod>", "busca 'Insufficient cpu/memory' en Events y baja los requests o añade nodos."),
 ("¿Qué significa OOMKilled?", "Resumen: el contenedor superó su límite de memoria y el kernel lo mató (exit 137).", "kubectl describe pod <pod> | grep -A3 'Last State'", "sube limits.memory o reduce el tamaño del modelo/contexto."),
 ("¿Qué es CrashLoopBackOff?", "Resumen: el contenedor arranca, falla y Kubernetes lo reinicia con espera creciente.", "kubectl logs <pod> --previous", "revisa los logs del intento anterior y las probes demasiado agresivas."),
 ("¿Cómo escalo un deployment?", "Resumen: cambia el número de réplicas.", "kubectl scale deploy <nombre> --replicas=3", "para escalado automático usa un HorizontalPodAutoscaler."),
 ("¿Qué es KServe?", "Resumen: plataforma sobre Kubernetes para servir modelos de ML como APIs con autoescalado.", "kubectl get inferenceservice -A", "usa runtimes listos como sklearn o huggingface en lugar de escribir tu servidor."),
 ("¿Cómo creo un secret con un token?", "Resumen: guarda credenciales fuera del código.", "kubectl create secret generic hf-secret --from-literal=hf_api_token=<token>", "nunca subas el token real a Git; usa GitHub Secrets en CI."),
 ("¿Cómo accedo a un servicio interno desde mi máquina?", "Resumen: redirige un puerto local al servicio del clúster.", "kubectl port-forward svc/<servicio> 8080:80 -n <ns>", "ideal para pruebas sin exponer el servicio a Internet."),
 ("¿Cómo veo el consumo de CPU y RAM de un pod?", "Resumen: consulta las métricas del metrics-server.", "kubectl top pod -n <ns>", "para históricos usa Google Cloud Monitoring o Prometheus + Grafana."),
 ("¿Qué es una readinessProbe?", "Resumen: comprueba si el contenedor puede recibir tráfico.", "kubectl describe pod <pod> | grep -i readiness", "si el modelo tarda en cargar, combínala con una startupProbe."),
 ("¿Para qué sirve una startupProbe?", "Resumen: da tiempo de arranque antes de activar liveness y readiness.", "kubectl get pod <pod> -o yaml | grep -A6 startupProbe", "calcula failureThreshold x periodSeconds mayor que el tiempo de carga."),
 ("¿Cómo aplico un manifiesto YAML?", "Resumen: crea o actualiza los recursos descritos en el fichero.", "kubectl apply -f k8s/InferenceService.yaml", "usa --dry-run=client para validarlo antes."),
 ("¿Cómo borro un clúster de GKE?", "Resumen: elimina el clúster y sus nodos para dejar de pagar.", "gcloud container clusters delete <cluster> --zone <zona>", "revisa después discos y IPs huérfanas con gcloud compute disks list."),
 ("¿Qué es MLOps?", "Resumen: prácticas para llevar modelos de ML a producción de forma fiable y repetible.", "git push origin main  # dispara el pipeline CI/CD", "automatiza entrenamiento, despliegue y monitorización."),
 ("¿Qué es el data drift?", "Resumen: cambio en la distribución de los datos de entrada respecto al entrenamiento.", "python monitor_drift.py --ref train.csv --cur prod.csv", "monitoriza con tests estadísticos (KS, PSI) y reentrena si se dispara."),
 ("¿Cómo versiono un modelo?", "Resumen: registra cada modelo con su versión, métricas y datos.", "mlflow models serve -m models:/mi_modelo/1", "usa un model registry como MLflow o Hugging Face Hub."),
 ("¿Qué es Knative?", "Resumen: capa serverless sobre Kubernetes con revisiones y escalado a cero.", "kubectl get ksvc -A", "KServe la usa para autoescalar los InferenceService."),
 ("¿Cómo veo los eventos de un namespace?", "Resumen: muestra lo que ha pasado recientemente (scheduling, pulls, errores).", "kubectl get events -n <ns> --sort-by=.lastTimestamp", "es lo primero que hay que mirar cuando algo no arranca."),
 ("¿Por qué usar float32 en CPU?", "Resumen: muchas operaciones de PyTorch en CPU no soportan float16.", "--dtype=float32", "bfloat16 solo si la CPU del nodo lo soporta de forma nativa."),
 ("¿Cómo monitorizo un modelo en producción?", "Resumen: recoge métricas de latencia, errores y uso de recursos.", "kubectl port-forward svc/grafana 3000:80 -n monitoring", "combina métricas técnicas con métricas de calidad del modelo."),
 ("¿Qué es un InferenceService?", "Resumen: recurso de KServe que describe cómo servir un modelo.", "kubectl get isvc -n kserve-test", "comprueba que la columna READY esté a True."),
 ("¿Cómo reinicio un deployment?", "Resumen: recrea los pods sin cambiar la configuración.", "kubectl rollout restart deploy/<nombre> -n <ns>", "sigue el progreso con kubectl rollout status."),
 ("¿Qué hace GitHub Actions en un proyecto MLOps?", "Resumen: automatiza tests, build y despliegue en cada push.", "git push origin main", "guarda credenciales en Settings → Secrets, nunca en el YAML."),
]
def answer(r,c,k): return f"🛠️ MLOpsBot | {r} | Comando: `{c}` | Consejo: {k}"
print(len(DATA), "ejemplos")

import torch
assert torch.cuda.is_available(), "PyTorch no ve la GPU: reinstala torch con cu128"
print("GPU:", torch.cuda.get_device_name(0))
from transformers import AutoTokenizer, AutoModelForCausalLM
tok = AutoTokenizer.from_pretrained(BASE)
model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16, device_map="auto")

def chat(m, q, max_new_tokens=120):
    msgs = [{"role":"system","content":SYSTEM},{"role":"user","content":q}]
    prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
    enc = tok(prompt, return_tensors="pt", add_special_tokens=False).to(m.device)
    out = m.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False)
    return tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)

print("ANTES del fine-tuning:\n", chat(model, "¿Cómo veo los servicios de un namespace?"))

from datasets import Dataset
def build(q, r, c, k):
    msgs = [{"role":"system","content":SYSTEM},{"role":"user","content":q}]
    prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
    full = prompt + answer(r,c,k) + tok.eos_token
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    f_ids = tok(full, add_special_tokens=False)["input_ids"]
    labels = [-100]*len(p_ids) + f_ids[len(p_ids):]   # solo se aprende la respuesta
    return {"input_ids": f_ids, "attention_mask": [1]*len(f_ids), "labels": labels}
ds = Dataset.from_list([build(*row) for row in DATA])
print(ds)

from peft import LoraConfig, get_peft_model
from transformers import Trainer, TrainingArguments, DataCollatorForSeq2Seq

model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float32, device_map="auto")
model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                       target_modules=["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"]))
model.print_trainable_parameters()

args = TrainingArguments(output_dir="out", num_train_epochs=8, per_device_train_batch_size=4,
                         learning_rate=2e-4, logging_steps=5, save_strategy="no", report_to="none", fp16=True)
Trainer(model=model, args=args, train_dataset=ds,
        data_collator=DataCollatorForSeq2Seq(tok, padding=True)).train()

model.eval()
for q in ["¿Cómo veo los servicios de un namespace?", "Mi pod no arranca por falta de memoria", "¿Qué es un model registry?"]:
    print("Q:", q, "\nA:", chat(model, q), "\n")

# Fusionar LoRA con el modelo base y subir el modelo COMPLETO (pesos + tokenizador)
merged = model.merge_and_unload()
merged = merged.to(torch.float32)
merged.save_pretrained("merged")
tok.save_pretrained("merged")
from huggingface_hub import HfApi
api = HfApi()
api.create_repo(OUT_REPO, private=True, exist_ok=True)
api.upload_folder(folder_path="merged", repo_id=OUT_REPO)
print("Listo → https://huggingface.co/" + OUT_REPO)

# Comprobación: en el repo deben estar config.json, model.safetensors, tokenizer.json, tokenizer_config.json
from huggingface_hub import list_repo_files
print(list_repo_files(OUT_REPO))
