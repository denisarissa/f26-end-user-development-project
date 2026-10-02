#!/usr/bin/env python3
"""Self-check: python3 test_synth.py  (builds a synthetic mailbox in a temp dir, no mail.db)

The targets are the real mailbox's shape (./export.py --stats, 2026-10-02); the generator
is random, so each proportion gets ±8 points — enough slack for any seed, tight enough
that a broken stream table shows.
"""
import json
import pathlib
import sqlite3
import tempfile

import serve
import synth
from dump import INSERT_COLUMNS
from export import classify

N = 3900
TABS = {"updates": 55, "promotions": 15, "forums": 12, "social": 11, "primary": 7}
KEYWORDS = ["faktura", "fakturę", "faktury", "zamówienie", "zamówienia", "invoice", "order", "receipt",
            "paragon", "rezerwacja", "booking", "confirmation", "potwierdzenie", "newsletter", "unsubscribe",
            "wypisz", "webinar", "meeting", "spotkanie", "deadline", "exam", "egzamin", "wykład", "przelew",
            "transfer", "saldo", "balance"]


def rows(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    out = db.execute("SELECT * FROM messages ORDER BY gm_msgid").fetchall()
    db.close()
    return out


def share(rs, pred):
    return 100 * sum(1 for r in rs if pred(r)) / len(rs)


def test_schema_and_count(path, rs):
    db = sqlite3.connect(path)
    cols = [c[1] for c in db.execute("PRAGMA table_info(messages)")]
    db.close()
    assert cols == INSERT_COLUMNS + ["category"], cols
    assert len(rs) == N
    assert all(r[c] is not None for r in rs for c in cols if c != "list_id"), "every column is filled"
    assert all((r["list_id"] is not None) == bool(r["is_list"]) for r in rs)


def test_same_seed_same_rows(path, rs):
    with tempfile.TemporaryDirectory() as tmp:
        again, other = pathlib.Path(tmp, "a.db"), pathlib.Path(tmp, "b.db")
        synth.build(again, seed=7, n=N)
        synth.build(other, seed=8, n=N)
        assert [tuple(r) for r in rows(again)] == [tuple(r) for r in rs]
        assert [tuple(r) for r in rows(other)] != [tuple(r) for r in rs]


def test_json_columns_and_gmail_ids(path, rs):
    ids = {r["gm_msgid"] for r in rs}
    assert len(ids) == N
    for r in rs:
        labels, flags, to = json.loads(r["labels"]), json.loads(r["flags"]), json.loads(r["to_addrs"])
        assert isinstance(labels, list) and isinstance(flags, list) and isinstance(json.loads(r["cc_addrs"]), list)
        assert to and all(a["email"] for a in to)
        assert r["gm_msgid"].isdigit() and 16 <= len(r["gm_msgid"]) <= 19
        assert r["gm_thrid"] in ids, "a thread's id is its first message's id"
        assert r["date_header"].endswith("+0000") and r["body_truncated"] == 0
        assert ("\\Flagged" in flags) == ("\\Starred" in labels)
    # my replies sit in the thread they answer, after it, and the answered message says so
    first = {r["gm_thrid"]: r for r in sorted(rs, key=lambda r: r["received_ms"])[::-1]}
    sent = [r for r in rs if "\\Sent" in json.loads(r["labels"])]
    assert sent and all(r["from_email"] == "me@mailbox.example" for r in sent)
    assert all(r["gm_thrid"] != r["gm_msgid"] and r["received_ms"] > first[r["gm_thrid"]]["received_ms"]
               for r in sent)
    assert sum("\\Answered" in r["flags"] for r in rs) == len(sent)


def test_shape(path, rs):
    for tab, target in TABS.items():
        got = share(rs, lambda r: r["category"] == tab)
        assert abs(got - target) <= 8, (tab, got)
    for col, target in (("is_list", 53), ("is_auto", 61), ("has_attachment", 11)):
        got = share(rs, lambda r: r[col])
        assert abs(got - target) <= 8, (col, got)
    assert abs(share(rs, lambda r: "\\Seen" in r["flags"]) - 21) <= 8
    assert abs(share(rs, lambda r: "\\Important" in r["labels"]) - 28) <= 8
    assert all(r["has_attachment"] for r in rs if r["from_email"] == "faktury@fakturownia.example")
    lens = sorted(len(r["body"]) for r in rs)
    assert 1500 < lens[N // 2] < 4000, lens[N // 2]


def test_vocabulary(path, rs):
    text = "\n".join(f"{r['subject']}\n{r['body']}" for r in rs).lower()
    missing = [k for k in KEYWORDS if k not in text]
    assert not missing, missing
    for label in ("Faktury", "Uczelnia", "Projekt"):
        assert any(label in json.loads(r["labels"]) for r in rs), label


def test_padding_does_not_change_the_kind(path, rs):
    # a padding sentence that said "bank" or "sale" would turn every newsletter into one
    for lang, pool in synth.PAD.items():
        for sentence in pool:
            assert classify("", sentence, "", 0, 0) == "personal", sentence


def test_every_address_is_invented(path, rs):
    for r in rs:
        people = [r["from_email"]] + [a["email"] for col in ("to_addrs", "cc_addrs")
                                      for a in json.loads(r[col])]
        assert all(e.endswith(".example") for e in people), people


def test_serve_loads_it(path, rs):
    dump = serve.Dump(str(path))
    assert dump.me == "me@mailbox.example"
    assert "anna.kowalska@mailbox.example" in dump.mailbox.contacts
    got = dump.match({"from": "nordlys"}, [], 5)
    assert got["count"] > 0 and len(got["sample"]) == 5
    assert all("looksLikeReceipt" in m["flags"] for m in got["sample"]), got["sample"]
    assert got["flags"]["unreadFromHuman"] == 0          # a shop is not a human
    people = dump.match({"from": "anna.kowalska"}, [], 5)
    assert people["count"] and all("fromContact" in m["flags"] for m in people["sample"])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        db = pathlib.Path(tmp, "demo.db")
        synth.build(db, seed=7, n=N)
        built = rows(db)
        for name, fn in sorted(globals().items()):
            if name.startswith("test_"):
                fn(db, built)
    print("ok")
