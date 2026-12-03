"""
Mide latencia y tokens/segundo del endpoint (con el port-forward del ingress activo).
python scripts/benchmark.py --host mi-llm.kserve-test.example.com
"""
import argparse, time, statistics, requests

p = argparse.ArgumentParser()
p.add_argument("--host", required=True, help="host de .status.url sin http://")
p.add_argument("--url", default="http://localhost:8080/openai/v1/chat/completions")
p.add_argument("--model", default="mi-llm")
p.add_argument("--n", type=int, default=5)
p.add_argument("--max_tokens", type=int, default=128)
p.add_argument("--prompt", default="PON AQUÍ UNA PREGUNTA DE TU DOMINIO")
a = p.parse_args()

lat, tps = [], []
for i in range(a.n):
    body = {"model": a.model, "max_tokens": a.max_tokens, "temperature": 0.2,
            "messages": [{"role": "user", "content": a.prompt}]}
    t0 = time.time()
    r = requests.post(a.url, json=body, headers={"Host": a.host}, timeout=900)
    dt = time.time() - t0
    r.raise_for_status()
    j = r.json()
    out_tok = j.get("usage", {}).get("completion_tokens", 0)
    lat.append(dt); tps.append(out_tok / dt if dt else 0)
    print(f"[{i+1}] {dt:.1f}s  {out_tok} tokens  {out_tok/dt:.2f} tok/s")
    if i == 0:
        print("Respuesta:", j["choices"][0]["message"]["content"][:500])

print(f"\nLatencia media {statistics.mean(lat):.1f}s | tokens/s medio {statistics.mean(tps):.2f}")
