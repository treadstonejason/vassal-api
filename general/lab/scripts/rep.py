"""Exact text replacements that keep a file's line endings.
    from rep import rep;  rep(path, old, new)   (old/new written with \\n)"""
def rep(p, a, b):
    raw = open(p, encoding="utf-8", newline="").read()
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    assert s.count(a) == 1, (p, a[:70], s.count(a))
    s = s.replace(a, b)
    open(p, "w", encoding="utf-8", newline="").write(s.replace("\n", "\r\n") if crlf else s)
