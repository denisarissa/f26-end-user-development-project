#!/usr/bin/env python3
"""Self-check: python3 test_mailbox.py  (no network, no mailbox, no framework)"""
import json

from dump import AUTO_SENDER, INSERT_COLUMNS, SCHEMA, decode_header, detag, load_env, parse_labels, row as build_row
from export import Pseudonymiser, classify, facts_from, category, location, to_message


def test_load_env_reads_the_file_but_never_beats_a_real_variable():
    import os, pathlib, tempfile, dump
    with tempfile.TemporaryDirectory() as d:
        env = pathlib.Path(d, ".env")
        env.write_text('# komentarz\n\nGMAIL_ADDRESS="ja@gmail.com"\n'
                       "export GMAIL_APP_PASSWORD='abcd efgh'\nBROKEN_LINE\n")
        here = dump.__file__
        dump.__file__ = str(pathlib.Path(d, "dump.py"))          # look in the temp dir
        try:
            os.environ.pop("GMAIL_ADDRESS", None)
            os.environ["GMAIL_APP_PASSWORD"] = "from-the-shell"
            load_env()
            assert os.environ["GMAIL_ADDRESS"] == "ja@gmail.com"  # quotes stripped
            assert os.environ["GMAIL_APP_PASSWORD"] == "from-the-shell", \
                "an exported variable must win over the file"
        finally:
            dump.__file__ = here
            os.environ.pop("GMAIL_ADDRESS", None)
            os.environ.pop("GMAIL_APP_PASSWORD", None)


def test_insert_matches_what_row_returns():
    """The bug this guards: a column added to SCHEMA but not to row()."""
    import sqlite3
    raw = (b"From: Anna Kowalska <anna@wp.pl>\r\nTo: ja@gmail.com\r\n"
           b"Subject: Test\r\nDate: Mon, 1 Sep 2026 10:00:00 +0200\r\n"
           b"Content-Type: text/plain; charset=utf-8\r\n\r\nTre\xc5\x9b\xc4\x87\r\n")
    attrs = {"uid": b"1", "msgid": b"11", "thrid": b"22", "size": b"100",
             "internaldate": b"01-Sep-2026 10:00:00 +0200",
             "labels": rb"\\Inbox", "flags": rb"\\Seen"}
    values = build_row(attrs, raw, keep_body=True)
    assert len(values) == len(INSERT_COLUMNS), (
        f"row() returns {len(values)} values but INSERT names {len(INSERT_COLUMNS)} columns")

    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    db.execute(f"INSERT INTO messages ({','.join(INSERT_COLUMNS)}) "
               f"VALUES ({','.join('?' * len(INSERT_COLUMNS))})", values)
    got = db.execute("SELECT subject, from_email, body FROM messages").fetchone()
    assert got[0] == "Test" and got[1] == "anna@wp.pl", got
    assert "Treść" in got[2], got[2]          # utf-8 body survives the round trip


def test_mislabelled_polish_header_decodes_instead_of_becoming_mojibake():
    # the sender says utf-8 but sends ISO-8859-2 bytes (0xF3 = ó); seen on 8 real messages
    assert decode_header("=?utf-8?Q?Zam=F3wienia_Guitar_Center?=") == "Zamówienia Guitar Center"
    assert decode_header("=?iso-8859-2?Q?Zam=F3wienia?=") == "Zamówienia"       # honest charset still fine
    assert decode_header("=?utf-8?B?WmFtw7N3aWVuaWE=?=") == "Zamówienia"        # genuine utf-8 untouched
    assert decode_header("=?x-unknown?Q?Zam=F3wienia?=") == "Zamówienia"        # unknown charset → fallback


def test_labels_survive_spaces_and_quotes():
    got = parse_labels(r'\Inbox "Faktury 2026" \Starred "Praca\\Uczelnia" CATEGORY_PROMOTIONS')
    assert got == ["\\Inbox", "Faktury 2026", "\\Starred", "Praca\\Uczelnia",
                   "CATEGORY_PROMOTIONS"], got


def test_html_without_a_plain_part_becomes_text():
    out = detag("<style>p{color:red}</style><p>Do zapłaty: 249,00 zł</p><p>Dziękujemy</p>")
    assert "color:red" not in out          # style contents must not leak in
    assert "Do zapłaty: 249,00 zł" in out
    assert "Dziękujemy" in out


def test_auto_senders():
    assert AUTO_SENDER.search("no-reply@allegro.pl")
    assert AUTO_SENDER.search("noreply@sdu.dk")
    assert not AUTO_SENDER.search("anna.kowalska@gmail.com")


def test_facts_from_a_polish_receipt():
    f = facts_from("Zamówienie 8812-441\nDo zapłaty: 249,00 zł\n"
                   "Dostawa 18.09.2026\nNumer przesyłki 00159012345678")
    assert f["amount"] == "249,00", f
    assert f["currency"] == "PLN", f
    assert f["orderNumber"] == "8812-441", f
    assert f["trackingNumber"] == "00159012345678", f


def test_classify():
    assert classify("Potwierdzenie zamówienia 12", "", "s@x.pl", 0, 0) == "receipt"
    assert classify("Wykład SM-3 odwołany", "", "d@sdu.dk", 0, 0) == "work"
    assert classify("Cześć, jak leci?", "", "a@b.pl", 0, 0) == "personal"
    assert classify("[lista] dyskusja", "", "l@x.pl", 1, 0) == "list"


def test_category_and_location():
    assert category(["\\Inbox", "CATEGORY_PROMOTIONS"]) == "promotions"
    assert category(["\\Inbox"]) == "primary"
    assert location(["\\Inbox"], []) == "inbox"
    assert location(["Faktury"], []) == "archive"      # no \Inbox means archived
    assert location(["\\Trash"], []) == "trash"


def test_pseudonyms_are_stable_and_distinct():
    ps = Pseudonymiser("ja@gmail.com", "salt")
    a1 = ps.address("anna.kowalska@wp.pl", "Anna Kowalska")
    a2 = ps.address("anna.kowalska@wp.pl", "Anna Kowalska")
    b = ps.address("piotr@wp.pl", "Piotr Nowak")
    assert a1 == a2, "the same person must map to the same fake every time"
    assert a1["email"] != b["email"]
    assert ps.address("ja@gmail.com")["email"] == "ja@example.com"
    # a role address stays a role address rather than becoming a person
    assert ps.address("no-reply@allegro.pl")["email"].startswith("no-reply@")


def row(**over):
    base = dict(
        gm_msgid="1", gm_thrid="9", uid=1, received_ms=1_758_000_000_000, date_header="",
        from_name="Anna Kowalska", from_email="anna.kowalska@wp.pl",
        to_addrs=json.dumps([{"name": "Ja", "email": "ja@gmail.com"}]), cc_addrs="[]",
        subject="Faktura od Anna Kowalska", body="Anna Kowalska\nanna.kowalska@wp.pl\n"
        "tel. 501 234 567\nDo zapłaty: 249,00 zł\nZamówienie 8812-441",
        body_truncated=0, labels=json.dumps(["\\Inbox", "Faktury", "CATEGORY_PROMOTIONS"]),
        flags=json.dumps(["\\Seen"]), is_list=0, list_id=None, is_auto=0,
        has_attachment=1, size=100)
    base.update(over)
    return base


def test_pseudonymised_export_leaks_nothing():
    ps = Pseudonymiser("ja@gmail.com", "salt")
    m = to_message(row(), ps, "ja@gmail.com", anonymise=True)
    blob = json.dumps(m, ensure_ascii=False)
    for secret in ("anna.kowalska@wp.pl", "Anna Kowalska", "Kowalska", "501 234 567"):
        assert secret not in blob, f"{secret!r} leaked into the export:\n{blob}"
    # the facts extraction depends on these, so they must NOT be scrubbed
    assert m["facts"]["amount"] == "249,00", m.get("facts")
    assert m["facts"]["orderNumber"] == "8812-441", m.get("facts")
    assert m["labels"] == ["Faktury"]       # system labels and the category are dropped
    assert m["category"] == "promotions" and m["read"] and m["hasAttachment"]


def test_raw_export_keeps_the_real_thing():
    ps = Pseudonymiser("ja@gmail.com", "salt")
    m = to_message(row(), ps, "ja@gmail.com", anonymise=False)
    assert m["from"]["email"] == "anna.kowalska@wp.pl"


def test_is_from_me():
    ps = Pseudonymiser("ja@gmail.com", "salt")
    m = to_message(row(from_email="ja@gmail.com"), ps, "ja@gmail.com", anonymise=True)
    assert m["isFromMe"] and m["from"]["email"] == "ja@example.com"


def test_a_batch_that_kills_the_connection_is_retried_one_message_at_a_time():
    import imaplib
    from dump import fetch_batches

    class Fake:
        def __init__(self): self.calls = []
        def uid(self, cmd, chunk, items):
            uids = chunk.split(",")
            self.calls.append(uids)
            if "7" in uids:                                    # the message Gmail garbles
                raise imaplib.IMAP4.abort("unexpected response")
            return "OK", [(f"UID {u}".encode(), b"raw") for u in uids]

    conns = [Fake()]
    reconnect = lambda: conns.append(Fake()) or conns[-1]
    got = list(fetch_batches(conns[0], [str(u).encode() for u in range(1, 11)], "(UID)", reconnect))
    fetched = [item[0] for _, _, resp in got for item in resp]
    assert fetched == [f"UID {u}".encode() for u in range(1, 11) if u != 7], fetched
    assert len(conns) == 3, "one reconnect for the batch, one for the culprit on its own"
    assert got[-1][0] is conns[-1], "the loop hands back the live connection"
    assert sum(len(g) for _, g, _ in got) == 10, "every uid is accounted for, skipped or not"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
