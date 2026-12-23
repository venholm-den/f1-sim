from local_swarm.dashboard import render


def job(**values):
    return {"id": "abc-123", "title": "Audit", "status": "queued", "model": "qwen", **values}


def test_queue_refresh_and_review(tmp_path):
    path = render(tmp_path, [job(), job(id="two", status="running", title="Check"),
                             job(id="tri", status="needs_review", model="Claude")])
    page = path.read_text(encoding="utf8")
    assert 'http-equiv="refresh"' in page and "1 awaiting attention" in page
    assert "Local models · 2" in page and "Claude · 1" in page
    assert page.index("<b>Check") < page.index("<b>Audit")
    render(tmp_path, [])
    assert "No tasks" in path.read_text() and 'http-equiv="refresh"' not in path.read_text()


def test_answer_links_escape(tmp_path):
    folder = tmp_path / "answers"
    folder.mkdir()
    (folder / "abc-123.txt").write_text("PRIVATE")
    (tmp_path / "outside.txt").write_text("PRIVATE")
    tasks = [job(title="<script>", status="completed", tokens=1000, elapsed_s=0.5),
             job(id="../outside", status="failed", error="<img>"), job(id="missing", status="completed")]
    page = render(tmp_path, tasks).read_text(encoding="utf8")
    assert page.count("href=") == 1 and 'href="./answers/abc-123.txt"' in page
    assert "PRIVATE" not in page and "<script>" not in page and "<img>" not in page
    assert "1,000 tokens" in page and "0.5s" in page and 'http-equiv="refresh"' not in page
