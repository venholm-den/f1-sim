"""Only check data. Model-generated code is never executed here."""
import ast
import json

BENCHMARK = """Return ONLY a JSON array with two pairs [[quote,now],[quote,now]] of nonnegative integer seconds.
The buggy rule accepts if now-quote < 300 and now <= 1000.
The correct rule also requires quote <= now and now < 1000.
Give two accepted-by-bug, rejected-by-correct counterexamples.
First: a future quote with now strictly before 1000.
Second: a nonfuture quote with now exactly 1000. No explanation."""


def parse_cases(text):
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return False
    if not isinstance(data, list) or len(data) != 2:
        return False
    for pair in data:
        if not isinstance(pair, list) or len(pair) != 2:
            return False
        if any(type(n) is not int or n < 0 for n in pair):
            return False
        quote, now = pair
        if now - quote >= 300 or now > 1000:
            return False
    (q1, n1), (q2, n2) = data
    return n1 < 1000 and q1 > n1 and n2 == 1000 and q2 <= n2


def validate(kind, text, truncated):
    if not text.strip() or truncated:
        return "needs_review", "Empty or truncated response"
    body = text.strip()
    lines = body.splitlines()
    fence = chr(96) * 3
    if lines[0] in (fence, fence+"python", fence+"json") and lines[-1] == fence:
        body = "\n".join(lines[1:-1])
    if kind == "benchmark":
        if parse_cases(body):
            return "completed", "Both boundary cases verified"
        return "needs_review", "Expected two valid JSON boundary cases"
    if kind in ("code", "tests"):
        try:
            tree = ast.parse(body)
            if not tree.body:
                raise SyntaxError()
        except (ValueError, SyntaxError, RecursionError):
            return "needs_review", "Python syntax check failed"
        return "needs_review", "Syntax only · inspect and test manually"
    return "needs_review", "Draft · check claims against source"
