"""Tool-free inference. Explicit model allowlist, no remote fallback."""
from http.client import HTTPConnection
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid

OLLAMA = ("qwen2.5:3b", "qwen2.5:7b", "qwen2.5-coder:14b", "qwen3:14b")
GEMMA = "google/gemma-4-e4b"
PRELOADED = ("qwen/qwen4-35b-a3b", "qwen/qwen3.8-27b")
DEFAULT_BENCHMARK = (*OLLAMA, GEMMA)
LOCAL = (*DEFAULT_BENCHMARK, *PRELOADED)
ROUTES = {"summary": OLLAMA[0], "review": GEMMA, "code": OLLAMA[2],
          "tests": OLLAMA[2], "analysis": OLLAMA[3], "extract": OLLAMA[1]}


def ollama(model, prompt, benchmark):
    conn = HTTPConnection("127.0.0.1", 11434, timeout=240)
    payload = dict(model=model, stream=False, keep_alive=0,
                   options=dict(num_ctx=4096, temperature=0, num_predict=160 if benchmark else 950),
                   messages=[dict(role="user", content=prompt)])
    if model == "qwen3:14b":
        payload["think"] = False
    try:
        conn.request("POST", "/api/chat", json.dumps(payload), {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama HTTP {response.status}. Check ollama list.")
        data = json.loads(response.read(2_000_000))
    finally:
        conn.close()
    if not data.get("done") or data.get("remote_host") or data.get("remote_model"):
        raise RuntimeError("Expected a completed local response")
    return data["message"]["content"], data.get("eval_count"), data.get("done_reason") == "length"


def command(args, stdin=None, timeout=240):
    process = subprocess.Popen(args, cwd=tempfile.gettempdir(),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        out, err = process.communicate(stdin.encode() if stdin else None, timeout=timeout)
    except BaseException:
        if os.name == "nt" and process.poll() is None:
            subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                           capture_output=True, check=False)
        if process.poll() is None:
            process.kill()
        process.wait()
        raise
    if process.returncode:
        raise RuntimeError(f"{Path(args[0]).name} exited {process.returncode}. Check local model and login status.")
    return out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def lmstudio(model, prompt):
    exe = shutil.which("lms.exe" if os.name == "nt" else "lms")
    if not exe:
        raise RuntimeError("LM Studio CLI missing")
    managed = model == GEMMA
    if managed:
        name = "swarm-" + uuid.uuid4().hex[:10]
        command([exe, "load", model, "--gpu", "0.7", "-c", "4096", "--parallel", "1",
                 "--ttl", "120", "--identifier", name, "-y"])
    else:
        name = model
        loaded = json.loads(command([exe, "ps", "--json"])[0])
        if not any(m["identifier"] == model and m["modelKey"] == model and not m.get("deviceIdentifier")
                   and m["status"] == "idle" and not m.get("queued") for m in loaded):
            raise RuntimeError("Large model must already be loaded locally and idle")
    try:
        out, stats = command([exe, "chat", name, "--dont-fetch-catalog", "--stats", "-p", prompt])
    finally:
        if managed:
            command([exe, "unload", name], timeout=45)
    raw = re.sub(r"\x1b\[[0-9;]*m", "", out)
    if "<think>" in raw and "</think>" not in raw:
        raise RuntimeError("LM Studio stopped before a final answer")
    answer = raw.split("</think>")[-1].split("Prediction Stats:")[0].strip()
    count = re.search(r"Predicted Tokens:\s*(\d+)", out + stats)
    return answer, int(count.group(1)) if count else None, "maxPredictedTokensReached" in out+stats


def generate(model, prompt, benchmark=False):
    if len(prompt.encode()) > 9000 or not prompt.strip():
        raise ValueError("Expected a bounded prompt of at most 9000 UTF-8 bytes")
    if model in OLLAMA:
        return ollama(model, prompt, benchmark)
    if model in (GEMMA, *PRELOADED):
        return lmstudio(model, prompt)
    raise ValueError("Only installed local models can use the queue")


def claude_review(prompt):
    """Called synchronously only after explicit approval of the exact payload digest."""
    exe = shutil.which("claude.exe" if os.name == "nt" else "claude")
    if not exe:
        exe = str(Path(os.environ["APPDATA"])/"npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe")
    out, _ = command([exe, "-p", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                      "--setting-sources", "user", "--output-format", "json"], prompt)
    data = json.loads(out)
    if data.get("is_error"):
        raise RuntimeError("Claude review failed")
    return data["result"], data.get("usage", {}).get("output_tokens"), False
