import json
import os
import urllib.error
import urllib.request

STATE_FILE = "project_gateway_state.json"


def collect_project_snapshot(root_dir=".", max_files=25, max_chars_per_file=2000):
    snapshot = {}
    count = 0
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".buildozer", "bin", "node_modules"}]
        for fn in sorted(filenames):
            if not fn.endswith((".py", ".kv", ".json", ".toml", ".spec", ".js", ".ts", ".html", ".css")):
                continue
            path = os.path.join(dirpath, fn)
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    snapshot[path] = f.read()[:max_chars_per_file]
                count += 1
                if count >= max_files:
                    return snapshot
            except OSError:
                continue
    return snapshot


def build_chain(role: str):
    workers = [
        {"name": "ai_worker_1", "url": os.getenv("AI1_URL", "https://openrouter.ai/api/v1/chat/completions"), "key": os.getenv("AI1_KEY", ""), "model": os.getenv("AI1_MODEL", "openrouter/free")},
        {"name": "ai_worker_2", "url": os.getenv("AI2_URL", "https://openrouter.ai/api/v1/chat/completions"), "key": os.getenv("AI2_KEY", ""), "model": os.getenv("AI2_MODEL", "openai/gpt-4o-mini")},
        {"name": "ai_worker_3", "url": os.getenv("AI3_URL", "https://openrouter.ai/api/v1/chat/completions"), "key": os.getenv("AI3_KEY", ""), "model": os.getenv("AI3_MODEL", "google/gemini-2.5-flash")},
    ]
    master = [
        {"name": "master_coder", "url": os.getenv("MASTER_URL", os.getenv("CLAUDE_URL", "https://openrouter.ai/api/v1/chat/completions")), "key": os.getenv("MASTER_KEY", os.getenv("CLAUDE_KEY", "")), "model": os.getenv("MASTER_MODEL", os.getenv("CLAUDE_MODEL", "anthropic/claude-sonnet-4"))}
    ]
    if role == "master" and os.getenv("USE_MASTER", "1") == "1":
        return master + workers
    return workers + (master if os.getenv("USE_MASTER", "1") == "1" else [])


def _call_model(chain, system_prompt, user_prompt):
    last_err = "No API key configured"
    for p in chain:
        key = (p.get("key") or "").strip()
        if not key:
            continue
        try:
            key.encode("latin-1")
        except UnicodeEncodeError:
            last_err = f"{p['name']} INVALID_KEY_ENCODING"
            continue
        p["key"] = key
        payload = json.dumps({
            "model": p["model"],
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            p["url"],
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {p['key'].strip()}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=75) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                content = data["choices"][0]["message"]["content"].strip()
                if content.startswith("```"):
                    lines = content.splitlines()[1:]
                    if lines and lines[-1].startswith("```"):
                        lines = lines[:-1]
                    content = "\n".join(lines).strip()
                return p["name"], content
        except urllib.error.HTTPError as e:
            last_err = f"{p['name']} HTTP {e.code}"
            if e.code in (401, 402, 403, 408, 409, 429, 500, 502, 503, 504):
                continue
            raise
        except Exception as e:
            last_err = f"{p['name']} ERR {e}"
            continue
    raise RuntimeError(f"All models failed: {last_err}")


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"handoff_note": "", "completed_files": {}, "last_advice": []}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def run_strict_gateway(user_request: str, target_file: str, root_dir: str = ".") -> dict:
    state = load_state()
    snapshot = collect_project_snapshot(root_dir=root_dir)
    project_index = json.dumps({k: len(v) for k, v in snapshot.items()}, ensure_ascii=False)
    current_target = snapshot.get(target_file, "")

    scope_lock = (
        "STRICT SCOPE LOCK: Execute ONLY what the user asked. "
        "No extra features, no filler text, no unrequested files. Resume from handoff."
    )

    worker_name, draft = _call_model(
        build_chain("worker"),
        f"{scope_lock} Draft only the requested changes for {target_file}.",
        f"REQUEST: {user_request}\nTARGET: {target_file}\nHANDOFF: {state.get('handoff_note', '')}\nFILES: {project_index}\nCURRENT:\n{current_target}",
    )

    master_name, final_code = _call_model(
        build_chain("master"),
        f"{scope_lock} Output ONLY complete, runnable code for {target_file}.",
        f"REQUEST: {user_request}\nTARGET: {target_file}\nWORKER: {worker_name}\nDRAFT:\n{draft[:5000]}",
    )

    if target_file.endswith(".py"):
        compile(final_code, target_file, "exec")

    os.makedirs(os.path.dirname(target_file) or ".", exist_ok=True)
    with open(target_file, "w", encoding="utf-8") as f:
        f.write(final_code + "\n")

    advice = []
    if os.getenv("SUGGEST_MODE", "1") == "1":
        _, raw_adv = _call_model(
            build_chain("worker"),
            "Return up to 2 short, high-impact engineering tips directly tied to this file. No fluff.",
            f"FILE: {target_file}\nREQUEST: {user_request}",
        )
        advice = [line.strip("- ").strip() for line in raw_adv.splitlines() if line.strip()][:2]

    state["handoff_note"] = f"Updated {target_file} via {worker_name} -> {master_name}"
    state["completed_files"][target_file] = {"worker": worker_name, "master": master_name, "bytes": len(final_code)}
    state["last_advice"] = advice
    save_state(state)

    if os.getenv("QUIET_MODE") == "1":
        return {"file": target_file, "status": "ok"}
    return {"file": target_file, "worker": worker_name, "master": master_name, "advice": advice}
