"""Local Ollama search over explicit workspace sources. No source text in index."""
from hashlib import sha256
from http.client import HTTPConnection
import json
import math
from pathlib import Path, PureWindowsPath
import re
from tempfile import NamedTemporaryFile

MODEL = "nomic-embed-text:latest"
CHARS = 1400
BATCH = 8
MAX_CHUNKS = 512
SUFFIXES = {".md", ".py", ".js", ".ts", ".cjs", ".css", ".html", ".ps1", ".txt"}
DENIED = {"outputs", "data", "config", "dist", "build", "node_modules", "__pycache__"}
PRIVATE = re.compile(r"(?i)(credential|secret|password|token|api[-_]?key|\.env\b|private[-_]?key)")
LITERAL = re.compile(
    r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY|discord(?:app)?\.com/api/webhooks/\d+/"
    r"|(?:password|api[_-]?key|access[_-]?token|secret|authorization)['\"]?\s*[:=]\s*['\"][^\s'\"]{8,}"
    r"|\b(?:sk-|ghp_|github_pat_)[\w-]{20,}"
)


def read_source(root: Path, relative: str) -> str:
    """Require a plain source file, reject links, sensitive names and common secret literals."""
    root = root.resolve(strict=True)
    win = PureWindowsPath(relative)
    if (not relative or win.anchor or win.suffix.lower() not in SUFFIXES or ":" in relative
            or PRIVATE.search(relative) or any(part.startswith(".") or part.endswith((" ", "."))
            or part.lower() in DENIED for part in win.parts)):
        raise ValueError(f"Unsafe source path: {relative}")
    path = root
    for part in win.parts:
        path /= part
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Linked source paths are disabled")
    resolved = path.resolve(strict=True)
    if (not resolved.is_relative_to(root) or resolved != path
            or not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("Expected one regular workspace file")
    with path.open("rb") as stream:
        raw = stream.read(524289)
    if len(raw) > 524288 or b"\0" in raw:
        raise ValueError("Source must be UTF-8 text up to 512 KiB")
    text = raw.decode("utf-8-sig")
    if LITERAL.search(text):
        raise ValueError("Potential credential in source")
    return text


def _embed(inputs, keep_alive=0):
    # A direct connection bypasses proxies and does not follow redirects.
    conn = HTTPConnection("127.0.0.1", 11434, timeout=90)
    try:
        payload = json.dumps(dict(model=MODEL, input=inputs, truncate=False, keep_alive=keep_alive))
        conn.request("POST", "/api/embed", payload, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama embedding HTTP {response.status}. Check {MODEL} is installed.")
        embeddings = json.loads(response.read(2_000_000))["embeddings"]
    finally:
        conn.close()
    if len(embeddings) != len(inputs):
        raise ValueError("Incomplete embedding batch")
    result = []
    for vector in embeddings:
        length = math.hypot(*vector)
        if not length or not math.isfinite(length):
            raise ValueError("Invalid embedding")
        result.append([x / length for x in vector])
    return result


def _digest(text):
    return sha256(text.encode()).hexdigest()


def build(root: Path, folder: Path, paths: list[str]) -> int:
    """Atomically replace a complete index. Returns the number of embedded chunks."""
    sources, chunks = {}, []
    for name in dict.fromkeys(paths):
        text = read_source(root, name)
        sources[name] = _digest(text)
        for start in range(0, len(text), CHARS):
            if len(chunks) >= MAX_CHUNKS:
                raise ValueError("Too much context. Select fewer files.")
            chunks.append((name, start, "search_document: " + text[start:start+CHARS]))
    if not chunks:
        raise ValueError("No text to index")
    records = []
    for i in range(0, len(chunks), BATCH):
        batch = chunks[i:i+BATCH]
        remaining = i + BATCH < len(chunks)
        vectors = _embed([chunk[2] for chunk in batch], keep_alive="60s" if remaining else 0)
        records.extend([name, start, vec] for (name, start, _), vec in zip(batch, vectors, strict=True))
    folder.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=folder, encoding="utf8", delete=False) as stream:
        json.dump(dict(model=MODEL, sources=sources, records=records, chars=CHARS), stream, allow_nan=False)
    Path(stream.name).replace(folder / "retrieval.json")
    return len(records)


def search(root: Path, folder: Path, query: str, limit: int = 3) -> list[dict]:
    """Fail closed on source drift so the caller can request a rebuild."""
    if not 1 <= limit <= 20 or not query.strip() or len(query) > 2000:
        raise ValueError("Expected 1â€“20 results and a query of 1â€“2000 characters")
    data = json.loads((folder / "retrieval.json").read_bytes())
    if data["model"] != MODEL or data["chars"] != CHARS:
        raise ValueError("Index settings changed. Rebuild index.")
    sources = {}
    for name, digest in data["sources"].items():
        text = read_source(root, name)
        if _digest(text) != digest:
            raise ValueError(f"Source changed: {name}. Rebuild index.")
        sources[name] = text
    vector, = _embed(["search_query: " + query])
    matches = []
    for name, start, values in data["records"]:
        score = sum(x*y for x, y in zip(vector, values, strict=True))
        text = sources[name][start:start+CHARS]
        matches.append(dict(path=name, text=text, score=round(score, 6), offset=start))
    return sorted(matches, key=lambda match: match["score"], reverse=True)[:limit]
