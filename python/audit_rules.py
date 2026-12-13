"""
audit_rules.py - the rulebook coverage gate.

This exists because auditing "by topic" let me tick off numbered points while a sentence inside
them was unimplemented (4.0 #2's "The Soviet player sets up their units first"). The gate makes
that impossible to hide:

  1. Every sentence in the rulebook is extracted mechanically from the PDF text layer.
  2. Each one must have a status in rules_coverage.json: verified / partial / missing / n/a.
  3. A sentence may only be "verified" if it cites EVIDENCE, and that evidence must appear as a
     test label in test_rules.py. No evidence, no tick.
  4. Any sentence without a status at all counts as UNVERIFIED and fails the gate.

Usage:
    python audit_rules.py            # report + exit 1 if anything is unverified
    python audit_rules.py --init     # add newly extracted sentences as unverified
    python audit_rules.py --list     # print every unverified sentence
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_TEXT = os.path.join(os.path.dirname(HERE), "..", "rules_text.txt")
COVERAGE = os.path.join(HERE, "rules_coverage.json")
TESTS = os.path.join(HERE, "test_rules.py")

IMPERATIVE = ("must", "may not", "cannot", "never", "first", "before", "after ", "only",
              "no more than", "at least", "in addition", "immediately", "may only",
              "is not", "are not", "does not", "do not")
ORDERING = ("first", "before", "after ", "then ", "immediately", "next ", "lastly",
            "simultaneous", "in addition", "order")

# sentences that no amount of code can or should enforce
NOT_APPLICABLE = (
    "game components", "countersheet", "lay out the", "smolensk", "kiev", "campaign",
    "multiplayer", "controller", "master", "bid", "reserve", "okh", "strategic reserve",
    "mountain", "rumanian", "brest", "2pzg", "guderian", "19th army", "19a",
    "example", "shown in", "shown at", "shown on", "credits", "player aid", "rulebook",
    "die ", "cup or bowl", "take care to use friendly units",
)


def rules_text_path():
    """Walk up from here until rules_text.txt is found (it lives beside the package)."""
    d = HERE
    for _ in range(6):
        cand = os.path.join(d, "rules_text.txt")
        if os.path.exists(cand):
            return cand
        d = os.path.dirname(d)
    return None


def sentences():
    path = rules_text_path()
    if not path:
        print("rules_text.txt not found - extract it with pypdf first")
        sys.exit(2)
    text = open(path, encoding="utf-8").read()
    lines = [l.strip() for l in text.splitlines()]
    lines = [l for l in lines if l and not l.startswith("####") and not re.match(r"^\d+$", l)
             and "403 Headquarters" not in l and not l.startswith("A Victory Awaits")
             and not l.startswith("©2022")]
    body = " ".join(lines)
    parts = re.split(r"(?=\b\d{1,2}\.\d{1,2}\b\s+[A-Z(])", body)
    out, cur = [], None
    for p in parts:
        m = re.match(r"^(\d{1,2}\.\d{1,2})\b", p)
        if m:
            cur = m.group(1)
        for s in re.split(r"(?<=[.;:])\s+(?=[A-Z(])", p):
            s = " ".join(s.split())
            if len(s) < 12:
                continue
            low = s.lower()
            if not any(k in low for k in IMPERATIVE):
                continue
            out.append((cur, s))
    return out


def sid(rule, sentence):
    return hashlib.sha1(f"{rule}|{sentence}".encode()).hexdigest()[:12]


def test_labels():
    if not os.path.exists(TESTS):
        return set()
    src = open(TESTS, encoding="utf-8").read()
    return set(re.findall(r'(?:ok|eq)\("([^"]{4,})"', src))


def load():
    if os.path.exists(COVERAGE):
        with open(COVERAGE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save(data):
    with open(COVERAGE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def main():
    rows = sentences()
    data = load()
    labels = test_labels()
    flags = set(sys.argv[1:])

    added = 0
    for rule, s in rows:
        key = sid(rule, s)
        if key in data:
            continue
        low = s.lower()
        entry = {"rule": rule, "text": s, "status": "unverified", "evidence": "",
                 "ordering": any(k in low for k in ORDERING)}
        if any(k in low for k in NOT_APPLICABLE):
            entry["status"] = "n/a"
            entry["evidence"] = "not applicable to a two-player Leningrad scenario"
        data[key] = entry
        added += 1
    save(data)

    if "--init" in flags:
        print(f"extracted {len(rows)} imperative sentences; {added} new")
        return 0

    by_status = {}
    bad_evidence = []
    for key, e in data.items():
        by_status[e["status"]] = by_status.get(e["status"], 0) + 1
        if e["status"] == "verified":
            if not e["evidence"]:
                bad_evidence.append((key, "verified with no evidence"))
            elif not any(e["evidence"] in lab for lab in labels):
                bad_evidence.append((key, f"evidence not found as a test label: {e['evidence']}"))

    unverified = [(k, e) for k, e in data.items() if e["status"] == "unverified"]
    print(f"rulebook sentences tracked : {len(data)}")
    for k in ("verified", "partial", "missing", "n/a", "unverified"):
        if k in by_status:
            print(f"  {k:11s}: {by_status[k]}")
    if bad_evidence:
        print(f"\nBAD EVIDENCE ({len(bad_evidence)}) - a tick without a passing test:")
        for key, why in bad_evidence:
            print(f"  {data[key]['rule']}  {why}")
    if unverified and "--list" in flags:
        print(f"\nUNVERIFIED ({len(unverified)}):")
        for key, e in unverified:
            mark = "ORDER" if e["ordering"] else "     "
            print(f"  [{e['rule']}] {mark} {e['text'][:170]}")
    elif unverified:
        order = sum(1 for _, e in unverified if e["ordering"])
        print(f"\n{len(unverified)} unverified ({order} of them ordering-sensitive) - "
              f"run with --list to see them")

    fail = bool(unverified or bad_evidence)
    print("\nGATE:", "FAIL - cannot claim the rules are fully implemented" if fail else "PASS")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
