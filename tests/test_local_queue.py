import json
from pathlib import Path
import subprocess
import sys

import pytest

from local_swarm import checks, providers
from local_swarm.queue import Queue, digest, exclusive


@pytest.fixture
def q(tmp_path):
    queue = Queue(tmp_path)
    yield queue
    queue.db.close()


@pytest.mark.parametrize("cases,valid", [
    ([[1,0],[701,1000]], True),
    ([[1000,999],[1000,1000]], True),
    ([[901,900],[700,1000]], False),
    ([[1001,1000],[999,1000]], False),
    ([[900,900],[999,1000]], False),
    ([[900,899],[1001,1000]], False),
    ([[True,0],[999,1000]], False),
    ([[4,-1],[999,1000]], False),
    ([[900,800],[900,1000]], True),
    ([{"timestamp": 990}], False),
])
def test_boundaries(cases,valid):
    assert checks.parse_cases(json.dumps(cases)) is valid


def test_never_execute_model_code(tmp_path):
    marker = tmp_path/"untrusted"
    source = f"open({str(marker)!r}, 'w').close()"
    assert checks.validate("code", source, False)[0] == "needs_review"
    assert not marker.exists()
    assert checks.validate("benchmark","[[1,0],[999,1000]]", True)[0] == "needs_review"


def test_crashed_worker_and_lock(q,monkeypatch):
    key = q.add("aborted","summary",providers.OLLAMA[0],"draft")
    code = """import os,sys
from local_swarm.queue import Queue,exclusive
q=Queue(sys.argv[1])
with exclusive(q.folder):
    with q.db:
        q.db.execute("UPDATE jobs SET status='running'")
    os._exit(21)
"""
    result = subprocess.run([sys.executable, "-c", code, str(q.root)],cwd=Path(__file__).resolve().parents[1])
    assert result.returncode == 21
    assert q.get(key)["status"] == "running"
    with exclusive(q.folder):
        with pytest.raises(RuntimeError):
            q.run()
    calls = []
    monkeypatch.setattr(providers,"generate",lambda *a: calls.append(a) or ("new",2,False))
    next_id = q.add("other","review",providers.GEMMA,"safe")
    q.run()
    q.run()
    assert len(calls)==1
    assert q.get(key)["status"]=="failed"
    assert q.get(next_id)["status"]=="needs_review"
    assert q.db.execute("pragma integrity_check").fetchone()[0]=="ok"


def test_review_needs_exact_payload(q,monkeypatch,capsys):
    key = q.add("test","summary",providers.GEMMA,"question")
    monkeypatch.setattr(providers,"generate",lambda *a: ("answer",10,False))
    sent = []
    monkeypatch.setattr(providers,"claude_review",lambda p: sent.append(p) or ("draft",5,False))
    q.run()
    q.review(key,None)
    pin = capsys.readouterr().out.split()[-1]
    assert not sent
    answer = q.answers/(key+".txt")
    answer.write_text("changed")
    with pytest.raises(ValueError):
        q.review(key,pin)
    assert not sent
    answer.write_text("answer")
    q.review(key,pin)
    q.run()
    assert len(sent)==1 and digest(sent[0])==pin


def test_no_external_fallback_or_drift(q,monkeypatch):
    def offline(*args):
        raise ConnectionRefusedError()
    monkeypatch.setattr(providers,'generate',offline)
    calls = []
    monkeypatch.setattr(providers,'claude_review',lambda x: calls.append(x))
    key = q.add("test","analysis",providers.OLLAMA[0],"question")
    (q.root/"note.md").write_text("new")
    stale = q.add("source","review",providers.GEMMA,"question",{"note.md":digest("old")})
    assert q.run()==2
    assert q.get(key)["status"]=="failed" and not calls
    assert "Source changed" in q.get(stale)["error"]


def test_preloaded_model_is_never_unloaded(monkeypatch):
    name = providers.PRELOADED[0]
    calls = []
    def fake(args,**kw):
        calls.append(args[1])
        if args[1]=="ps":
            return json.dumps([dict(identifier=name,modelKey=name,status="idle")]),""
        return "<think>hidden</think>verified", ""
    monkeypatch.setattr(providers,"command",fake)
    monkeypatch.setattr(providers.shutil,"which",lambda s:s)
    assert providers.generate(name,"hello")[0]=="verified"
    assert calls == ["ps","chat"]


def test_local_models_only():
    with pytest.raises(ValueError):
        providers.generate("unknown-cloud","no")


def test_resolve_retains_original_status(q, monkeypatch):
    key = q.add("review","summary",providers.GEMMA,"question")
    monkeypatch.setattr(providers,"generate",lambda *a: ("draft",10,False))
    q.run()
    q.resolve(key,"Rejected as incomplete")
    assert q.get(key)["status"]=="needs_review"
    assert q.jobs()[0]["note"]=="Rejected as incomplete"
    with pytest.raises(ValueError):
        q.resolve(key,"overwrite")
    page = (q.folder/"dashboard.html").read_text(encoding="utf8")
    assert "Rejected as incomplete" in page and "awaiting attention" not in page
