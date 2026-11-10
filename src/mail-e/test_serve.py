#!/usr/bin/env python3
"""Self-check: python3 test_serve.py  (builds its own 7-message database, no mail.db)

The fixture is deliberately small and stated in full below, so every count asserted here
can be checked by eye against it.
"""
import contextlib
import datetime as dt
import http.client
import io
import json
import tempfile
import threading
import sqlite3
import urllib.error
import urllib.request
import pathlib
import re

import rules
import serve
from dump import SCHEMA

COLUMNS = ["gm_msgid", "gm_thrid", "uid", "received_ms", "date_header", "from_name",
           "from_email", "to_addrs", "cc_addrs", "subject", "body", "body_truncated",
           "labels", "flags", "is_list", "list_id", "is_auto", "has_attachment", "size",
           "category"]

ME = "ja@gmail.com"
T0 = 1_758_000_000_000
DB = ""                                     # set by __main__, for the extra Dumps below

# Seven filters over the six live messages, hand-counted:
#   1 Sklepy      from:(a OR b) — Gmail's own notation, in the From box     = 2
#                                              → #4 zalando, #6 allegro
#   2 (trash)     newsletter -exam            → nothing                     = 0
#   3 (no criteria at all, so every message)                                = 6
#   4 Faktury     has:attachment + category: inside the query → #4          = 1
#   5 (forward)   from: anna                  → #2, #3                      = 2
#   6 (trash)     larger:10M — nothing of it translates, so the scope is unknown, not
#                 "everything": no count, and it never collides              = None
#   7 (trash)     from: allegro.pl            → #6                          = 1
#                 — the one that contradicts others: it trashes what 1 labels Sklepy and
#                 what 3 marks read
FILTERS = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns='http://www.w3.org/2005/Atom' xmlns:apps='http://schemas.google.com/apps/2006'>
  <entry><id>tag:mail.google.com,2008:filter:1</id>
    <apps:property name='from' value='from:(allegro.pl OR zalando.pl)'/>
    <apps:property name='label' value='Sklepy'/>
    <apps:property name='shouldArchive' value='true'/></entry>
  <entry><id>tag:mail.google.com,2008:filter:2</id>
    <apps:property name='hasTheWord' value='newsletter -exam'/>
    <apps:property name='excludeChats' value='true'/>
    <apps:property name='shouldTrash' value='true'/></entry>
  <entry><id>tag:mail.google.com,2008:filter:3</id>
    <apps:property name='shouldMarkAsRead' value='true'/></entry>
  <entry><id>tag:mail.google.com,2008:filter:4</id>
    <apps:property name='hasTheWord' value='has:attachment category:promotions faktura'/>
    <apps:property name='label' value='Faktury'/></entry>
  <entry><id>tag:mail.google.com,2008:filter:5</id>
    <apps:property name='forwardTo' value='backup@example.com'/>
    <apps:property name='from' value='anna@wp.pl'/></entry>
  <entry><id>tag:mail.google.com,2008:filter:6</id>
    <apps:property name='hasTheWord' value='larger:10M'/>
    <apps:property name='shouldTrash' value='true'/></entry>
  <entry><id>tag:mail.google.com,2008:filter:7</id>
    <apps:property name='from' value='allegro.pl'/>
    <apps:property name='shouldTrash' value='true'/></entry>
</feed>
"""


def msg(msgid, thrid, at, frm, name, to, subject, body, labels, flags, **over):
    row = dict.fromkeys(COLUMNS)
    row.update(gm_msgid=msgid, gm_thrid=thrid, uid=int(msgid), received_ms=at,
               date_header="", from_name=name, from_email=frm,
               to_addrs=json.dumps([{"name": "", "email": e} for e in to]), cc_addrs="[]",
               subject=subject, body=body, body_truncated=0,
               labels=json.dumps(labels), flags=json.dumps(flags),
               is_list=0, list_id=None, is_auto=0, has_attachment=0, size=len(body))
    row.update(over)
    return [row[c] for c in COLUMNS]


# 1..6 are live, 7 is in the trash. anna is a contact because #1 is addressed to her.
# `size` is RFC822.SIZE in bytes, one distinct round number each, so every size assertion
# below can be checked by eye: 1 K, 2 K, 3 K, 2 M, 5 K, 10 M, 40 M.
ROWS = [
    msg("2", "100", T0 + 1_000, "anna@wp.pl", "Anna Kowalska", [ME],
        "Spotkanie w czwartek", "Hej, dasz rade w czwartek?", ["\\Inbox"], ["\\Seen"],
        size=1_000),
    msg("1", "100", T0 + 2_000, ME, "Ja", ["anna@wp.pl"],
        "Re: Spotkanie w czwartek", "Jasne, do zobaczenia.", ["\\Sent"], ["\\Seen"],
        size=2_000),
    msg("3", "300", T0 + 3_000, "anna@wp.pl", "Anna Kowalska", [ME],
        "Pytanie", "Masz chwile?", ["\\Inbox"], [],                      # unread, personal
        size=3_000),
    msg("4", "400", T0 + 4_000, "sklep@zalando.pl", "Zalando", [ME],
        "Faktura VAT 2026/09", "W zalaczniku dokument.",
        ["\\Inbox", "CATEGORY_PROMOTIONS", "Faktury"], ["\\Seen"],
        has_attachment=1, category="promotions", size=2_000_000),
    msg("5", "500", T0 + 5_000, "list@python.org", "Python List", ["list@python.org"],
        "[python] Dyskusja o typach", "Watek dyskusji.", ["\\Inbox"], ["\\Seen"],
        is_list=1, is_auto=1, size=5_000),
    msg("6", "600", T0 + 6_000, "sklep@allegro.pl", "Allegro", [ME],
        "Twoje zamówienie 8812", "Zamówienie 8812 zostalo nadane.",
        ["\\Inbox", "CATEGORY_UPDATES"], ["\\Seen"], category="updates", size=10_000_000),
    msg("7", "700", T0 + 7_000, "noreply@mojbank.pl", "Bank", [ME],
        "Potwierdzenie przelewu", "Przelew wykonany.", ["\\Trash"], ["\\Seen"], is_auto=1,
        size=40_000_000),
]
LIVE = 6


def build(path):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.executemany(f"INSERT INTO messages ({','.join(COLUMNS)}) "
                   f"VALUES ({','.join('?' * len(COLUMNS))})", ROWS)
    db.commit()
    db.close()


def call(port, path, payload=None, method=None, raw=None):
    """(status, headers, parsed body) — an HTTP error is a result here, not an exception."""
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            body = res.read()
            return res.status, res.headers, json.loads(body) if body else None
    except urllib.error.HTTPError as err:
        body = err.read()
        return err.code, err.headers, json.loads(body) if body else None


def match(port, m=None, exceptions=None, sample=50, expand=None, expect=None, actions=None):
    body = {"match": m or {}, "exceptions": exceptions or [], "sample": sample}
    if expand is not None:
        body["collisionSample"] = expand
    if expect is not None:
        body["expect"] = expect
    if actions is not None:
        body["actions"] = actions
    status, _, data = call(port, "/match", body)
    assert status == 200, (status, data)
    return data


# --------------------------------------------------------------------------- tests

def test_stats(port):
    status, _, s = call(port, "/stats")
    assert status == 200
    assert s["total"] == LIVE, s                       # the trashed message is not counted
    assert s["me"] == ME, s
    assert s["contacts"] == 1, s                       # anna, from the To: of my own mail
    assert s["labels"] == ["Faktury"], s               # \Inbox and CATEGORY_* are not labels
    assert s["categories"] == {"primary": 4, "promotions": 1, "social": 0,
                               "updates": 1, "forums": 0}, s
    oldest = dt.datetime.fromtimestamp((T0 + 1_000) / 1000, dt.UTC).strftime("%Y-%m-%d")
    assert s["from"] == oldest and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s["to"]), s
    assert isinstance(s["loadedMs"], int), s


def test_cors_preflight(port):
    status, headers, _ = call(port, "/match", method="OPTIONS")
    assert status == 204, status
    assert headers["Access-Control-Allow-Origin"] == "*"
    assert "POST" in headers["Access-Control-Allow-Methods"]
    assert "Content-Type" in headers["Access-Control-Allow-Headers"]


def test_empty_form_matches_everything(port):
    d = match(port)
    assert d["count"] == d["total"] == LIVE, d
    assert d["funnel"] == [], d                        # nothing has narrowed anything yet
    assert len(d["sample"]) == LIVE, d


def test_from_criterion(port):
    d = match(port, {"from": "anna"})
    assert d["count"] == 2, d
    assert d["funnel"] == [{"field": "from", "count": 2}], d
    assert d["bySender"] == [{"email": "anna@wp.pl", "name": "Anna Kowalska", "count": 2, "conversations": 2}], d
    assert d["conversations"] == 2, d                      # #2 in thread 100, #3 in 300
    newest = d["sample"][0]
    assert newest["subject"] == "Pytanie", d["sample"]  # newest first
    assert set(newest) == {"id", "threadId", "from", "subject", "receivedAt", "category",
                           "read", "starred", "hasAttachment", "inbox", "important", "labels",
                           "isList", "isAutoGenerated", "kind", "flags"}, newest
    assert newest["from"] == {"name": "Anna Kowalska", "email": "anna@wp.pl"}, newest
    assert newest["kind"] == "personal" and newest["read"] is False, newest


def test_funnel_keeps_the_order_the_client_sent(port):
    d = match(port, {"category": "promotions", "hasWords": "faktura"})
    assert [f["field"] for f in d["funnel"]] == ["category", "hasWords"], d["funnel"]
    assert [f["count"] for f in d["funnel"]] == [1, 1], d["funnel"]
    assert d["count"] == 1 and d["byCategory"]["promotions"] == 1, d
    # the other way round narrows in the other order, and ends at the same number
    d2 = match(port, {"hasWords": "faktura", "category": "promotions"})
    assert [f["field"] for f in d2["funnel"]] == ["hasWords", "category"], d2["funnel"]
    assert d2["count"] == d["count"], (d, d2)


def test_size_criterion(port):
    """#4 is 2 M and #6 is 10 M; the rest are a few kilobytes, #7 is in the trash."""
    d = match(port, {"size": {"op": "larger", "bytes": 1_000_000}})
    assert [m["id"] for m in d["sample"]] == ["6", "4"], d["sample"]
    assert d["funnel"] == [{"field": "size", "count": 2}], d["funnel"]
    small = match(port, {"size": {"op": "smaller", "bytes": 3_000}})
    assert [m["id"] for m in small["sample"]] == ["1", "2"], small["sample"]
    # strict on both sides, like Gmail's own larger: / smaller:
    assert match(port, {"size": {"op": "larger", "bytes": 10_000_000}})["count"] == 0
    assert match(port, {"size": {"op": "smaller", "bytes": 1_000}})["count"] == 0
    # and the trashed 40 M message is out of the baseline, size or no size
    assert match(port, {"size": {"op": "larger", "bytes": 20_000_000}})["count"] == 0


def test_size_sits_in_gmails_position_in_the_funnel(port):
    """The panel sends the seven Gmail fields in the dialog's order; the funnel keeps it."""
    d = match(port, {"from": "zalando", "subject": "faktura",
                     "size": {"op": "larger", "bytes": 1_000_000}, "hasAttachment": True})
    assert [f["field"] for f in d["funnel"]] == ["from", "subject", "size",
                                                 "hasAttachment"], d["funnel"]
    assert [f["count"] for f in d["funnel"]] == [1, 1, 1, 1], d["funnel"]


def test_a_garbage_size_is_dropped_like_a_blank_box(port):
    for spec in ("5MB", 5, [], {}, {"op": "larger"}, {"bytes": 1000},
                 {"op": "bigger", "bytes": 1000}, {"op": "larger", "bytes": "1000"},
                 {"op": "larger", "bytes": True}, {"op": "larger", "bytes": -1000},
                 {"op": "larger", "bytes": None}):
        d = match(port, {"size": spec})
        assert d["funnel"] == [], (spec, d["funnel"])
        assert d["count"] == LIVE, (spec, d["count"])
    # a float is truncated rather than refused — the panel only ever sends integers
    assert match(port, {"size": {"op": "larger", "bytes": 1_000_000.9}})["count"] == 2


def test_a_nonfinite_size_never_drops_the_connection(port):
    """json.loads accepts Infinity / NaN / 1e400; int() of those raises, not 500s."""
    for body in (b'{"match": {"size": {"op": "larger", "bytes": 1e400}}}',
                 b'{"match": {"size": {"op": "smaller", "bytes": NaN}}}',
                 b'{"match": {"size": {"op": "larger", "bytes": -Infinity}}}'):
        status, _, d = call(port, "/match", raw=body)
        assert status == 200, (body, status)
        assert d["funnel"] == [] and d["count"] == LIVE, (body, d)


def test_flag_counts(port):
    d = match(port, {"from": "anna"})
    assert d["flags"]["fromContact"] == 2, d["flags"]
    assert d["flags"]["unreadFromHuman"] == 1, d["flags"]   # only "Pytanie" is unread
    assert d["flags"]["unread"] == 1 and d["flags"]["starred"] == 0, d["flags"]
    assert d["sample"][0]["flags"] == ["fromContact", "unreadFromHuman"], d["sample"][0]

    r = match(port, {"subject": "faktura"})
    assert r["count"] == 1 and r["flags"]["looksLikeReceipt"] == 1, r["flags"]

    lst = match(port, {"from": "python.org"})
    assert lst["flags"]["list"] == 1 and lst["flags"]["autoGenerated"] == 1, lst["flags"]


def test_diacritics_count_like_gmail(port):
    """Gmail is case-insensitive but keeps diacritics: `wisniewska` finds no Wiśniewska."""
    for query in ("zamówienie", "ZAMÓWIENIE"):
        d = match(port, {"hasWords": query})
        assert d["count"] == 1 and d["sample"][0]["id"] == "6", (query, d["count"])
    assert match(port, {"hasWords": "zamowienie"})["count"] == 0


def test_exceptions_exclude(port):
    assert match(port, {"from": "anna"}, [{"kind": "unread"}])["count"] == 1
    assert match(port, {"from": "anna"}, [{"kind": "fromContact"}])["count"] == 0
    assert match(port, {}, [{"kind": "hasLabel", "label": "Faktury"}])["count"] == LIVE - 1


def test_sample_is_capped(port):
    assert len(match(port, sample=2)["sample"]) == 2
    assert match(port, sample=0)["sample"] == []
    assert len(match(port, sample=9999)["sample"]) == LIVE      # cap is 200, we only have 6


def test_bad_input_never_crashes(port):
    status, _, d = call(port, "/match", raw=b"{not json")
    assert status == 400 and "error" in d, (status, d)
    status, _, d = call(port, "/match", payload=[1, 2, 3])
    assert status == 400 and "error" in d, (status, d)
    # a weird but well-formed request is answered, not refused
    d = match(port, {"from": 42, "nonsense": "x", "subject": "   "})
    assert [f["field"] for f in d["funnel"]] == ["from"], d["funnel"]   # blank ones dropped
    assert d["count"] == 0, d
    assert match(port, {}, ["not a dict", {"kind": "unknownKind"}])["count"] == LIVE


def test_weird_json_numbers_never_drop_the_connection(port):
    """json.loads accepts Infinity / NaN / 1e400; int() of the first two overflows."""
    for body in (b'{"sample": Infinity}', b'{"sample": -Infinity}', b'{"sample": NaN}',
                 b'{"sample": 1e400}', b'{"sample": "fifty"}'):
        status, _, d = call(port, "/match", raw=body)
        assert status == 200, (body, status)
        assert len(d["sample"]) == LIVE, (body, d["sample"])   # fell back to the default


def test_absurd_nesting_is_answered_not_dropped(port):
    """matcher promises the parser never throws; the server has to stay on the socket."""
    d = match(port, {"hasWords": "(" * 500 + "faktura" + ")" * 500})
    assert d["count"] == LIVE, d               # every term was dropped, so nothing narrows
    assert match(port, {"hasWords": "faktura"})["count"] == 1   # and the next query is fine


def test_bad_framing_is_a_400_not_a_dropped_socket(port):
    for headers in ({"Content-Length": "abc"}, {"Content-Length": "-5"},
                    {"Transfer-Encoding": "chunked"}):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.putrequest("POST", "/match", skip_accept_encoding=True)
        for k, v in headers.items():
            conn.putheader(k, v)
        conn.endheaders()
        res = conn.getresponse()
        assert res.status == 400, (headers, res.status)
        assert json.loads(res.read())["error"], headers
        conn.close()


def test_other_verbs_answer_json_with_the_cors_headers(port):
    status, headers, d = call(port, "/match", payload={}, method="PUT")
    assert status == 405 and "error" in d, (status, d)
    assert headers["Access-Control-Allow-Origin"] == "*", dict(headers)


def test_unknown_paths(port):
    assert call(port, "/nope")[0] == 404
    assert call(port, "/nope", payload={})[0] == 404


# ------------------------------------------------------------- rules and collisions

def test_stats_lists_the_rules(port):
    _, _, s = call(port, "/stats")
    assert s["filtersFile"].endswith("filters.xml"), s["filtersFile"]
    rules = s["rules"]
    assert [r["id"] for r in rules] == ["1", "2", "3", "4", "5", "6", "7"], rules
    assert [r["name"] for r in rules] == ["Sklepy", 'has:"newsletter -exam"', "filter #3",
                                          "Faktury", "from:anna@wp.pl", "has:larger:10M",
                                          "from:allegro.pl"], rules
    assert [r["total"] for r in rules] == [2, 0, 6, 1, 2, None, 1], rules
    assert rules[0]["match"] == {"from": "from:(allegro.pl OR zalando.pl)"}, rules[0]
    assert rules[0]["actions"] == ["label:Sklepy", "archive"] and rules[0]["hides"], rules[0]
    assert rules[1]["destructive"] and rules[1]["unsupported"] == ["excludeChats"], rules[1]
    assert rules[2]["match"] == {} and rules[2]["actions"] == ["markRead"], rules[2]
    assert rules[3]["match"] == {"hasAttachment": True, "category": "promotions",
                                 "hasWords": "faktura"}, rules[3]     # operators, not words
    assert rules[4]["outward"] and rules[4]["actions"] == ["forward:backup@example.com"]
    assert set(rules[0]) == {"id", "name", "match", "actions", "total", "destructive",
                             "hides", "outward", "unsupported", "scopeLost",
                             "notes"}, rules[0]
    assert [r["scopeLost"] for r in rules] == [False] * 5 + [True, False], rules
    assert rules[5]["match"] == {} and rules[5]["unsupported"] == ["larger:10M"], rules[5]


def test_collisions_over_the_whole_mailbox(port):
    d = match(port)
    assert d["rulesLoaded"] == 7, d["rulesLoaded"]
    assert [(c["name"], c["overlap"], c["share"]) for c in d["collisions"]] == [
        ("filter #3", 6, 1.0),                 # by overlap, then by name
        ("Sklepy", 2, 0.333),
        ("from:anna@wp.pl", 2, 0.333),
        ("Faktury", 1, 0.167),
        ("from:allegro.pl", 1, 0.167)], d["collisions"]
    assert all(c["ruleTotal"] >= c["overlap"] for c in d["collisions"]), d["collisions"]
    assert set(d["collisions"][0]) == {"id", "name", "actions", "overlap", "ruleTotal",
                                       "share", "destructive", "hides", "outward", "conflict"}
    assert all(c["conflict"] is None for c in d["collisions"]), "no actions sent, no verdict"
    assert "collisionMessages" not in d, d.keys()


def test_a_rule_with_no_translated_scope_never_collides(port):
    """Rule 6 is `larger:10M`: an empty match means "unknown", not "every message".

    Counted the old way it collided with 100 % of every form, in red, as a trash rule.
    """
    for form in ({}, {"from": "anna"}, {"subject": "faktura"}):
        assert not any(c["id"] == "6" for c in match(port, form)["collisions"]), form
    assert match(port, expand="6")["collisionMessages"] == []


def test_collisions_narrow_with_the_form(port):
    d = match(port, {"from": "anna"})
    assert d["count"] == 2, d["count"]
    assert [(c["id"], c["overlap"], c["share"]) for c in d["collisions"]] == [
        ("3", 2, 1.0), ("5", 2, 1.0)], d["collisions"]                # every one of them
    d = match(port, {"subject": "faktura"})
    assert [(c["name"], c["overlap"]) for c in d["collisions"]] == [
        ("Faktury", 1), ("Sklepy", 1), ("filter #3", 1)], d["collisions"]
    assert match(port, {"from": "nobody@nowhere"})["collisions"] == []


def test_collision_sample(port):
    d = match(port, {"from": "anna"}, expand="5")
    assert [m["id"] for m in d["collisionMessages"]] == ["3", "2"], d["collisionMessages"]
    assert set(d["collisionMessages"][0]) == set(d["sample"][0]), d["collisionMessages"][0]
    assert d["collisionMessages"][0]["subject"] == "Pytanie"          # newest first
    assert match(port, {"from": "anna"}, expand="1")["collisionMessages"] == []
    assert match(port, {}, expand="nonsense")["collisionMessages"] == []
    assert match(port, {}, expand={"not": "a string"})["collisionMessages"] == []


def test_missing_or_broken_filters_still_load(port):
    """No export is the normal state on a fresh clone, and must not be an error."""
    with contextlib.redirect_stderr(io.StringIO()) as err:
        assert serve.Dump(DB, str(pathlib.Path(DB).with_name("nope.xml"))).rules == []
    assert "filters:" in err.getvalue(), err.getvalue()

    broken = pathlib.Path(DB).with_name("broken.xml")
    broken.write_text("<feed><entry><apps:property name='from'", encoding="utf-8")
    with contextlib.redirect_stderr(io.StringIO()) as err:
        dump = serve.Dump(DB, str(broken))
    assert dump.rules == [] and dump.stats()["rules"] == [], dump.rules
    assert dump.stats()["filtersFile"] == str(broken)
    assert dump.match({}, [], 0)["collisions"] == [], "no rules, no collisions"
    assert "filters:" in err.getvalue(), err.getvalue()
    assert serve.Dump(DB).stats()["filtersFile"] is None


def test_conflict_with_the_actions_being_written(port):
    """from:anna is caught by 3 (mark read) and 5 (forward); a trash filter contradicts both."""
    d = match(port, {"from": "anna"}, actions=["trash"])
    assert [(c["id"], c["conflict"]) for c in d["collisions"]] == [
        ("3", "one trashes what the other marks read"),
        ("5", "one trashes what the other forwards to backup@example.com")], d["collisions"]
    d = match(port, {"from": "anna"}, actions=["label:Znajomi"])
    assert [c["conflict"] for c in d["collisions"]] == [None, None], d["collisions"]


def test_existing_filters_clash_among_themselves(port):
    """Pairs of translated rules sharing mail (6 is scope-lost, 2 catches nothing):
    1·3 = {4, 6}, 1·4 = {4}, 1·7 = {6}, 3·4 = {4}, 3·5 = {2, 3}, 3·7 = {6}.
    Only 7 (trash) contradicts anything, so its two pairs come first."""
    _, _, s = call(port, "/stats")
    assert [(c["a"], c["b"], c["overlap"], c["conflict"]) for c in s["ruleClashes"]] == [
        ("1", "7", 1, "one trashes what the other labels Sklepy"),
        ("3", "7", 1, "one trashes what the other marks read"),
        ("1", "3", 2, None), ("3", "5", 2, None),
        ("1", "4", 1, None), ("3", "4", 1, None)], s["ruleClashes"]
    assert s["newest"] == T0 + 6_000, s["newest"]          # #6; the trashed #7 is not live


# ------------------------------------------------------------- testing & verification

def test_the_verification_fields_on_an_empty_form(port):
    d = match(port)
    assert d["filterCount"] is None and d["nearMiss"] == [] and d["nearMissSample"] == [], d
    assert d["rate"] == {"perWeek": 0.5, "weeks": 13,               # 6 in 13 weeks → 0.46
                         "firstAt": T0 + 1_000, "lastAt": T0 + 6_000}, d["rate"]
    # threads 100 (#2, #1), 300, 400, 500, 600 — every message of each is caught
    assert d["threads"] == {"touched": 5, "split": 0}, d["threads"]
    assert d["bodyOnly"] is None and d["suggest"] == {} and d["forms"] == [], d
    # anna@wp.pl, ja@gmail.com, sklep@zalando.pl, list@python.org, sklep@allegro.pl
    assert d["senderCount"] == {"addresses": 5, "domains": 5}, d["senderCount"]
    assert d["expect"] == [], d["expect"]


def test_from_anna_splits_the_thread_it_shares_with_my_reply(port):
    d = match(port, {"from": "anna"})                          # #2 and #3
    assert d["threads"] == {"touched": 2, "split": 1}, d["threads"]   # 100 also holds #1
    assert d["rate"] == {"perWeek": 0.2, "weeks": 13,
                         "firstAt": T0 + 1_000, "lastAt": T0 + 3_000}, d["rate"]
    assert d["senderCount"] == {"addresses": 1, "domains": 1}, d["senderCount"]
    # one criterion: its near misses are everything else that is live — in conversations,
    # everything live without it: threads 100, 300, 400, 500, 600
    assert d["nearMiss"] == [{"field": "from", "count": 4, "conversations": 5}], d["nearMiss"]
    assert [m["id"] for m in d["nearMissSample"]] == ["6", "5", "4", "1"], d["nearMissSample"]
    assert match(port, {"from": "sklep"})["senderCount"] == {"addresses": 2, "domains": 2}
    assert match(port, {"from": "nobody"})["rate"] == {"perWeek": None, "weeks": 13,
                                                      "firstAt": None, "lastAt": None}


def test_near_misses_fail_exactly_one_criterion(port):
    """from:anna → #2, #3; czwartek → #2, #1. Hit: #2. #1 fails only From, #3 only the words."""
    d = match(port, {"from": "anna", "hasWords": "czwartek"})
    assert d["count"] == 1 and [f["count"] for f in d["funnel"]] == [2, 1], d["funnel"]
    # conversations: without From, czwartek is #2 and #1, both in thread 100; without the
    # words, from:anna is #2 and #3 in two threads
    assert d["nearMiss"] == [{"field": "from", "count": 1, "conversations": 1},
                             {"field": "hasWords", "count": 1, "conversations": 2}], d["nearMiss"]
    assert [(m["id"], m["failed"]) for m in d["nearMissSample"]] == [
        ("3", "hasWords"), ("1", "from")], d["nearMissSample"]           # newest first
    assert set(d["nearMissSample"][0]) == set(d["sample"][0]) | {"failed"}


def test_search_only_options_are_counted_as_a_filter_too(port):
    """#1 is \\Sent, the other five are \\Inbox; every message arrived on T0's day."""
    d = match(port, {"searchIn": "inbox"})
    assert d["count"] == 5 and d["filterCount"] == LIVE, d
    assert match(port, {"searchIn": "sent"})["count"] == 1
    assert match(port, {"searchIn": "all"})["funnel"] == []              # not a criterion
    d = match(port, {"from": "anna", "searchIn": "unread"})               # #3 only
    assert d["count"] == 1 and d["filterCount"] == 2, d
    day = dt.datetime.fromtimestamp(T0 / 1000, dt.UTC).strftime("%Y-%m-%d")
    later = (dt.datetime.fromtimestamp(T0 / 1000, dt.UTC) + dt.timedelta(days=3)).strftime("%Y-%m-%d")
    d = match(port, {"size": {"op": "larger", "bytes": 1_000_000},
                     "dateWithin": {"days": 1, "date": day}, "searchIn": "inbox"})
    assert [f["field"] for f in d["funnel"]] == ["size", "dateWithin", "searchIn"], d["funnel"]
    assert d["count"] == 2 and d["filterCount"] == 2, d
    d = match(port, {"dateWithin": {"days": 1, "date": later}})
    assert d["count"] == 0 and d["filterCount"] == LIVE, d
    # the rate and the split threads describe the filter, not the date window: as on the
    # empty form, not "~0/week" and "last match: never"
    assert d["rate"]["perWeek"] == 0.5 and d["rate"]["lastAt"] == T0 + 6_000, d["rate"]
    assert d["threads"] == {"touched": 5, "split": 0}, d["threads"]
    assert match(port, {"dateWithin": {"days": 3, "date": later}})["count"] == LIVE
    # a calendar month reaches the matcher too: a month either side of a day two months on
    # holds nothing, a month either side of T0's day holds everything
    far = (dt.datetime.fromtimestamp(T0 / 1000, dt.UTC) + dt.timedelta(days=62)).strftime("%Y-%m-%d")
    assert match(port, {"dateWithin": {"months": 1, "date": far}})["count"] == 0
    assert match(port, {"dateWithin": {"months": 1, "date": day}})["count"] == LIVE
    for bad in ({"days": 1}, {"days": 1, "date": ""}, {"days": 1, "date": "2026-02-30"},
                {"days": "1", "date": day}, "1 day", {"days": 1e400, "date": day},
                {"days": 1, "date": [day]}, {"days": 1, "date": {}}):   # unhashable: no 500
        d = match(port, {"dateWithin": bad})
        assert d["funnel"] == [] and d["filterCount"] is None, (bad, d["funnel"])


def test_body_only_counts_hits_the_subject_alone_would_miss(port):
    """czwartek: #2 and #1, both in the subject. chwile: #3, in the body only."""
    assert match(port, {"hasWords": "czwartek OR chwile"})["bodyOnly"] == 1
    assert match(port, {"hasWords": "czwartek"})["bodyOnly"] == 0
    assert match(port, {"hasWords": "((("})["bodyOnly"] is None       # present, parses to nothing


def test_suggest_the_nearest_values_for_a_zero_hit_box(port):
    d = match(port, {"from": "alegro"})
    # 'alegro' is 0.92 like the name Allegro, 0.75 like allegro.pl, 0.55 like the address
    assert d["suggest"] == {"from": [{"text": "allegro", "count": 1},
                                     {"text": "allegro.pl", "count": 1}]}, d["suggest"]
    # a word nobody wrote: the vocabulary's words with the same first four letters
    d = match(port, {"hasWords": "zamówien"})
    assert d["suggest"] == {"hasWords": [{"text": "zamówienie", "count": 1}]}, d["suggest"]
    # each box alone catches something, so neither gets a suggestion although together
    # they catch nothing
    d = match(port, {"from": "anna", "subject": "zamówienie"})
    assert d["count"] == 0 and d["suggest"] == {}, d["suggest"]
    assert match(port, {"from": "anna"})["suggest"] == {}


def test_forms_are_other_endings_of_a_word_that_would_add_mail(port):
    """#5's subject says "Dyskusja", its body "dyskusji". Subject "dyskusji" finds nothing;
    "dyskusja" shares the stem dysku- and would bring #5 in."""
    d = match(port, {"subject": "dyskusji"})
    assert d["count"] == 0, d
    assert d["forms"] == [{"term": "dyskusji", "forms": ["dyskusja"], "extra": 1}], d["forms"]
    assert d["suggest"] == {"subject": [{"text": "dyskusja", "count": 1}]}, d["suggest"]
    # the words query already catches #5, so the other form would add nothing
    assert match(port, {"hasWords": "dyskusja"})["forms"] == []
    # Subject reads the subject line only: #5 has "Watek" in its body, so "wateki" as a
    # Subject gains nothing from the form "watek" — as Has the words it would gain #5
    assert match(port, {"subject": "wateki"})["forms"] == []
    assert match(port, {"hasWords": "wateki"})["forms"] == [
        {"term": "wateki", "forms": ["watek"], "extra": 1}]
    # only the terms that must be present: a -word's forms would exclude more, not add;
    # a subject: prefix is an operator, not a word, and scopes where the forms are counted
    assert match(port, {"hasWords": "-dyskusji"})["forms"] == []
    assert match(port, {"hasWords": "subject:dyskusji"})["forms"] == [
        {"term": "dyskusji", "forms": ["dyskusja"], "extra": 1}]
    assert match(port, {"hasWords": "from:qzxvabcd"})["suggest"] == {"hasWords": []}


def test_expectations_come_back_in_request_order(port):
    d = match(port, {"from": "anna"}, expect=["6", "nope", "2", "7", "6"])
    # 7 is in the trash and "nope" does not exist: silently absent; the repeat is dropped
    assert [(e["id"], e["matched"]) for e in d["expect"]] == [("6", False), ("2", True)], d
    assert set(d["expect"][0]) == set(d["sample"][0]) | {"matched"}
    assert match(port, expect="not a list")["expect"] == []


def test_a_dropped_socket_is_not_a_traceback(port):
    """Every keystroke aborts the previous /match: Chrome hangs up, socketserver would
    print 20 lines per abort over the one deliberate line per match."""
    with contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            raise ConnectionResetError(54, "Connection reset by peer")
        except ConnectionResetError:
            serve.Server.handle_error(None, None, None)     # unbound: only the quiet path
    assert err.getvalue() == "", err.getvalue()


def test_the_extension_manifest_says_what_the_panel_needs(port):
    """Branded Chrome refuses --load-extension ("not allowed in Google Chrome, ignoring"),
    so a headless run proves nothing about the manifest — and it is the one file neither the
    fixture nor the mirror harness ever parses. Check it here instead."""
    m = json.loads((pathlib.Path(__file__).parent / "extension" / "manifest.json").read_text("utf-8"))
    assert m["manifest_version"] == 3, m
    assert m["name"] == "mail-E — live filter", m["name"]
    # <all_urls>, not the two hosts the panel really talks to: tabs.captureVisibleTab —
    # the screenshot the theme is read from — accepts only <all_urls> or an activeTab
    # grant, and Chrome grants no activeTab for the click that opens a side panel (seen
    # 2026-09-29: "Either the '<all_urls>' or 'activeTab' permission is required").
    # It also covers 127.0.0.1 on every port and tabs.query({url}) on Gmail, no "tabs".
    assert m["host_permissions"] == ["<all_urls>"], m
    assert m["permissions"] == ["sidePanel"], m
    assert m["side_panel"]["default_path"] == "panel.html", m
    assert m["background"]["service_worker"] == "background.js", m
    (script,) = m["content_scripts"]
    assert script["matches"] == ["https://mail.google.com/*"], script
    assert script["js"] == ["content.js"] and script["run_at"] == "document_idle", script


def test_the_panel_is_served_from_the_extension_folder_and_nothing_else(port):
    """The folder the panel is served from is the extension's and nothing above it."""
    for name, kind, mark in (("panel.html", "text/html", b"mail-E"), ("panel.js", "text/javascript", b"mail-E"),
                             ("panel.css", "text/css", b"--accent")):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/extension/{name}", timeout=10) as res:
            assert res.status == 200 and res.headers["Content-Type"].startswith(kind), (name, res.headers["Content-Type"])
            assert mark in res.read(), name
    for path in ("/extension/../serve.py", "/extension/%2e%2e/serve.py", "/extension/nope.js", "/extension/"):
        status, _, body = call(port, path)
        assert status == 404, (path, status, body)


def test_reload(port):
    status, _, d = call(port, "/reload", payload={})
    assert status == 200 and d["total"] == LIVE and isinstance(d["loadedMs"], int), d
    assert d["rules"] == 7, d                    # the filters are re-read with the mailbox
    assert match(port)["count"] == LIVE          # the mailbox still works afterwards
    assert len(match(port)["collisions"]) == 5, "the rules survived the reload"


def test_reload_picks_up_filters_exported_after_start(port):
    """Started with no filters.xml; the panel says export one and POST /reload."""
    path, serve.DUMP.filters_file = serve.DUMP.filters_file, None
    real, serve.default_filters = serve.default_filters, lambda: path
    try:
        assert call(port, "/reload", payload={})[2]["rules"] == 7
    finally:
        serve.default_filters = real


# ------------------------------------------------------------------- the sample filters

SAMPLE = pathlib.Path(serve.__file__).resolve().with_name(serve.SAMPLE_FILTERS)


def test_default_filters_falls_back_to_the_sample(port):
    """Your export wins, the checked-in sample stands in on a fresh clone, else nothing."""
    with tempfile.TemporaryDirectory() as here:
        assert serve.default_filters(here) is None
        sample = pathlib.Path(here, "filters.sample.xml")
        sample.write_text(FILTERS, encoding="utf-8")
        assert serve.default_filters(here) == str(sample)
        mine = pathlib.Path(here, "filters.xml")
        mine.write_text(FILTERS, encoding="utf-8")
        assert serve.default_filters(here) == str(mine)


def test_a_server_on_the_sample_swaps_in_your_export_on_reload(port):
    """Started on the sample; the user exports filters.xml and the panel POSTs /reload."""
    path, serve.DUMP.filters_file = serve.DUMP.filters_file, str(SAMPLE)
    real, serve.default_filters = serve.default_filters, lambda: path
    try:
        assert call(port, "/reload", payload={})[2]["rules"] == 7
        assert serve.DUMP.filters_file == path
    finally:
        serve.default_filters = real


def test_the_sample_rules_contradict_in_pairs(port):
    """The pairs filters.sample.xml was written for, as the panel will name them."""
    r = {x.n: x for x in rules.parse_filters(SAMPLE)}
    assert len(r) == 10, r
    pairs = {(2, 3): "one trashes what the other labels Shopping",
             (5, 6): "categorises as promotions on one side, updates on the other — only one can win",
             (7, 8): "forwards to two addresses",
             (1, 2): None, (4, 5): None}
    for (a, b), said in pairs.items():
        assert rules.conflict(r[a].actions, r[b].actions) == said, (a, b)
    # against the 7-message fixture: the dead rule counts 0, the approximated one is shown
    # uncounted, and neither ever reaches a clash
    with contextlib.redirect_stderr(io.StringIO()):
        stats = serve.Dump(DB, str(SAMPLE)).stats()
    by_id = {x["id"]: x for x in stats["rules"]}
    assert by_id["1717000000009"]["total"] == 0, by_id["1717000000009"]
    assert by_id["1717000000010"]["scopeLost"] and by_id["1717000000010"]["total"] is None


def test_effects_say_what_each_action_changes(port):
    """from:anna catches 2 (read, inbox) and 3 (unread, inbox): archive moves both out of
    the inbox, mark-read changes only 3, a label neither carries reaches both, trash and
    forward touch both, never-spam changes nothing now. Zalando's one message already
    carries Faktury (folded match) and sits in Promotions, so those change nothing."""
    d = match(port, {"from": "anna"}, actions=["archive", "markRead", "star", "label:Znajomi",
                                                 "trash", "forward:x@y.z", "neverSpam",
                                                 "category:promotions", "important"])
    got = {e["action"]: (e["changes"], e["unchanged"]) for e in d["effects"]}
    assert got == {"archive": (2, 0), "markRead": (1, 1), "star": (2, 0), "label:Znajomi": (2, 0),
                   "trash": (2, 0), "forward:x@y.z": (2, 0), "neverSpam": (None, None),
                   "category:promotions": (2, 0), "important": (2, 0)}, got
    d = match(port, {"from": "zalando"}, actions=["label:faktury", "category:promotions", "archive"])
    got = {e["action"]: (e["changes"], e["unchanged"]) for e in d["effects"]}
    assert got == {"label:faktury": (0, 1), "category:promotions": (0, 1), "archive": (1, 0)}, got
    row = d["sample"][0]
    assert row["inbox"] is True and "Faktury" in row["labels"] and row["important"] is False, row
    assert match(port, {"from": "anna"})["effects"] is None


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        db = DB = str(pathlib.Path(tmp, "test.db"))
        build(db)
        filters = pathlib.Path(tmp, "filters.xml")
        filters.write_text(FILTERS, encoding="utf-8")
        httpd = serve.serve(db, port=0, filters=str(filters))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]
        try:
            for name, fn in sorted(globals().items()):
                if name.startswith("test_"):
                    fn(port)
        finally:
            httpd.shutdown()
    print("ok")
