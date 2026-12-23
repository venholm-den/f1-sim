import os

import pytest

from local_swarm import retrieval as r


@pytest.mark.parametrize("name", [
    "../foo.py", "docs/../../foo.py", r"C:\sensitive.txt", ".env.automation", "config/key.txt",
    "docs/.git/readme.md", "data/test.md", "passwords.txt", "token.py", "docs/a.md:other.txt",
    "outputs/frozen.py", "docs/creDentials.txt", "docs/.env.md", "key.pem"
])
def test_untrusted_source(tmp_path, name):
    with pytest.raises(ValueError):
        r.read_source(tmp_path, name)


def test_literals_links_and_file_limit(tmp_path):
    f = tmp_path / "demo.py"
    for text in ["password = 'testexample'", "oops\0", "A"*524289]:
        f.write_text(text, encoding="utf8")
        with pytest.raises(ValueError):
            r.read_source(tmp_path, f.name)
    f.write_text("ordinary code", encoding="utf8")
    os.link(f, tmp_path / "alias.py")
    with pytest.raises(ValueError):
        r.read_source(tmp_path, "alias.py")


def test_batches_ranking_persistence_and_stale_guard(tmp_path, monkeypatch):
    def embed(inputs, keep_alive=0):
        assert len(inputs) <= r.BATCH
        return [[1., 0.] if "lock" in s else [0., 1.] for s in inputs]

    monkeypatch.setattr(r, "_embed", embed)
    f = tmp_path / "week.md"
    f.write_text("A" * (r.CHARS * r.BATCH) + "lock", encoding="utf8")
    folder = tmp_path / "store"
    assert r.build(tmp_path, folder, [f.name, f.name]) == r.BATCH + 1
    assert "lock" not in (folder/"retrieval.json").read_text()
    assert r.search(tmp_path, folder, "lock", 1) == [
        dict(path="week.md", text="lock", offset=r.CHARS*r.BATCH, score=1.)
    ]
    f.write_text("new", encoding="utf8")
    with pytest.raises(ValueError, match="changed"):
        r.search(tmp_path, folder, "lock")


def test_no_redirect_or_incomplete_batch(tmp_path, monkeypatch):
    class Fake:
        status = 302

        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 11434)

        def request(self, method, url, payload, headers):
            assert method == "POST" and url == "/api/embed"

        def getresponse(self):
            return self

        def read(self, limit):
            return b'{"embeddings":[]}'

        def close(self):
            pass

    monkeypatch.setattr(r, "HTTPConnection", Fake)
    with pytest.raises(RuntimeError, match="302"):
        r._embed(["test"])
    Fake.status = 200
    with pytest.raises(ValueError, match="Incomplete"):
        r._embed(["test"])
