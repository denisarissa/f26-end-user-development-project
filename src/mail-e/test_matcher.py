#!/usr/bin/env python3
"""Self-check: python3 test_matcher.py  (no DB, no network, no framework)

Every `it(...)` of lookahead/src/domain/query.test.ts (semantics rows 5–14) and
match.test.ts (rows 15–24), on the same fixtures, plus the three things the port adds:
the parse shapes as JSON (they must equal what JSON.stringify gives in the app),
the Polish folding cases, and the funnel's criterion order.
"""
import json

from matcher import (MATCH_FIELDS, Mailbox, Msg, applies, eval_query, is_from_contact,
                     match_message, matching_messages, parse_query, thread_states, words)

# ------------------------------------------------------------- testUtils.ts port

DAY_MS = 86_400_000
#: The simulated "today": Tuesday 8 Sep 2026 09:00 UTC (time.ts NOW).
NOW = 1_788_858_000_000


def day(offset):
    """Epoch ms of a day offset from NOW, at NOW's clock hour."""
    return NOW + offset * DAY_MS


ME = ("Jonas Lindqvist", "jonas.lindqvist@student.sdu.dk")
METTE = ("Mette Sørensen", "mette.sorensen@sdu.dk")
ANNA = ("Anna Holm", "anna.holm@gmail.com")
LANDLORD = ("Bolighuset", "kontakt@bolighuset.dk")
EMPLOYER = ("Netto vagtplan", "vagtplan@netto.dk")

#: Mette, Anna and the employer are known; the landlord deliberately is not (row 22).
CONTACTS = {METTE[1], ANNA[1], EMPLOYER[1]}


def msg(id="m-1", day=None, thread_id=None, frm=("Some Sender", "sender@example.com"),
        to=None, subject="A subject", body="A body.", received_at=None, category="primary",
        labels=None, starred=False, read=True, has_attachment=False, is_from_me=False,
        is_list=False, is_auto=False, kind="promo", location="inbox", size=0, system=None):
    """A message with neutral defaults: read, unstarred, `kind: 'promo'`, size 0."""
    if received_at is None:
        received_at = NOW if day is None else NOW + day * DAY_MS
    return Msg(id, thread_id or f"th-{id}", frm[0], frm[1], list(to or [ME[1]]), subject, body,
               received_at, category, list(labels or []), starred, read, has_attachment,
               is_from_me, is_list, is_auto, kind, location, size,
               **({} if system is None else {"system": system}))


def box(messages, contacts=CONTACTS):
    """A mailbox around the given messages."""
    return Mailbox(messages, contacts)


# The TS `fx` factories return a fresh object each call because the simulator mutates;
# nothing here does, and each one is called exactly once, so they are plain constants.

#: Receipt hidden in Promotions; "Shipping" line *before* "Total" (fault 9).
zal = msg(id="fix-zal-1", day=-20, frm=("Zalando", "noreply@zalando.dk"),
          subject="Din ordre er sendt",
          body="\n".join(["Hej Jonas,",
                          "Order #ZAL-48213 has been shipped.",
                          "Shipping: DKK 29.00",
                          "Total: DKK 349.00",
                          "Tracking number: 1Z999AA10123456784",
                          "This is your receipt."]),
          category="promotions", kind="receipt")

#: Receipt with the "Total" line first, and the one in-window labelled message.
amz = msg(id="fix-amz-1", day=-9, frm=("Amazon", "auto-confirm@amazon.de"),
          subject="Your Amazon order has shipped",
          body="\n".join(["Total: DKK 1,249.00", "Shipping: DKK 0.00", "Order number: AMZ-77120"]),
          category="promotions", kind="receipt", labels=["Receipts"])

#: The one newsletter issue carrying the exam notice (fault 1).
exam = msg(id="fix-exam-1", day=-11, frm=("SDU Nyheder", "nyheder@sdu.dk"),
           subject="EXAM NOTICE: written exam 15 January 2027",
           body="\n".join(["Faculty newsletter, week 35.",
                           "EXAM NOTICE: written exam 15 January 2027.",
                           "Registration closes in November."]),
           category="updates", kind="newsletter", is_list=True, is_auto=True)

#: th-sup-a: supervisor, my reply, supervisor again.
supA1 = msg(id="fix-sup-a1", thread_id="th-sup-a", day=-20, frm=METTE,
            subject="Draft chapter 2",
            body="Hi Jonas, I have read your draft chapter 2.", kind="work")
supMe1 = msg(id="fix-sup-me1", thread_id="th-sup-a", day=-18, frm=ME, to=[METTE[1]],
             subject="Re: Draft chapter 2",
             body="Thanks — I will revise it this week.", kind="work", is_from_me=True)
supA2 = msg(id="fix-sup-a2", thread_id="th-sup-a", day=-12, frm=METTE,
            subject="Re: Draft chapter 2",
            body="One more comment on section 2.3.", kind="work", read=False)

#: th-sup-b: my message is the newest one in its thread (noReply).
supMe2 = msg(id="fix-sup-me2", thread_id="th-sup-b", day=-6, frm=ME, to=[METTE[1]],
             subject="Draft chapter 2 — revised",
             body="Here is the revised chapter. Any thoughts?", kind="work", is_from_me=True)

#: Unread mail from a human contact (fault 12).
anna = msg(id="fix-anna-1", thread_id="th-anna", day=-2, frm=ANNA,
           subject="Coffee on Thursday?",
           body="Are you free Thursday afternoon?", kind="personal", read=False)

#: Study-group mailing list (faults 7 and 12). `list` is a builtin, hence the suffix.
list_fx = msg(id="fix-list-1", thread_id="th-list", day=-5,
              frm=("Study group", "studygroup@lists.sdu.dk"), to=["studygroup@lists.sdu.dk"],
              subject="Reading group Thursday",
              body="Chapter 4 for Thursday, everyone.", category="forums",
              kind="list", is_list=True)

#: Personal mail from someone who is not a contact (fault 8).
land = msg(id="fix-land-1", thread_id="th-land", day=-7, frm=LANDLORD,
           subject="Varsel om varmeaflæsning",
           body="Vi kommer forbi i næste uge for at aflæse varmemåleren.", kind="personal")

#: Already in the trash: excluded from matching_messages (D6).
trashed = msg(id="fix-trash-1", thread_id="th-trash", day=-22,
              frm=("Elgiganten", "tilbud@elgiganten.dk"), subject="Black week",
              body="Everything must go.", category="promotions", location="trash")

promo3 = msg(id="fix-promo-3", thread_id="th-promo-3", day=-3,
             frm=("Spotify", "news@spotify.com"), subject="Three months for DKK 9",
             body="A limited offer for you.", category="promotions")

mailbox = box([zal, amz, anna, land, list_fx, supA1, supMe1, supA2, supMe2, trashed, promo3])


def q(text):
    """parse_query is nullable; every eval test knows its query is not empty."""
    node = parse_query(text)
    assert node is not None, f"expected {text!r} to parse"
    return node


def m(match, message=zal):
    """match_message with no exceptions — the common case in match.test.ts."""
    return match_message(match, [], message, mailbox)


# =========================================================== query.test.ts: shape

def test_parse_row_5_bare_words_are_anded():
    assert parse_query("order receipt") == {
        "type": "and",
        "children": [{"type": "term", "text": "order", "phrase": False},
                     {"type": "term", "text": "receipt", "phrase": False}],
    }


def test_parse_row_6_a_chain_of_ors_is_one_flat_or_node():
    assert parse_query("order OR receipt OR invoice") == {
        "type": "or",
        "children": [{"type": "term", "text": "order", "phrase": False},
                     {"type": "term", "text": "receipt", "phrase": False},
                     {"type": "term", "text": "invoice", "phrase": False}],
    }


def test_parse_row_7_braces_have_the_same_shape_as_or():
    assert parse_query("{order receipt}") == {
        "type": "or",
        "children": [{"type": "term", "text": "order", "phrase": False},
                     {"type": "term", "text": "receipt", "phrase": False}],
    }


def test_parse_row_9_a_leading_dash_negates_the_term():
    assert parse_query("newsletter -exam") == {
        "type": "and",
        "children": [{"type": "term", "text": "newsletter", "phrase": False},
                     {"type": "not", "child": {"type": "term", "text": "exam", "phrase": False}}],
    }


def test_parse_row_9_a_dash_negates_any_atom():
    assert parse_query('-"exam notice"') == {
        "type": "not", "child": {"type": "term", "text": "exam notice", "phrase": True}}
    assert parse_query("-(exam notice)") == {
        "type": "not",
        "child": {"type": "and",
                  "children": [{"type": "term", "text": "exam", "phrase": False},
                               {"type": "term", "text": "notice", "phrase": False}]},
    }
    assert parse_query("-{exam notice}") == {
        "type": "not",
        "child": {"type": "or",
                  "children": [{"type": "term", "text": "exam", "phrase": False},
                               {"type": "term", "text": "notice", "phrase": False}]},
    }


def test_parse_row_10_scope_binds_only_the_next_term():
    assert parse_query("subject:exam notice") == {
        "type": "and",
        "children": [{"type": "term", "text": "exam", "phrase": False, "scope": "subject"},
                     {"type": "term", "text": "notice", "phrase": False}],
    }


def test_parse_row_11_a_parenthesised_group_takes_the_scope_with_it():
    assert parse_query("subject:(exam notice)") == {
        "type": "and",
        "children": [{"type": "term", "text": "exam", "phrase": False, "scope": "subject"},
                     {"type": "term", "text": "notice", "phrase": False, "scope": "subject"}],
    }


def test_parse_row_12_scoped_terms_combine_with_or():
    assert parse_query("from:zalando OR from:amazon") == {
        "type": "or",
        "children": [{"type": "term", "text": "zalando", "phrase": False, "scope": "from"},
                     {"type": "term", "text": "amazon", "phrase": False, "scope": "from"}],
    }


def test_parse_row_13_empty_and_whitespace_only_queries_parse_to_none():
    assert parse_query("") is None
    assert parse_query("   ") is None


def test_parse_row_14_or_binds_tighter_than_implicit_and():
    assert parse_query("w x OR y z") == {
        "type": "and",
        "children": [
            {"type": "term", "text": "w", "phrase": False},
            {"type": "or", "children": [{"type": "term", "text": "x", "phrase": False},
                                        {"type": "term", "text": "y", "phrase": False}]},
            {"type": "term", "text": "z", "phrase": False},
        ],
    }


def test_parse_quotes_holding_an_or_are_dropped_like_gmail():
    """Probed 2026-11-01: `"gdynia OR świnoujście"` counts like `gdynia OR świnoujście`,
    and `"incoming transfer OR payment confirmation"` like the unquoted run — Gmail drops
    the quotes, it does not split them into two phrases. Without an OR a quote is a phrase."""
    assert parse_query('"gdynia OR świnoujście"') == parse_query("gdynia OR świnoujście")
    assert parse_query('subject:"incoming transfer OR payment confirmation"') == \
        parse_query("subject:(incoming transfer OR payment confirmation)")
    assert parse_query('"exam room"') == {"type": "term", "text": "exam room", "phrase": True}
    assert parse_query('"gdynia or świnoujście"')["phrase"] is True   # a small or is no OR


def test_parse_bare_stop_words_are_dropped_like_gmail():
    """Gmail drops a bare `or`, `and`, `the`… (probed 2026-11-01): `hello or hi` is
    hello AND hi, and only a capital OR alternates. In quotes the word counts again."""
    both = {"type": "and", "children": [{"type": "term", "text": "hello", "phrase": False},
                                        {"type": "term", "text": "hi", "phrase": False}]}
    assert parse_query("hello or hi") == both
    assert parse_query("hello AND hi") == both
    assert parse_query("hello Or the hi") == both
    assert parse_query("from:(anna and kowalska)") == parse_query("from:(anna kowalska)")
    assert parse_query("the") is None
    assert parse_query('"or"') == {"type": "term", "text": "or", "phrase": True}


def test_parse_row_8_a_quoted_phrase_remembers_it_was_quoted():
    assert parse_query('"exam notice"') == {"type": "term", "text": "exam notice", "phrase": True}


def test_parse_d13_a_single_item_is_returned_unwrapped():
    assert parse_query("order") == {"type": "term", "text": "order", "phrase": False}


def test_parse_d13_unbalanced_quotes_parens_and_braces_close_at_end_of_input():
    assert parse_query('"exam notice') == {"type": "term", "text": "exam notice", "phrase": True}
    assert parse_query("(exam notice") == {
        "type": "and",
        "children": [{"type": "term", "text": "exam", "phrase": False},
                     {"type": "term", "text": "notice", "phrase": False}],
    }
    assert parse_query("{order") == {"type": "term", "text": "order", "phrase": False}


def test_parse_d13_a_dangling_or_is_dropped_and_the_parser_never_throws():
    assert parse_query("order OR") == {"type": "term", "text": "order", "phrase": False}
    parse_query('- "( {OR )} "')              # must not raise


def test_parse_only_the_exact_token_or_is_an_operator():
    node = q("ORDER receipt")
    assert node["type"] == "and"
    assert eval_query(node, zal) is True


# ====================================================== query.test.ts: evaluation

def test_eval_row_5_both_words_are_in_the_zalando_body():
    assert eval_query(q("order receipt"), zal) is True
    assert eval_query(q("order helicopter"), zal) is False


def test_eval_row_6_7_one_alternative_is_enough():
    assert eval_query(q("order OR receipt OR invoice"), zal) is True
    assert eval_query(q("{invoice helicopter}"), zal) is False


def test_eval_row_8_a_phrase_must_occur_as_consecutive_words():
    assert eval_query(q('"exam notice"'), exam) is True
    paraphrase = msg(id="m-para", subject="Faculty news", body="A notice of the exam follows.")
    assert eval_query(q('"exam notice"'), paraphrase) is False


def test_eval_row_9_negation_removes_the_exam_issue_but_keeps_other_newsletters():
    plain = msg(id="m-nl", subject="Faculty newsletter", body="Nothing to report.")
    assert eval_query(q("newsletter -exam"), exam) is False
    assert eval_query(q("newsletter -exam"), plain) is True


def test_eval_row_9_a_negated_phrase_excludes_it_does_not_select():
    assert eval_query(q('-"exam notice"'), exam) is False
    assert eval_query(q('-"exam notice"'), zal) is True


def test_eval_row_10_the_unscoped_second_term_may_match_the_body():
    promo = msg(id="m-promo-exam", subject="Exam season deals",
                body="Please take notice of our prices.", category="promotions")
    assert eval_query(q("subject:exam notice"), promo) is True


def test_eval_row_11_parenthesised_scope_forces_both_words_into_the_subject():
    promo = msg(id="m-promo-exam", subject="Exam season deals", body="Please take notice.")
    assert eval_query(q("subject:(exam notice)"), promo) is False
    assert eval_query(q("subject:(exam notice)"), exam) is True


def test_eval_row_12_from_searches_name_and_address():
    assert eval_query(q("from:zalando OR from:amazon"), zal) is True
    assert eval_query(q("from:zalando OR from:amazon"), amz) is True
    assert eval_query(q("from:zalando OR from:amazon"), anna) is False


def test_eval_to_searches_the_recipients():
    assert eval_query(q("to:sorensen"), supMe2) is True
    assert eval_query(q("to:sorensen"), zal) is False


def test_eval_d14_matching_is_word_based_not_substring():
    ordered = msg(id="m-ordered", subject="News", body="We have ordered new chairs.")
    assert eval_query(q("order"), ordered) is False
    assert eval_query(q("ordered"), ordered) is True


def test_eval_d14_punctuation_splits_into_word_runs():
    assert eval_query(q('"zal 48213"'), zal) is True
    assert eval_query(q('"48213 zal"'), zal) is False


def test_eval_d14_unscoped_terms_search_subject_and_body_together():
    split = msg(id="m-split", subject="Varsel", body="om varmeaflæsning")
    assert eval_query(q("varsel"), split) is True
    assert eval_query(q("varmeaflæsning"), split) is True     # æ folds, and still matches itself


# ====================================================== match.test.ts: criteria

def test_match_row_15_an_empty_match_matches_everything_and_reports_no_criteria():
    trace = m({}, promo3)
    assert trace["matched"] is True
    assert trace["criteria"] == []
    assert "excludedBy" not in trace
    assert m({}, land)["matched"] is True


def test_match_row_16_or_over_address_and_display_name():
    # the app's row 16 made a comma an OR; Gmail does not (a comma is nothing), `OR` is
    assert m({"from": "zalando OR amazon"}, amz)["matched"] is True
    assert m({"from": "zalando OR amazon"}, zal)["matched"] is True
    assert m({"from": "zalando OR amazon"}, anna)["matched"] is False
    assert m({"from": "Anna"}, anna)["matched"] is True


def test_match_row_17_subject_is_a_case_insensitive_substring():
    assert m({"subject": "ORDRE"}, zal)["matched"] is True
    assert m({"subject": "ordre er"}, zal)["matched"] is True
    assert m({"subject": "faktura"}, zal)["matched"] is False


def test_match_to_matches_the_recipients():
    assert m({"to": "sorensen"}, supMe2)["matched"] is True
    assert m({"to": "sorensen"}, zal)["matched"] is False


def test_match_row_18_every_present_field_is_reported_and_one_false_field_fails():
    trace = m({"category": "promotions", "hasAttachment": True}, zal)
    assert trace["matched"] is False
    assert len(trace["criteria"]) == 2
    assert trace["criteria"][0]["field"] == "category"
    assert trace["criteria"][0]["ok"] is True
    assert trace["criteria"][1]["field"] == "hasAttachment"
    assert trace["criteria"][1]["ok"] is False
    assert trace["criteria"][1]["actual"] == "false"          # JS String(false), not 'False'


def test_match_row_19_label_is_case_insensitive_equality_over_the_snapshot_labels():
    assert m({"label": "receipts"}, amz)["matched"] is True
    assert m({"label": "Receipts"}, zal)["matched"] is False
    assert m({"label": "Recei"}, amz)["matched"] is False


def test_match_category_is_exact():
    assert m({"category": "promotions"}, zal)["matched"] is True
    assert m({"category": "primary"}, zal)["matched"] is False


def test_match_haswords_and_doesnthave_go_through_the_query_language():
    assert m({"hasWords": "order OR invoice"}, zal)["matched"] is True
    assert m({"hasWords": "order helicopter"}, zal)["matched"] is False
    assert m({"doesntHave": "helicopter"}, zal)["matched"] is True
    assert m({"doesntHave": "receipt"}, zal)["matched"] is False


def test_match_row_13_a_query_that_parses_to_null_is_an_ignored_criterion():
    assert m({"hasWords": "   "}, zal)["matched"] is True
    assert m({"doesntHave": ""}, zal)["matched"] is True
    # deviation: the TS reports a blank field as an always-true criterion, we drop it
    assert m({"hasWords": "   "}, zal)["criteria"] == []


def test_match_row_20_threadstate_ireplied_holds_for_every_message_of_the_thread():
    for message in (supA1, supMe1, supA2):
        assert m({"threadState": "iReplied"}, message)["matched"] is True
    assert m({"threadState": "iReplied"}, anna)["matched"] is False


def test_match_row_21_threadstate_unanswered_is_the_newest_is_not_mine_case():
    assert m({"threadState": "unanswered"}, anna)["matched"] is True
    assert m({"threadState": "unanswered"}, supA1)["matched"] is False


def test_match_row_22_threadstate_fromcontact_follows_the_contact_list():
    assert m({"threadState": "fromContact"}, land)["matched"] is False   # landlord is not on it
    assert m({"threadState": "fromContact"}, supA2)["matched"] is True
    assert is_from_contact(land, mailbox) is False
    assert thread_states(anna, mailbox) == {"unanswered", "fromContact"}


def test_match_all_present_fields_are_anded():
    assert m({"category": "promotions", "from": "zalando", "subject": "ordre"}, zal)["matched"] is True
    assert m({"category": "promotions", "from": "amazon", "subject": "ordre"}, zal)["matched"] is False


# ===================================================== added: Gmail's Size row

#: exactly 5 MiB, the number Gmail's own dialog writes as `5` + `MB`
FIVE_MIB = 5 * 1024 * 1024
big = msg(id="sz-big", day=-4, subject="Skan umowy", size=FIVE_MIB + 1)
small = msg(id="sz-small", day=-4, subject="Krotka wiadomosc", size=440)
exact = msg(id="sz-exact", day=-4, subject="Dokladnie tyle", size=FIVE_MIB)


def test_size_is_strict_on_both_sides_like_gmails_larger_and_smaller():
    larger = {"size": {"op": "larger", "bytes": FIVE_MIB}}
    smaller = {"size": {"op": "smaller", "bytes": FIVE_MIB}}
    assert m(larger, big)["matched"] is True
    assert m(larger, small)["matched"] is False
    assert m(smaller, small)["matched"] is True
    assert m(smaller, big)["matched"] is False
    # Gmail's larger:/smaller: exclude the boundary, and so does this
    assert m(larger, exact)["matched"] is False
    assert m(smaller, exact)["matched"] is False


def test_size_defaults_to_zero_so_an_undumped_message_is_never_larger():
    plain = msg(id="sz-none", day=-4)
    assert plain.size == 0
    assert m({"size": {"op": "larger", "bytes": 1}}, plain)["matched"] is False
    assert m({"size": {"op": "smaller", "bytes": 1}}, plain)["matched"] is True


def test_a_malformed_size_is_not_a_criterion_the_way_a_blank_string_is_not():
    for spec in (None, "", "5MB", 5, {}, {"op": "larger"}, {"bytes": 10},
                 {"op": "bigger", "bytes": 10}, {"op": "larger", "bytes": 0},
                 {"op": "larger", "bytes": -10}, {"op": "larger", "bytes": "10"},
                 {"op": "larger", "bytes": 10.5}, {"op": "larger", "bytes": True}):
        trace = m({"size": spec}, small)
        assert trace["criteria"] == [], (spec, trace)
        assert trace["matched"] is True, (spec, trace)


def test_size_sits_where_gmails_create_filter_dialog_puts_it():
    """From, To, Subject, Has the words, Doesn't have, Size, Date within, Search, Has
    attachment — then the three criteria the app adds on top of Gmail's own list."""
    assert MATCH_FIELDS == ("from", "to", "subject", "hasWords", "doesntHave", "size",
                            "dateWithin", "searchIn", "hasAttachment", "category", "label",
                            "threadState")


def test_the_size_trace_reads_as_a_sentence_not_as_a_dict():
    trace = m({"size": {"op": "larger", "bytes": FIVE_MIB}}, big)
    assert trace["criteria"] == [{"field": "size", "expected": "larger than 5242880 B",
                                  "actual": str(FIVE_MIB + 1), "ok": True}], trace
    assert m({"size": {"op": "smaller", "bytes": 440}}, small)["criteria"][0]["expected"] == (
        "smaller than 440 B")


def test_size_is_anded_with_the_other_criteria_and_applies_agrees():
    form = {"subject": "umowy", "size": {"op": "larger", "bytes": FIVE_MIB}}
    for message in (big, small, exact):
        assert applies(form, [], message, mailbox) == m(form, message)["matched"], message
    assert applies(form, [], big, mailbox) is True
    assert applies(form, [], small, mailbox) is False


# ============================================ added: Gmail's Date within and Search

#: 2026-09-08 is NOW's calendar day (09:00 UTC); DAY_START is its midnight UTC.
DAY_START = NOW - 9 * 3_600_000


def within(days, date="2026-09-08"):
    return {"dateWithin": {"days": days, "date": date}}


def test_date_within_is_whole_utc_days_either_side_of_the_date():
    on_day = msg(id="dw-0", received_at=DAY_START)
    last_ms = msg(id="dw-1", received_at=DAY_START + 2 * DAY_MS - 1)   # end of the day after
    too_late = msg(id="dw-2", received_at=DAY_START + 2 * DAY_MS)
    first_ms = msg(id="dw-3", received_at=DAY_START - DAY_MS)          # start of the day before
    too_early = msg(id="dw-4", received_at=DAY_START - DAY_MS - 1)
    assert [m(within(1), x)["matched"] for x in (on_day, last_ms, too_late, first_ms,
                                                 too_early)] == [True, True, False, True, False]
    assert m(within(7), msg(id="dw-5", day=-7))["matched"] is True
    assert m(within(7), msg(id="dw-6", day=-8))["matched"] is False
    assert m(within(365, "2027-09-08"), msg(id="dw-7", day=-1))["matched"] is False
    # a message the dump has no date for is never "within" anything
    assert m(within(3650, "1970-01-02"), msg(id="dw-8", received_at=0))["matched"] is False


def test_date_within_months_are_calendar_months_like_gmail():
    """Gmail's box for "1 month of 2026/09/15" reads after:2026/8/15 before:2026/10/16 (read
    off it 2026-11-09): a calendar month either side, both ends inclusive — not 30 days."""
    month = {"dateWithin": {"months": 1, "date": "2026-09-15"}}
    aug15, oct16 = DAY_START - 24 * DAY_MS, DAY_START + 38 * DAY_MS     # from 2026-09-08
    assert m(month, msg(id="dw-m1", received_at=aug15))["matched"] is True
    assert m(month, msg(id="dw-m2", received_at=aug15 - 1))["matched"] is False
    assert m(month, msg(id="dw-m3", received_at=oct16 - 1))["matched"] is True
    assert m(month, msg(id="dw-m4", received_at=oct16))["matched"] is False
    assert m(month, msg(id="dw-m5"))["criteria"][0]["expected"] == "within 1 month of 2026-09-15"
    # the 31st clamps to a shorter month; a year is twelve months
    assert m({"dateWithin": {"months": 1, "date": "2026-03-31"}}, msg(id="dw-m6", received_at=DAY_START - 192 * DAY_MS))["matched"] is True   # 2026-02-28
    assert m({"dateWithin": {"months": 1, "date": "2026-03-31"}}, msg(id="dw-m7", received_at=DAY_START - 193 * DAY_MS))["matched"] is False  # 2026-02-27
    # days and months together, or neither, is not a criterion
    for spec in ({"months": 1, "days": 7, "date": "2026-09-15"}, {"months": 0, "date": "2026-09-15"},
                 {"months": 121, "date": "2026-09-15"}, {"months": "1", "date": "2026-09-15"}):
        assert m({"dateWithin": spec}, msg(id="dw-m8"))["criteria"] == [], spec


def test_date_within_needs_a_real_date_and_sane_days_to_be_a_criterion():
    x = msg(id="dw-9", day=-100)
    for spec in (None, "", {}, {"days": 1}, {"days": 1, "date": None}, {"days": 1, "date": ""},
                 {"days": 1, "date": "2026-02-30"}, {"days": 1, "date": "20260908"},
                 {"days": 1, "date": "08.09.2026"}, {"days": 1, "date": 20260908},
                 {"days": 0, "date": "2026-09-08"}, {"days": 3651, "date": "2026-09-08"},
                 {"days": True, "date": "2026-09-08"}, {"days": 1.0, "date": "2026-09-08"},
                 {"days": "7", "date": "2026-09-08"}, "within 7 days"):
        trace = m({"dateWithin": spec}, x)
        assert trace["criteria"] == [] and trace["matched"] is True, (spec, trace)


def test_date_within_trace_reads_as_a_sentence():
    trace = m(within(7, "2026-09-10"), msg(id="dw-10"))
    assert trace["criteria"] == [{"field": "dateWithin", "expected": "within 7 days of 2026-09-10",
                                  "actual": "2026-09-08", "ok": True}], trace
    assert m(within(1), msg(id="dw-11"))["criteria"][0]["expected"] == "within 1 day of 2026-09-08"


def test_search_in_reads_the_system_labels_flags_and_tabs():
    inbox = msg(id="si-1", system=frozenset({"inbox", "important"}), read=False, starred=True)
    sent = msg(id="si-2", system=frozenset({"sent"}), category="social", labels=["Faktury"])
    draft = msg(id="si-3", system=frozenset({"draft"}), category="forums")
    for where, hits in (("inbox", {"si-1"}), ("sent", {"si-2"}), ("drafts", {"si-3"}),
                        ("starred", {"si-1"}), ("read", {"si-2", "si-3"}), ("unread", {"si-1"}),
                        ("social", {"si-2"}), ("forums", {"si-3"}), ("promotions", set()),
                        ("updates", set()), ("label:faktury", {"si-2"}), ("label:Fak", set()),
                        ("chats", set()), ("spam", set()), ("trash", set()), ("nonsense", set())):
        got = {x.id for x in (inbox, sent, draft) if m({"searchIn": where}, x)["matched"]}
        assert got == hits, (where, got)


def test_all_mail_and_anywhere_are_not_criteria():
    for where in ("all", "anywhere", "", "  ", None):
        assert m({"searchIn": where}, zal)["criteria"] == [], where


def test_date_and_search_sit_between_size_and_attachment():
    form = {"hasAttachment": False, "searchIn": "read", "category": "promotions",
            "dateWithin": {"days": 30, "date": "2026-09-01"}, "size": {"op": "smaller", "bytes": 9}}
    assert [c["field"] for c in m(form)["criteria"]] == ["hasAttachment", "searchIn", "category",
                                                          "dateWithin", "size"]   # insertion order
    ordered = {f: form[f] for f in MATCH_FIELDS if f in form}
    assert [c["field"] for c in m(ordered)["criteria"]] == ["size", "dateWithin", "searchIn",
                                                             "hasAttachment", "category"]
    assert m(ordered)["matched"] is True


def test_system_defaults_to_empty_so_old_constructors_keep_working():
    assert msg(id="si-4").system == frozenset()
    assert m({"searchIn": "inbox"}, msg(id="si-5"))["matched"] is False


# ==================================================== match.test.ts: exceptions

def test_exception_row_23_a_starred_message_is_excluded_and_the_trace_says_which():
    starred = msg(id="m-star", day=-5, starred=True, category="promotions")
    trace = match_message({"category": "promotions"}, [{"kind": "starred"}], starred, mailbox)
    assert trace["matched"] is False
    assert trace["excludedBy"] == {"kind": "starred"}


def test_exception_every_kind_excludes():
    assert match_message({}, [{"kind": "fromContact"}], supA2, mailbox)["matched"] is False
    assert match_message({}, [{"kind": "hasWords", "words": "invoice OR receipt"}],
                         zal, mailbox)["matched"] is False
    assert match_message({}, [{"kind": "hasLabel", "label": "Receipts"}],
                         amz, mailbox)["matched"] is False
    assert match_message({}, [{"kind": "unread"}], anna, mailbox)["matched"] is False
    assert match_message({}, [{"kind": "isList"}], list_fx, mailbox)["matched"] is False
    with_file = msg(id="m-file", day=-5, has_attachment=True)
    assert match_message({}, [{"kind": "hasAttachment"}], with_file, mailbox)["matched"] is False


def test_exception_that_does_not_hold_changes_nothing():
    trace = match_message({"category": "promotions"},
                          [{"kind": "starred"}, {"kind": "fromContact"}], zal, mailbox)
    assert trace["matched"] is True
    assert "excludedBy" not in trace


# ========================================= match.test.ts: the baseline set (D6)

def test_baseline_row_24_trashed_mail_is_excluded_although_it_matches():
    ids = [x.id for x in matching_messages({"category": "promotions"}, [], mailbox)]
    assert "fix-zal-1" in ids
    assert "fix-promo-3" in ids
    assert "fix-trash-1" not in ids


def test_baseline_deleted_mail_is_excluded_too_archived_mail_is_not():
    gone = msg(id="m-gone", day=-6, category="promotions", location="deleted")
    filed = msg(id="m-filed", day=-6, category="promotions", location="archive")
    ids = [x.id for x in matching_messages({"category": "promotions"}, [], box([gone, filed]))]
    assert ids == ["m-filed"]


def test_baseline_is_sorted_by_received_at_then_id_and_stops_at_at():
    later = msg(id="m-b", day=-5, category="promotions")
    earlier = msg(id="m-a", day=-5, category="promotions")
    oldest = msg(id="m-z", day=-25, category="promotions")
    future = msg(id="m-future", day=5, category="promotions")
    scrambled = box([later, future, oldest, earlier])
    # the TS default `at` is the simulated now; a real dump has none, so it is explicit
    assert [x.id for x in matching_messages({"category": "promotions"}, [], scrambled, day(0))] == [
        "m-z", "m-a", "m-b"]
    assert [x.id for x in matching_messages({"category": "promotions"}, [], scrambled, day(-10))] == [
        "m-z"]
    # deviation: at=None is no bound at all, so a future arrival is kept
    assert [x.id for x in matching_messages({"category": "promotions"}, [], scrambled)] == [
        "m-z", "m-a", "m-b", "m-future"]


def test_baseline_applies_exceptions_as_well_as_the_match():
    ids = [x.id for x in matching_messages({"category": "promotions"},
                                           [{"kind": "hasWords", "words": "receipt"}], mailbox)]
    assert "fix-zal-1" not in ids
    assert "fix-promo-3" in ids


def test_applies_is_the_traceless_twin_of_match_message():
    for message in (zal, amz, anna, land, list_fx, supA1, supMe1, supA2, supMe2, promo3):
        for match, exceptions in (({}, []),
                                  ({"category": "promotions"}, []),
                                  ({"from": "zalando"}, [{"kind": "starred"}]),
                                  ({"hasWords": "order", "threadState": "iReplied"}, [])):
            assert (applies(match, exceptions, message, mailbox)
                    == match_message(match, exceptions, message, mailbox)["matched"]), message


# ================================================ added: the parse shape as JSON

#: query → exactly what JSON.stringify(parseQuery(query)) gives in the app, sorted keys.
TS_SHAPES = [
    ("order", '{"phrase": false, "text": "order", "type": "term"}'),
    ('"exam notice"', '{"phrase": true, "text": "exam notice", "type": "term"}'),
    ("order receipt",
     '{"children": [{"phrase": false, "text": "order", "type": "term"}, '
     '{"phrase": false, "text": "receipt", "type": "term"}], "type": "and"}'),
    ("order OR receipt OR invoice",
     '{"children": [{"phrase": false, "text": "order", "type": "term"}, '
     '{"phrase": false, "text": "receipt", "type": "term"}, '
     '{"phrase": false, "text": "invoice", "type": "term"}], "type": "or"}'),
    ("{order receipt}",
     '{"children": [{"phrase": false, "text": "order", "type": "term"}, '
     '{"phrase": false, "text": "receipt", "type": "term"}], "type": "or"}'),
    ("newsletter -exam",
     '{"children": [{"phrase": false, "text": "newsletter", "type": "term"}, '
     '{"child": {"phrase": false, "text": "exam", "type": "term"}, "type": "not"}], "type": "and"}'),
    ('-"exam notice"',
     '{"child": {"phrase": true, "text": "exam notice", "type": "term"}, "type": "not"}'),
    ("subject:exam notice",
     '{"children": [{"phrase": false, "scope": "subject", "text": "exam", "type": "term"}, '
     '{"phrase": false, "text": "notice", "type": "term"}], "type": "and"}'),
    ("subject:(exam notice)",
     '{"children": [{"phrase": false, "scope": "subject", "text": "exam", "type": "term"}, '
     '{"phrase": false, "scope": "subject", "text": "notice", "type": "term"}], "type": "and"}'),
    ("from:zalando OR from:amazon",
     '{"children": [{"phrase": false, "scope": "from", "text": "zalando", "type": "term"}, '
     '{"phrase": false, "scope": "from", "text": "amazon", "type": "term"}], "type": "or"}'),
    ("w x OR y z",
     '{"children": [{"phrase": false, "text": "w", "type": "term"}, '
     '{"children": [{"phrase": false, "text": "x", "type": "term"}, '
     '{"phrase": false, "text": "y", "type": "term"}], "type": "or"}, '
     '{"phrase": false, "text": "z", "type": "term"}], "type": "and"}'),
]


def test_parse_shape_serialises_exactly_like_the_typescript():
    for text, expected in TS_SHAPES:
        got = json.dumps(parse_query(text), sort_keys=True)
        assert got == expected, f"{text!r}\n  got      {got}\n  expected {expected}"
    # the `scope` key exists only when a scope was written — never as an explicit null
    assert "scope" not in json.dumps(parse_query("order receipt"))


# ================================= added: Gmail's words, probed on the test account 2026-10-31

def test_words_are_whole_unicode_runs_and_keep_their_diacritics():
    order = msg(id="pl-1", subject="Potwierdzenie", body="Potwierdzenie zamówienia")
    assert words("Łódź zamówienie 8812") == ["łódź", "zamówienie", "8812"]   # the TS gives zam/wienie
    assert eval_query(q("zamówienia"), order) is True
    assert eval_query(q("zamowienia"), order) is False     # Gmail: from:wisniewska finds no Wiśniewska
    assert eval_query(q("zamówienie"), order) is False     # and no stemming either


def test_the_from_box_matches_whole_words_of_name_and_address():
    ola = msg(id="g-1", frm=("Ola Wiśniewska", "ola.w@mailbox.example"))
    echo = msg(id="g-2", frm=("Echo Labs", "news@echolabs.example"))
    assert m({"from": "ola"}, ola)["matched"] is True
    assert m({"from": "ola"}, echo)["matched"] is False            # no substring: Gmail from:ola = 49
    assert m({"from": "ola.w@mailbox.example"}, ola)["matched"] is True
    assert m({"from": "mailbox.example"}, ola)["matched"] is True  # a.b is the run of words a b
    assert m({"from": "wisniewska"}, ola)["matched"] is False
    assert m({"from": "Wiśniewska"}, ola)["matched"] is True


def test_the_from_box_is_the_query_language_or_binds_neighbours_comma_is_nothing():
    anna = msg(id="g-3", frm=("Anna Kowalska", "anna.kowalska@mailbox.example"))
    jonas = msg(id="g-4", frm=("Jonas Berg", "jonas.berg@mailbox.example"))
    both = '"anna kowalska" OR "jonas berg"'
    assert m({"from": both}, anna)["matched"] and m({"from": both}, jonas)["matched"]
    loose = "anna kowalska OR jonas berg"                          # anna AND (kowalska OR jonas) AND berg
    assert not m({"from": loose}, anna)["matched"] and not m({"from": loose}, jonas)["matched"]
    comma = "anna kowalska, jonas berg"                            # four words, all required
    assert not m({"from": comma}, anna)["matched"] and not m({"from": comma}, jonas)["matched"]
    assert m({"subject": "invoice OR receipt"}, msg(id="g-5", subject="Your receipt"))["matched"] is True


def test_has_the_words_reads_the_from_header_but_not_to():
    tw = msg(id="g-6", frm=("Tech Weekly", "hello@techweekly.example"), subject="Issue 12",
             body="This week in tech", to=["me@mailbox.example"])
    assert eval_query(q("hello"), tw) is True        # Gmail: `hello` finds hello@techweekly.example
    assert eval_query(q("techweekly"), tw) is True
    assert eval_query(q("mailbox"), tw) is False     # Gmail: `mailbox` is 842, not 13 000


# ================================================== added: the funnel's field order

def test_funnel_criteria_follow_the_insertion_order_of_the_match_dict():
    trace = match_message({"category": "promotions", "from": "zalando"}, [], zal, mailbox)
    assert [c["field"] for c in trace["criteria"]] == ["category", "from"]
    assert trace["criteria"][0]["field"] == "category"
    reversed_ = match_message({"from": "zalando", "category": "promotions"}, [], zal, mailbox)
    assert [c["field"] for c in reversed_["criteria"]] == ["from", "category"]


# ================================================== added: robustness, not semantics

def test_parse_deep_nesting_is_dropped_instead_of_blowing_the_stack():
    """The docstring promises the parser never throws — that has to hold for `(`*500."""
    for text in ("(" * 500 + "faktura" + ")" * 500, "-" * 500 + "faktura",
                 "{" * 500 + "a", "from:" * 500 + "zalando"):
        parse_query(text)                            # no RecursionError
    # a plausible depth still parses normally
    assert parse_query("(" * 20 + "faktura" + ")" * 20) == q("faktura")


def test_word_split_follows_javascript_whitespace_not_pythons():
    """U+FEFF is whitespace to JS only; U+0085 and U+001C–U+001F to Python only."""
    assert words("a\ufeffb") == ["a", "b"]           # Python alone would say "ab"
    # \x85 does not split in JS, so both words must occur as a consecutive run
    body = msg(id="ws-1", subject="", body="alpha beta")
    assert eval_query(q("alpha\x85beta"), body) is True
    assert eval_query(q("beta\x85alpha"), body) is False
    # a lone U+FEFF is whitespace, so the query holds no term at all (TS: null)
    assert parse_query("\ufeff") is None


def test_threadstate_trace_lists_the_states_in_the_typescript_order():
    """match.ts joins the Set in insertion order: unanswered, iReplied, fromContact."""
    assert m({"threadState": "iReplied"}, supA2)["criteria"][0]["actual"] == "iReplied, fromContact"
    assert m({"threadState": "unanswered"}, anna)["criteria"][0]["actual"] == "unanswered, fromContact"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
