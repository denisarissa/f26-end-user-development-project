#!/usr/bin/env python3
"""Self-check: python3 test_rules.py  (pure, no server and no mail.db)

Every fixture is written out as the XML Gmail actually exports, because the whole point
of this module is surviving what a real export contains.
"""
import contextlib
import io
import pathlib
import re
import tempfile

import matcher
import rules

ATOM = "http://www.w3.org/2005/Atom"
APPS = "http://schemas.google.com/apps/2006"


def props(mapping):
    return "".join(f"<apps:property name='{k}' value='{v}'/>" for k, v in mapping.items())


def feed(*bodies):
    """A feed of one <entry> per body, shaped exactly like the export."""
    entries = "".join(
        f"<entry><category term='filter'></category><title>Mail Filter</title>"
        f"<id>tag:mail.google.com,2008:filter:17123456789{i:02d}</id>"
        f"<updated>2024-04-05T10:00:00Z</updated><content></content>{body}</entry>"
        for i, body in enumerate(bodies, 1))
    return (f"<?xml version='1.0' encoding='UTF-8'?>"
            f"<feed xmlns='{ATOM}' xmlns:apps='{APPS}'>{entries}</feed>")


def one(mapping):
    """The single Rule of a one-filter feed."""
    parsed = rules.parse_filters(feed(props(mapping)))
    assert len(parsed) == 1, parsed
    return parsed[0]


def quiet(fn, *args):
    """(result, stderr) — the warnings are part of the contract, so they are asserted."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        return fn(*args), err.getvalue()


# ------------------------------------------------------------- from / to / subject

def test_alternatives_become_comma_or():
    r = one({"from": "allegro.pl OR ceneo.pl"})
    assert r.match == {"from": "allegro.pl, ceneo.pl"}, r.match
    assert one({"to": "(a OR b)"}).match == {"to": "a, b"}
    assert one({"subject": "a,b , c"}).match == {"subject": "a, b, c"}
    assert one({"from": "(a OR (b OR c))"}).match == {"from": "a, b, c"}   # flattened
    assert one({"from": "x"}).match == {"from": "x"}
    # OR is upper case and whole-word: neither of these is an alternation
    assert one({"subject": "Ordering"}).match == {"subject": "Ordering"}
    assert one({"subject": "sport or lifestyle"}).match == {"subject": "sport or lifestyle"}


def test_quotes_and_minus_are_approximations():
    r = one({"from": '"John Smith" OR -spam@x.pl'})
    assert r.match == {"from": "John Smith, -spam@x.pl"}, r.match
    assert "quotes" in r.notes and "cannot exclude" in r.notes, r.notes
    assert r.unsupported == []                 # an approximation, not a dropped criterion
    # a balanced paren inside one alternative is text, not grouping
    assert one({"from": "John (work)"}).match == {"from": "John (work)"}


def test_gmails_own_notation_inside_the_box():
    """Real exports carry `from:(a OR b)` in the From property — the prefix is not text."""
    r = one({"from": "from:(a@x.pl OR b@y.pl)"})
    assert r.match == {"from": "a@x.pl, b@y.pl"}, r.match     # not `from:(a@x.pl`
    assert r.name == "from:(a@x.pl OR b@y.pl)", r.name        # and the name says it once
    assert one({"to": "to:ja@x.pl"}).match == {"to": "ja@x.pl"}
    assert one({"subject": 'subject:"faktura vat"'}).match == {"subject": "faktura vat"}
    assert one({"from": "(from:a OR from:b)"}).match == {"from": "a, b"}
    # a colon that is not this field's own operator stays put
    assert one({"subject": "Re: faktura"}).match == {"subject": "Re: faktura"}


def test_a_quoted_comma_is_one_alternative():
    """`"Kowalska, Anna"` is one display name; splitting it left both halves unmatchable."""
    r = one({"from": '"Kowalska, Anna"'})
    assert r.match == {"from": "Kowalska, Anna"}, r.match     # quotes gone, not stranded
    assert "reads as OR" in r.notes, r.notes                  # and the loss is stated
    assert one({"from": '"Kowalska, Anna" OR b@x.pl'}).match == {"from": "Kowalska, Anna, b@x.pl"}


def test_several_addresses_in_one_alternative_are_noted():
    """Gmail ORs `a@x.pl b@y.pl`; a substring cannot, and silence read as "dead filter"."""
    for value in ("a@x.pl or b@y.pl", "a@x.pl b@y.pl"):
        r = one({"from": value})
        assert r.match == {"from": value} and "several addresses" in r.notes, r.json()
    assert one({"subject": "sport or lifestyle"}).notes == ""   # only from/to, not subject
    assert one({"from": "John Smith"}).notes == ""              # a name is not two addresses


def test_blank_criteria_are_absent():
    r = one({"from": "", "subject": "   ", "label": ""})
    assert r.match == {} and r.actions == [] and r.name == "filter #1", r.json()
    assert r.raw == {"from": "", "subject": "   ", "label": ""}, r.raw   # kept for display


# ------------------------------------------------------- hasTheWord / operators

def test_query_passes_through_untouched():
    q = 'faktura OR "do zaplaty" -anulowana {a b}'
    assert one({"hasTheWord": q}).match == {"hasWords": q}
    assert one({"doesNotHaveTheWord": "reklama"}).match == {"doesntHave": "reklama"}


def test_known_operators_become_criteria():
    r = one({"hasTheWord": "has:attachment category:promotions label:Faktury faktura"})
    assert r.match == {"hasAttachment": True, "category": "promotions",
                       "label": "Faktury", "hasWords": "faktura"}, r.match
    assert r.unsupported == [], r.unsupported
    assert one({"hasTheWord": 'label:"Do zaplaty"'}).match == {"label": "Do zaplaty"}
    assert one({"hasTheWord": "category:nonsense"}).unsupported == ["category:nonsense"]


def test_unknown_operators_are_dropped_not_turned_into_words():
    r = one({"hasTheWord": "list:python.org is:unread larger:5M older_than:1y in:anywhere x"})
    assert r.match == {"hasWords": "x"}, r.match
    assert r.unsupported == ["list:python.org", "is:unread", "larger:5M",
                             "older_than:1y", "in:anywhere"], r.unsupported


def test_both_kinds_in_one_query():
    r = one({"hasTheWord": "has:attachment is:unread faktura OR rachunek"})
    assert r.match == {"hasAttachment": True, "hasWords": "faktura OR rachunek"}, r.match
    assert r.unsupported == ["is:unread"], r.unsupported


def test_an_or_left_dangling_by_an_extraction_is_dropped():
    """It would otherwise become the literal word "OR" — seen on the real mailbox."""
    r = one({"hasTheWord": "list:sdu.dk OR category:promotions"})
    assert r.match == {"category": "promotions"}, r.match
    assert r.unsupported == ["list:sdu.dk"] and "became an AND" in r.notes, r.json()
    assert one({"hasTheWord": "has:attachment OR faktura"}).match == {
        "hasAttachment": True, "hasWords": "faktura"}
    # an OR that still has both its operands is left exactly as it was, and says nothing
    untouched = one({"hasTheWord": 'is:unread x OR "a OR b"'})
    assert untouched.match == {"hasWords": 'x OR "a OR b"'} and untouched.notes == ""
    assert one({"hasTheWord": "faktura OR rachunek"}).notes == ""


def test_operator_only_query_leaves_no_words():
    r = one({"hasTheWord": "has:attachment"})
    assert r.match == {"hasAttachment": True}, r.match


def test_scopes_matcher_understands_stay_in_the_query():
    r = one({"hasTheWord": "from:allegro subject:faktura"})
    assert r.match == {"hasWords": "from:allegro subject:faktura"}, r.match
    assert r.unsupported == []


def test_a_url_is_not_an_operator():
    assert one({"hasTheWord": "http://allegro.pl/x"}).match == {"hasWords": "http://allegro.pl/x"}


def test_negation_never_maps_to_a_positive_criterion():
    r = one({"doesNotHaveTheWord": "category:promotions rachunek"})
    assert r.match == {"doesntHave": "rachunek"}, r.match
    assert r.unsupported == ["-category:promotions"], r.unsupported
    r2 = one({"hasTheWord": "-label:Spam x"})
    assert r2.match == {"hasWords": "x"} and r2.unsupported == ["-label:Spam"], r2.json()
    # two negations cancel: "does not have -has:attachment" is "has an attachment"
    assert one({"doesNotHaveTheWord": "-has:attachment"}).match == {"hasAttachment": True}


# --------------------------------------------------------------------------- size

def test_the_size_row_becomes_a_criterion():
    """s_sl is the dialog's own default, and its default option is "larger than"."""
    r = one({"hasAttachment": "true", "size": "5", "sizeOperator": "s_sl",
             "sizeUnit": "s_smb"})
    assert r.match == {"size": {"op": "larger", "bytes": 5 * 1024 * 1024},
                       "hasAttachment": True}, r.match      # Gmail's order: size, then attachment
    assert r.unsupported == [] and r.notes == "", r.json()
    assert one({"size": "10", "sizeOperator": "s_ss", "sizeUnit": "s_smb"}).match == {
        "size": {"op": "smaller", "bytes": 10 * 1024 * 1024}}


def test_every_unit():
    for unit, factor in (("s_sb", 1), ("s_skb", 1024), ("s_smb", 1024 * 1024)):
        r = one({"size": "200", "sizeOperator": "s_ss", "sizeUnit": unit})
        assert r.match == {"size": {"op": "smaller", "bytes": 200 * factor}}, (unit, r.match)
    # an export always writes both; a hand-written file gets the dialog's defaults
    assert one({"size": "1024"}).match == {"size": {"op": "larger", "bytes": 1024}}
    assert one({"size": "2", "sizeUnit": "s_smb"}).match == {
        "size": {"op": "larger", "bytes": 2 * 1024 * 1024}}
    assert one({"size": "2", "sizeOperator": "s_nonsense"}).match == {
        "size": {"op": "larger", "bytes": 2}}


def test_an_unusable_size_is_a_dropped_criterion_not_a_nuance():
    for value in ("abc", "-1", "5,5", "1e3"):
        r = one({"size": value, "sizeOperator": "s_sl", "sizeUnit": "s_smb",
                 "subject": "faktura"})
        assert r.match == {"subject": "faktura"}, (value, r.match)
        assert any(f"ignored `{value}`" in u for u in r.unsupported), (value, r.unsupported)
        assert not r.scope_lost
    # the size being the ONLY criterion: the rule loses its scope — it must never be
    # published as matching every message (the class of bug the first review caught)
    r = one({"size": "abc", "sizeOperator": "s_sl", "sizeUnit": "s_smb"})
    assert r.match == {} and r.scope_lost, r.json()
    # an empty row is simply an empty row — exports write "0" for it, and neither is a loss
    for blank in ("", "   ", "0"):
        r = one({"size": blank, "sizeOperator": "s_sl", "sizeUnit": "s_smb"})
        assert r.match == {} and r.notes == "" and not r.scope_lost, (blank, r.json())


def test_a_size_rule_counts_the_messages_it_really_matches():
    """The whole point of mapping it: serve.py runs `match` over the dump for a total."""
    big = matcher.Msg("big", "t1", "", "a@x.pl", [], "Skan", "", 1, "primary", [],
                      False, True, False, False, False, False, "promo", "inbox",
                      6 * 1024 * 1024)
    small = matcher.Msg("small", "t2", "", "b@x.pl", [], "Notka", "", 2, "primary", [],
                        False, True, False, False, False, False, "promo", "inbox", 400)
    box = matcher.Mailbox([big, small], set())
    r = one({"size": "5", "sizeOperator": "s_sl", "sizeUnit": "s_smb",
             "shouldTrash": "true"})
    r.ids = {m.id for m in matcher.matching_messages(r.match, [], box)}
    assert r.ids == {"big"} and r.total == 1, r.json()
    assert r.scope_lost is False and r.name == "larger:5M", r.json()


def test_chats_are_still_unsupported():
    r = one({"excludeChats": "true", "subject": "x"})
    assert r.unsupported == ["excludeChats"], r.unsupported


# ------------------------------------------------------------------------ actions

def test_every_action():
    r = one({"label": "Faktury", "shouldArchive": "true", "shouldMarkAsRead": "true",
             "shouldStar": "true", "shouldTrash": "true", "shouldNeverSpam": "true",
             "shouldAlwaysMarkAsImportant": "true", "shouldNeverMarkAsImportant": "true",
             "forwardTo": "kopia@x.pl", "smartLabelToApply": "^smartlabel_promo"})
    assert r.actions == ["label:Faktury", "archive", "markRead", "star", "trash",
                         "neverSpam", "important", "notImportant", "forward:kopia@x.pl",
                         "category:promotions"], r.actions
    assert r.destructive and r.hides and r.outward
    assert one({"shouldArchive": "false"}).actions == []
    assert one({"label": "X"}).destructive is False
    assert one({"shouldTrash": "true"}).destructive is True


def test_smart_labels():
    for term, category in (("^smartlabel_promo", "promotions"), ("^smartlabel_social", "social"),
                           ("^smartlabel_notification", "updates"), ("^smartlabel_group", "forums"),
                           ("^smartlabel_personal", "primary")):
        assert one({"smartLabelToApply": term}).actions == [f"category:{category}"], term
    # Gmail has more of them (^smartlabel_receipt, _travel…) and those really are labels
    assert one({"smartLabelToApply": "^smartlabel_travel"}).actions == ["label:^smartlabel_travel"]


def test_actions_order_does_not_follow_the_file():
    forward = one({"shouldTrash": "true", "label": "A", "forwardTo": "x@y.pl"})
    backward = one({"forwardTo": "x@y.pl", "label": "A", "shouldTrash": "true"})
    assert forward.actions == backward.actions == ["label:A", "trash", "forward:x@y.pl"]
    assert forward.match == backward.match and forward.name == backward.name


# --------------------------------------------------------------------------- name

def test_name_falls_back_in_order():
    assert one({"label": "Faktury", "from": "x"}).name == "Faktury"
    assert one({"from": "allegro.pl OR ceneo.pl"}).name == "from:(allegro.pl OR ceneo.pl)"
    assert one({"subject": "faktura"}).name == "subject:faktura"
    assert one({"to": "ja@x.pl"}).name == "to:ja@x.pl"
    assert one({"hasTheWord": "do zaplaty"}).name == 'has:"do zaplaty"'
    assert one({"doesNotHaveTheWord": "reklama"}).name == "-has:reklama"
    assert one({"size": "5", "sizeOperator": "s_sl", "sizeUnit": "s_smb"}).name == "larger:5M"
    assert one({"size": "200", "sizeOperator": "s_ss", "sizeUnit": "s_skb"}).name == "smaller:200K"
    assert one({"size": "1024", "sizeUnit": "s_sb"}).name == "larger:1024"
    assert one({"hasAttachment": "true", "size": "abc"}).name == "has:attachment"
    assert one({"hasAttachment": "true"}).name == "has:attachment"
    assert one({"shouldMarkAsRead": "true"}).name == "filter #1"
    assert rules.parse_filters(feed(props({}), props({})))[1].name == "filter #2"
    assert one({"from": "(a OR b)"}).name == "from:(a OR b)"      # not double-wrapped
    # …but a value that merely *starts* with a group or a quote still needs wrapping,
    # or the name is a narrower Gmail query than the filter it names
    assert one({"subject": '"potwierdzenie" OR payment'}).name == 'subject:("potwierdzenie" OR payment)'
    assert one({"from": "(a OR b) OR c"}).name == "from:((a OR b) OR c)"
    assert one({"hasTheWord": '"do zaplaty"'}).name == 'has:"do zaplaty"'  # already quoted


def test_a_filter_with_only_actions_matches_everything():
    r = one({"shouldMarkAsRead": "true"})
    assert r.match == {} and r.actions == ["markRead"] and r.unsupported == []
    assert r.scope_lost is False and r.total == 0, r.json()    # really is every message


def test_a_filter_whose_every_criterion_was_dropped_has_no_scope():
    """match == {} means "everything" — a lie when it is what is *left* of `larger:10M`."""
    for raw in ({"hasTheWord": "larger:10M"}, {"hasTheWord": "is:unread"},
                {"hasTheWord": "list:sdu.dk"}, {"hasTheWord": "in:spam is:important"},
                {"hasTheWord": "Re:faktura"},  # no space: the regex reads it as an operator
                {"excludeChats": "true"}):
        r = one({**raw, "shouldTrash": "true"})
        assert r.match == {} and r.unsupported, r.json()
        assert r.scope_lost is True, r.json()
        assert r.total is None and r.json()["scopeLost"] is True, r.json()
    # one surviving criterion is a scope, however approximate
    assert one({"hasTheWord": "larger:10M faktura"}).scope_lost is False


# ---------------------------------------------------------------------------- xml

def test_namespaces_may_be_declared_any_way():
    swapped = (f"<a:feed xmlns:a='{ATOM}' xmlns='{APPS}'>"
               f"<a:entry><a:id>tag:mail.google.com,2008:filter:9</a:id>"
               f"<property name='from' value='zalando'/></a:entry></a:feed>")
    bare = ("<feed><entry><id>tag:x:filter:9</id>"
            "<property name='from' value='zalando'/></entry></feed>")
    for doc in (swapped, bare):
        parsed = rules.parse_filters(doc)
        assert len(parsed) == 1, doc
        assert parsed[0].match == {"from": "zalando"} and parsed[0].id == "9", doc


def test_entities_and_cdata():
    r = rules.parse_filters(feed("<apps:property name='subject' value='Faktura &amp; rachunek'/>"
                                 "<apps:property name='hasTheWord' value='&#39;pilne&#39;'/>"))[0]
    assert r.match == {"subject": "Faktura & rachunek", "hasWords": "'pilne'"}, r.match
    cdata = ("<feed><entry><id><![CDATA[tag:mail.google.com,2008:filter:42]]></id>"
             "<property name='subject' value='x'/></entry></feed>")
    assert rules.parse_filters(cdata)[0].id == "42"


def test_unknown_properties_are_kept_but_ignored():
    r = one({"someNewThing": "yes", "subject": "x"})
    assert r.raw["someNewThing"] == "yes", r.raw
    assert r.match == {"subject": "x"} and r.unsupported == []


def test_ids_are_unique_even_when_the_export_repeats_them():
    doc = ("<feed>"
           "<entry><id>tag:x:filter:7</id><property name='subject' value='a'/></entry>"
           "<entry><id>tag:x:filter:7</id><property name='subject' value='b'/></entry>"
           "<entry><property name='subject' value='c'/></entry>"
           "</feed>")
    parsed = rules.parse_filters(doc)
    assert [r.id for r in parsed] == ["7", "7-2", "f3"], [r.id for r in parsed]
    assert len({r.id for r in parsed}) == 3


def test_reads_a_file_by_path():
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp, "filters.xml")
        path.write_text(feed(props({"subject": "faktura"})), encoding="utf-8")
        for source in (path, str(path)):
            parsed = rules.parse_filters(source)     # the encoding declaration must survive
            assert len(parsed) == 1 and parsed[0].match == {"subject": "faktura"}, source


def test_garbage_never_throws():
    with tempfile.TemporaryDirectory() as tmp:
        junk = [None, 42, [], {}, b"", "", "   ", "not xml at all", "<feed", b"<feed><entry>",
                "<feed><entry><property name='from'", str(pathlib.Path(tmp, "missing.xml")), tmp]
        for source in junk:
            parsed, err = quiet(rules.parse_filters, source)
            assert parsed == [], (source, parsed)
            assert err.startswith("filters: "), (source, err)


def test_xml_that_is_not_an_export_says_so():
    """0 rules from a parseable file used to be silent — indistinguishable from "no filters"."""
    parsed, err = quiet(rules.parse_filters, "<rss><channel><item>x</item></channel></rss>")
    assert parsed == [] and "no <entry>" in err, (parsed, err)


def test_entity_declarations_are_refused():
    """Six levels of `&a;&a;…` expand to 3 MB inside ET, and it is published verbatim."""
    bomb = ("<?xml version='1.0'?><!DOCTYPE feed [<!ENTITY a0 'xxxxxxxxxx'>"
            + "".join(f"<!ENTITY a{i} '{('&a%d;' % (i - 1)) * 10}'>" for i in range(1, 6))
            + "]><feed><entry><property name='from' value='&a5;'/></entry></feed>")
    parsed, err = quiet(rules.parse_filters, bomb)
    assert parsed == [] and "entity declarations" in err, (parsed, err)
    assert one({"subject": "Faktura &amp; rachunek"}).match == {"subject": "Faktura & rachunek"}


def test_a_broken_entry_does_not_lose_the_others():
    """The per-entry guard: one unmappable filter must not take a whole export with it."""
    real = rules._map

    def explode(raw):
        if raw.get("subject") == "a":
            raise RuntimeError("boom")
        return real(raw)

    rules._map = explode
    try:
        parsed, err = quiet(rules.parse_filters, feed(props({"subject": "a"}),
                                                      props({"subject": "b"})))
    finally:
        rules._map = real
    assert [r.match for r in parsed] == [{"subject": "b"}], parsed
    assert "boom" in err, err


def test_conflict_names_the_contradiction():
    c = rules.conflict
    assert c(["trash"], ["label:Faktury", "archive"]) == "one trashes what the other labels Faktury"
    assert c(["markRead", "trash"], ["archive"]) == "one trashes what the other skips inbox"
    assert c(["trash"], ["forward:a@x.pl"]) == "one trashes what the other forwards to a@x.pl"
    assert c(["trash"], ["category:updates"]) == "one trashes what the other categorises as updates"
    for action, said in (("markRead", "marks read"), ("star", "stars"),
                         ("neverSpam", "never-spams"), ("important", "marks important"),
                         ("notImportant", "marks not important")):
        assert c(["trash"], [action]) == f"one trashes what the other {said}", action
    assert c(["important"], ["star", "notImportant"]) == "one marks important, the other not important"
    assert c(["category:promotions"], ["category:updates"]) == (
        "categorises as promotions on one side, updates on the other — only one can win")
    assert c(["forward:a@x.pl"], ["forward:b@y.pl"]) == "forwards to two addresses"


def test_conflict_is_symmetric():
    pairs = [(["trash"], ["label:Faktury"]), (["trash", "label:A"], ["trash", "label:B"]),
             (["important"], ["notImportant"]), (["category:social"], ["category:forums"]),
             (["forward:a@x.pl"], ["forward:b@y.pl"]), (["archive"], ["label:X"])]
    for a, b in pairs:
        assert rules.conflict(a, b) == rules.conflict(b, a), (a, b)


def test_conflict_none_cases():
    for a, b in (([], []), (["trash"], []), (["trash"], ["trash"]), (["archive"], ["label:X"]),
                 (["trash", "label:Sklepy"], ["trash"]),     # both trash: the label is moot
                 (["trash", "label:A"], ["trash", "label:B"]),
                 (["label:A"], ["label:B"]), (["important"], ["important"]),
                 (["important", "notImportant"], []),        # one filter against itself: not a pair
                 (["category:social"], ["category:social"]), (["forward:a@x.pl"], ["forward:a@x.pl"]),
                 (["forward:a@x.pl"], ["markRead"])):
        assert rules.conflict(a, b) is None, (a, b)


def test_json_shape():
    r = one({"label": "Faktury", "shouldTrash": "true", "hasTheWord": "is:unread faktura"})
    r.ids = {"1", "2", "3"}
    assert r.json() == {"id": r.id, "name": "Faktury", "match": {"hasWords": "faktura"},
                        "actions": ["label:Faktury", "trash"], "total": 3,
                        "destructive": True, "hides": False, "outward": False,
                        "unsupported": ["is:unread"], "scopeLost": False,
                        "notes": ""}, r.json()
    assert rules.to_match(r) is r.match
    assert rules.name_of(r) == "Faktury" and rules.actions_of(r) == r.actions


# ------------------------------------------------------------------- the sample export

SAMPLE = pathlib.Path(__file__).resolve().with_name("filters.sample.xml")


def test_the_sample_export_parses_to_its_ten_filters():
    """filters.sample.xml is what a fresh clone shows — every filter must survive parsing."""
    parsed, err = quiet(rules.parse_filters, SAMPLE)
    assert err == "", err
    assert [(r.name, r.actions) for r in parsed] == [
        ("Faktury", ["label:Faktury", "archive"]),
        ("Zakupy", ["label:Zakupy"]),
        ("from:promo@kiosk24.example", ["trash"]),
        ("Newslettery", ["label:Newslettery", "archive", "markRead"]),
        ("from:techweekly.example", ["category:promotions"]),
        ("from:hello@techweekly.example", ["category:updates"]),
        ("from:thiago@campus.example", ["forward:backup@mailbox.example"]),
        ("from:campus.example", ["forward:studies@mailbox.example"]),
        ("from:nobody@gone.example", ["star"]),
        ('has:"list:lists.example older_than:1y"', ["trash"])], [(r.name, r.actions) for r in parsed]
    assert parsed[0].match == {"from": "fakturownia.example, faktury"}, parsed[0].match
    assert parsed[1].match == {"from": "nordlys.example, kiosk24.example"}, parsed[1].match
    assert parsed[3].match == {"hasWords": "unsubscribe OR newsletter"}, parsed[3].match
    # only the last one is approximated, and with nothing left it is displayed, never counted
    *exact, lost = parsed
    assert not any(r.unsupported or r.scope_lost or r.notes for r in exact), exact
    assert lost.unsupported == ["list:lists.example", "older_than:1y"] and lost.scope_lost
    assert lost.match == {} and lost.total is None


def test_the_sample_names_nobody_real():
    """It is checked in, so every address in it must be a fictional .example one."""
    addresses = re.findall(r"[\w.+-]+@[\w.-]+", SAMPLE.read_text(encoding="utf-8"))
    assert addresses and all(a.endswith(".example") for a in addresses), addresses


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
