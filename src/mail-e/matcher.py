#!/usr/bin/env python3
"""Gmail-like matching over the dumped mailbox — a port of lookahead's domain engine.

    from matcher import Mailbox, Msg, matching_messages, parse_query
    hits = matching_messages({"from": "zalando", "category": "promotions"}, [], mailbox)

Self-check: python3 test_matcher.py

Ported function by function from lookahead/src/domain/query.ts and match.ts, so the
live counts the browser extension shows are the same numbers the mail-E app (working
name Lookahead in the course note) would show. The semantics-table row numbers in
the comments (row 5 … row 24) point at
lookahead/src/domain/SEMANTICS.md.

The "has the words" language (D13/D14):

    bare words         implicit AND
    OR / {a b}         alternation, binding tighter than implicit AND
    "quoted phrase"    consecutive words
    -term              negation
    from: to: subject: scope the *next* term only, or a parenthesised group

The parser never throws: unbalanced `"`, `(` and `{` close at end of input, a dangling
`OR` is dropped, and nesting deeper than `_MAX_DEPTH` is dropped rather than recursed
into (a pasted run of `(` must not become a RecursionError).

Deviations from the TypeScript, each one checked against Gmail's own search over the
13 000-message test account on 2026-10-31 (`messages.list(q=…)`, paged and counted):

* **No diacritic folding.** Gmail finds 'wiśniewska' for `wiśniewska` and nothing for
  `wisniewska`; words are maximal Unicode alphanumeric runs of the lower-cased text, so
  'zamówienie' is one word and only `zamówienie` finds it. Not stemming either: `invoice`
  does not find 'invoices'.
* **The From / To / Subject boxes are the same query language, scoped.** Gmail matches
  whole words, not substrings (`from:kowal` finds no Kowalska, `from:ola` no 'echolabs'),
  `a.b@c.d` is the run of words a b c d, `OR` binds only its two neighbours and a comma
  is nothing: `from:(anna kowalska OR jonas berg)` is anna AND (kowalska OR jonas) AND
  berg — 0 — while `from:("anna kowalska" OR "jonas berg")` is the 193 one means.
* **"Has the words" also searches the From header** (name and address), not To:
  `hello` finds hello@techweekly.example, `newsletter` finds newsletter@dailybrief.example.
* **Bare stop words are dropped** (`STOP_WORDS`, probed 2026-11-01): `hello or hi` and
  `hello and hi` are both hello AND hi; only a capital `OR` alternates. In quotes they
  count again.
* **Quotes around a run that holds an `OR` are dropped** (probed 2026-11-01):
  `"gdynia OR świnoujście"` counts like `gdynia OR świnoujście`, and `"incoming transfer
  OR payment confirmation"` like the unquoted run — 0, not the two phrases.

Two smaller notes: `matching_messages(at=None)` means *no* upper time bound (the TS
default is the mailbox's simulated `now`, which a real dump does not have), and a blank
criterion string is dropped instead of being reported as an always-true criterion —
the extension sends empty inputs on every keystroke.
"""
import calendar
import datetime as dt
import functools
import re
import sys

# ----------------------------------------------------------------- folding (D14+)

_WORD_RX = re.compile(r"[^\W_]+")      # Unicode letters and digits; `_` splits like Gmail

# Bare words Gmail's search drops (probed 2026-11-01 with `from:(anna <w> kowalska)`: the
# count stays at `from:(anna kowalska)` for these, falls to 0 for 'but', 'if', 'not',
# 'no', 'will', 'has', 'you', 'me', 'my', 'we', 'all', 'any', 'subject'…). So `hello or
# hi` is hello AND hi, `exam AND room` is exam AND room, and only a capital `OR` alternates.
# In quotes a stop word is a word again: `from:(anna "or" kowalska)` is 0.
STOP_WORDS = frozenset("a an and are as at be by for from i in is it of on or that the "
                       "this to was with what which who how about".split())


def fold(s):
    """Lower-case only — Gmail keeps diacritics (see the module docstring)."""
    return s.lower()


def words(s):
    """Maximal alphanumeric runs of the lower-cased text (D14)."""
    return _WORD_RX.findall(fold(s))


@functools.lru_cache(maxsize=1024)
def _needle(text):
    """The words of a query term — the same term is tested against every message."""
    return tuple(words(text))


# --------------------------------------------------------------------- tokenizer

_BREAK = re.compile(r"[\s(){}\"]")
# `-` negates whatever atom follows it — a word, a "phrase", a (group), {a b}.
_NO_NEGATE = re.compile(r"[\s)}]")
_SCOPED = re.compile(r"^(from|to|subject):(.*)$", re.I)

# JS and Python disagree about exactly six characters: U+FEFF is whitespace to JS but a
# word character to Python, U+0085 and U+001C–U+001F the other way round. Rewriting them
# on the way in keeps the token split identical to the TS — NUL is a word character to
# both, and `words()` drops it like any other non-alphanumeric.
_JS_SPACE = str.maketrans({"﻿": " ", "\x85": "\x00", "\x1c": "\x00",
                           "\x1d": "\x00", "\x1e": "\x00", "\x1f": "\x00"})


def _tokenize(q):
    q = q.translate(_JS_SPACE)
    out, i, n = [], 0, len(q)
    while i < n:
        c = q[i]
        if c.isspace():
            i += 1
        elif c in "(){}":
            out.append((c,))
            i += 1
        elif c == '"':
            i += 1
            start = i
            while i < n and q[i] != '"':
                i += 1
            text = q[start:i]
            if i < n:
                i += 1                      # closing quote (absent = closes at end of input)
            if "OR" in text.split():
                # Gmail drops the quotes around a run that holds an OR: `"gdynia OR
                # świnoujście"` counts like `(gdynia OR świnoujście)` (probed 2026-11-01);
                # the group keeps a `subject:` in front of it over the whole run
                out.append(("(",))
                for w in text.split():
                    _push_word(out, w)
                out.append((")",))
            else:
                out.append(("phrase", text))
        elif c == "-" and i + 1 < n and not _NO_NEGATE.match(q[i + 1]):
            out.append(("not",))
            i += 1
        else:
            start = i
            while i < n and not _BREAK.match(q[i]):
                i += 1
            _push_word(out, q[start:i])
    return out


def _push_word(out, word):
    """A bare word, possibly carrying a `from:`/`to:`/`subject:` prefix."""
    rest = word
    while True:
        scoped = _SCOPED.match(rest)
        if not scoped:
            break
        out.append(("scope", scoped.group(1).lower()))
        rest = scoped.group(2)
    if rest == "OR":
        out.append(("or",))
    elif rest and fold(rest) not in STOP_WORDS:
        out.append(("word", rest))


# ------------------------------------------------------------------------ parser

def _term(text, phrase, scope=None):
    node = {"type": "term", "text": text, "phrase": phrase}
    if scope:
        node["scope"] = scope                # the key exists only when scoped
    return node


def _with_scope(node, scope=None):
    """Push a scope down onto every term of an already-parsed group."""
    if not scope:
        return node
    if node["type"] == "term":
        return node if node.get("scope") else {**node, "scope": scope}
    if node["type"] == "not":
        return {"type": "not", "child": _with_scope(node["child"], scope)}
    return {"type": node["type"], "children": [_with_scope(c, scope) for c in node["children"]]}


def _group(children, type_):
    if not children:
        return None
    if len(children) == 1:
        return children[0]
    return {"type": type_, "children": children}


#: Nesting deeper than this is dropped rather than recursed into — "never throws" has to
#: survive `"(" * 500` too, and no query a person writes is 100 groups deep.
_MAX_DEPTH = 100


def parse_query(text):
    """Parse `text` into a tree, or None when it holds no usable term.

    A single top-level item is returned unwrapped (D13).
    """
    toks = _tokenize(text)
    i = 0

    def kind():
        return toks[i][0] if i < len(toks) else None

    def atom(scope=None, depth=0):
        """One atom: word, phrase, negation, scope, `( … )` or `{ … }`."""
        nonlocal i
        if i >= len(toks):
            return None
        tok = toks[i]
        i += 1                               # always consumes — the loops below rely on it
        if depth > _MAX_DEPTH:
            return None                      # absurd nesting, dropped, not a RecursionError
        if tok[0] == "word":
            return _term(tok[1], False, scope)
        if tok[0] == "phrase":
            return _term(tok[1], True, scope)
        if tok[0] == "not":
            child = atom(scope, depth + 1)
            return {"type": "not", "child": child} if child else None
        if tok[0] == "scope":
            return atom(tok[1], depth + 1)
        if tok[0] == "(":
            inner = sequence(")", depth + 1)
            if kind() == ")":
                i += 1
            return _with_scope(inner, scope) if inner else None
        if tok[0] == "{":
            alts = []
            while i < len(toks) and toks[i][0] != "}":
                a = atom(scope, depth + 1)
                if a:
                    alts.append(a)
            if kind() == "}":
                i += 1
            return _group(alts, "or")
        return None                          # stray OR / ) / } — dropped

    def alternation(depth=0):
        """`a OR b OR c` — alternation binds tighter than implicit AND."""
        nonlocal i
        first = atom(None, depth)
        if not first:
            return None
        alts = [first]
        while kind() == "or":
            i += 1
            following = atom(None, depth)
            if not following:
                break                        # dangling OR
            alts.append(following)
        return _group(alts, "or")

    def sequence(stop=None, depth=0):
        """Implicit AND of alternations until `stop` (or end of input)."""
        items = []
        while i < len(toks) and toks[i][0] != stop:
            item = alternation(depth)
            if item:
                items.append(item)
        return _group(items, "and")

    return sequence()


# -------------------------------------------------------------------- evaluation

def _contains_run(hay, needle):
    """True when `needle`'s words occur as a consecutive run inside `hay`."""
    n = len(needle)
    if n == 0:
        return True
    for i in range(len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return True
    return False


def eval_query(node, msg):
    """Token-based, case-insensitive evaluation over subject + body (D14)."""
    kind = node["type"]
    if kind == "and":
        return all(eval_query(c, msg) for c in node["children"])
    if kind == "or":
        return any(eval_query(c, msg) for c in node["children"])
    if kind == "not":
        return not eval_query(node["child"], msg)
    needle = _needle(node["text"])
    seq, uniq = msg.index(node.get("scope"))
    if len(needle) == 1:
        return needle[0] in uniq             # the common case: one set lookup
    # a phrase whose rarest word is absent cannot be a run — cheap gate on the O(n) walk
    return all(w in uniq for w in needle) and _contains_run(seq, needle)


# ----------------------------------------------------------------------- mailbox

class Msg:
    """One message plus the folded indexes the query language searches.

    `to` is the To: addresses only — parity with the app's `Message.to`; Cc is
    deliberately not part of matching.
    """

    __slots__ = ("id", "thread_id", "from_name", "from_email", "to", "subject", "body",
                 "received_at", "category", "labels", "starred", "read", "has_attachment",
                 "is_from_me", "is_list", "is_auto", "kind", "location", "size", "system",
                 "_index")

    def __init__(self, id, thread_id, from_name, from_email, to, subject, body, received_at,
                 category, labels, starred, read, has_attachment, is_from_me, is_list,
                 is_auto, kind, location, size=0, system=frozenset()):
        self.id, self.thread_id = id, thread_id
        self.from_name, self.from_email = from_name, from_email
        self.to, self.subject, self.body = to, subject, body
        self.received_at, self.category, self.labels = received_at, category, labels
        self.starred, self.read, self.has_attachment = starred, read, has_attachment
        self.is_from_me, self.is_list, self.is_auto = is_from_me, is_list, is_auto
        self.kind, self.location = kind, location
        self.size = size                     # RFC822.SIZE in bytes; 0 when the dump has none
        # Gmail's system labels, lower-case and without the backslash: inbox, sent, draft,
        # starred, important — what Gmail's "Search: Inbox / Sent Mail / …" listbox reads
        self.system = system
        # word indexes, built once: every box is a scoped query over one of them. Gmail's
        # plain search reads the From header too, but not To (probed 2026-10-31).
        self._index = {scope: _pair(text) for scope, text in (
            (None, f"{from_name} {from_email}\n{subject}\n{body}"),
            ("subject", subject),
            ("from", f"{from_name} {from_email}"),
            ("to", " ".join(to)),
        )}

    def index(self, scope=None):
        """`(word tuple, word set)` for a query scope — a set so one word is O(1)."""
        return self._index[scope]

    def __repr__(self):
        return f"<Msg {self.id} {self.from_email} {self.subject[:40]!r}>"


def _pair(text):
    # interned: the whole dump shares one vocabulary, which is ~70 MB of it
    ws = tuple(map(sys.intern, words(text)))
    return ws, frozenset(ws)


def _by_arrival(msg):
    """Ascending by `(received_at, id)` — the engine's canonical message order."""
    return (msg.received_at, msg.id)


class Mailbox:
    """The messages, plus the set of known contacts `fromContact` is read off."""

    def __init__(self, messages, contacts):
        self.messages = messages
        self.contacts = {c.lower() for c in contacts}
        self.threads = {}
        for msg in messages:
            self.threads.setdefault(msg.thread_id, []).append(msg)
        for thread in self.threads.values():
            thread.sort(key=_by_arrival)


def is_from_contact(msg, mailbox):
    """True when the sender is a *known* contact (the landlord deliberately is not)."""
    return msg.from_email.lower() in mailbox.contacts


def thread_states(msg, mailbox):
    """The thread states that currently hold for `msg` (rows 20–22)."""
    thread = mailbox.threads.get(msg.thread_id) or [msg]
    newest = thread[-1]
    i_replied = any(m.is_from_me for m in thread)
    states = set()
    if not newest.is_from_me and not i_replied:
        states.add("unanswered")
    if i_replied:
        states.add("iReplied")
    if is_from_contact(msg, mailbox):
        states.add("fromContact")
    return states


# ---------------------------------------------------------------- match criteria

#: Gmail's search-options dialog, in its own order, then the three the app adds. The
#: panel only offers Gmail's nine; category/label/threadState stay for rules.py's
#: `category:` / `label:` mapping and for the app's own Match blocks. `dateWithin` and
#: `searchIn` are *search* options: Gmail drops both when Create filter is clicked, so
#: serve.py also counts the match without them (SEARCH_ONLY).
MATCH_FIELDS = ("from", "to", "subject", "hasWords", "doesntHave", "size", "dateWithin",
                "searchIn", "hasAttachment", "category", "label", "threadState")
SEARCH_ONLY = ("dateWithin", "searchIn")
DAY_MS = 86_400_000


def _present_fields(match):
    """Present criteria, in the order the author wrote them (dicts keep it).

    Deviation from the TS: a blank string is not a criterion. The builder sends every
    input on every keystroke, and an empty box has narrowed nothing.
    """
    return [k for k in match if k in MATCH_FIELDS and _present(k, match[k])]


def _present(field, value):
    if field == "size":
        return _size_spec(value) is not None
    if field == "dateWithin":
        return _date_spec(value) is not None
    if field == "searchIn":
        # All Mail is no restriction; Mail & Spam & Trash only adds what the dump lacks
        return not _blank(value) and value not in ("all", "anywhere")
    return not _blank(value)


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _size_spec(value):
    """`{'op': 'larger'|'smaller', 'bytes': int > 0}`, else None — anything else is no
    more a criterion than a blank string is."""
    if not isinstance(value, dict) or value.get("op") not in ("larger", "smaller"):
        return None
    n = value.get("bytes")
    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        return None
    return value


_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@functools.lru_cache(maxsize=256)
def _day_start(date):
    """Midnight UTC of `YYYY-MM-DD` in epoch ms, or None for anything else (2026-02-30)."""
    if not _ISO_DAY.match(date):
        return None
    try:
        day = dt.date.fromisoformat(date)
    except ValueError:
        return None
    return int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.UTC).timestamp() * 1000)


def _count(n, top):
    return not isinstance(n, bool) and isinstance(n, int) and 1 <= n <= top


def _add_months(day, n):
    """The same day of the month `n` months away, clamped to that month's length."""
    m = day.month - 1 + n
    y, m = day.year + m // 12, m % 12 + 1
    return day.replace(year=y, month=m, day=min(day.day, calendar.monthrange(y, m)[1]))


def _date_spec(value):
    """Gmail's Date within row as `(start ms, end ms)` — the first whole UTC day and the
    one after the last — else None. The row is `{date, days}` or `{date, months}`.

    Gmail's search box shows what the listbox means (read off it 2026-11-09): "2 weeks of
    2026/09/15" is `after:2026/9/1 before:2026/9/30`, both ends inclusive; "1 month" is a
    calendar month either side, `after:2026/8/15 before:2026/10/16`, not 30 days. Only a
    real calendar date makes it a criterion: the listbox always shows "1 day", and counting
    a lagging dump against "today ± 1 day" would read 0 by default.
    """
    if not isinstance(value, dict):
        return None
    days, months = value.get("days"), value.get("months")
    if not (_count(days, 3650) ^ _count(months, 120)):          # exactly one span
        return None
    date = value.get("date")
    if not isinstance(date, str) or _day_start(date) is None:   # a list is unhashable
        return None
    day = dt.date.fromisoformat(date)
    first, last = ((day - dt.timedelta(days=days), day + dt.timedelta(days=days)) if days
                   else (_add_months(day, -months), _add_months(day, months)))
    return _day_start(first.isoformat()), _day_start((last + dt.timedelta(days=1)).isoformat())


#: Gmail's "Search:" listbox → the message fact it reads. Chats, Spam and Trash are not
#: here on purpose: IMAP's \All holds none of them and the live set excludes trash.
_SEARCH_IN = {
    "inbox": lambda m: "inbox" in m.system,
    "sent": lambda m: "sent" in m.system,
    "drafts": lambda m: "draft" in m.system,
    "starred": lambda m: m.starred,
    "read": lambda m: m.read,
    "unread": lambda m: not m.read,
    **{c: (lambda m, c=c: m.category == c) for c in ("social", "promotions", "updates", "forums")},
}


def _searched_in(where, msg):
    if where.startswith("label:"):
        return _has_label(where[6:], msg)
    test = _SEARCH_IN.get(where)
    return bool(test and test(msg))            # chats / spam / trash / unknown: never


def _scoped_ok(spec, scope, msg):
    """A From / To / Subject box: the query language over that header only — whole words,
    `OR` between neighbours, quotes for a run, a comma is nothing (Gmail, probed 2026-10-31)."""
    node = _query(spec)
    return eval_query(_with_scope(node, scope), msg) if node else True


def _has_label(label, msg):
    """Case-insensitive equality, not substring (row 19)."""
    wanted = fold(label)
    return any(fold(l) == wanted for l in msg.labels)


# Parsed queries, keyed by source text: the builder hands us a new string on every
# keystroke and every message would otherwise re-parse it. Capped, dropped wholesale.
_QUERY_CACHE = {}
_QUERY_CACHE_LIMIT = 256


def _query(text):
    """Parsed once per query string; None when the query holds no term."""
    if text in _QUERY_CACHE:
        return _QUERY_CACHE[text]
    node = parse_query(text)
    if len(_QUERY_CACHE) >= _QUERY_CACHE_LIMIT:
        _QUERY_CACHE.clear()
    _QUERY_CACHE[text] = node
    return node


def _field_ok(field, match, msg, mailbox):
    if field in ("from", "to", "subject"):
        return _scoped_ok(match[field], field, msg)
    if field == "hasWords":
        node = _query(match["hasWords"])
        return eval_query(node, msg) if node else True
    if field == "doesntHave":
        node = _query(match["doesntHave"])
        return not eval_query(node, msg) if node else True
    if field == "size":
        spec = match["size"]
        # strict, like Gmail's own larger: / smaller:
        return msg.size > spec["bytes"] if spec["op"] == "larger" else msg.size < spec["bytes"]
    if field == "dateWithin":
        start, end = _date_spec(match["dateWithin"])
        # whole UTC days, both ends inclusive like Gmail's after:/before: pair (the test
        # account counts like UTC, TASKS.md); 0 is a message the dump has no date for
        return bool(msg.received_at) and start <= msg.received_at < end
    if field == "searchIn":
        return _searched_in(match["searchIn"], msg)
    if field == "hasAttachment":
        return msg.has_attachment == match["hasAttachment"]
    if field == "category":
        return msg.category == match["category"]
    if field == "label":
        return _has_label(match["label"], msg)
    return match["threadState"] in thread_states(msg, mailbox)


def _js(value):
    """JS `String(value)` — the trace strings are read next to the TS ones."""
    if value is True:
        return "true"
    if value is False:
        return "false"
    return str(value)


def _expected_of(field, match):
    """What the trace says was asked for — a size dict reads as `larger than 5242880 B`."""
    if field == "size":
        return f"{match['size']['op']} than {match['size']['bytes']} B"
    if field == "dateWithin":
        w = match["dateWithin"]
        n, unit = (w["days"], "day") if w.get("days") else (w["months"], "month")
        return f"within {n} {unit}{'s' if n != 1 else ''} of {w['date']}"
    return _js(match[field])


def _actual_of(field, msg, mailbox, ok):
    if field == "size":
        return str(msg.size)
    if field == "dateWithin":
        return dt.datetime.fromtimestamp(msg.received_at / 1000, dt.UTC).strftime("%Y-%m-%d")
    if field == "from":
        return f"{msg.from_name} <{msg.from_email}>"
    if field == "to":
        return ", ".join(msg.to)
    if field == "subject":
        return msg.subject
    if field == "hasAttachment":
        return _js(msg.has_attachment)
    if field == "category":
        return msg.category
    if field == "label":
        return ", ".join(msg.labels)
    if field == "threadState":
        # a Python set has no JS insertion order, so spell out the order threadStates adds in
        states = thread_states(msg, mailbox)
        return ", ".join(s for s in ("unanswered", "iReplied", "fromContact") if s in states)
    return _js(ok)


# -------------------------------------------------------------------- exceptions

def _exception_holds(ex, msg, mailbox):
    kind = ex.get("kind")
    if kind == "starred":
        return msg.starred
    if kind == "fromContact":
        return is_from_contact(msg, mailbox)
    if kind == "hasWords":
        node = _query(ex.get("words") or "")
        return eval_query(node, msg) if node else False
    if kind == "hasLabel":
        return _has_label(ex.get("label") or "", msg)
    if kind == "unread":
        return not msg.read
    if kind == "hasAttachment":
        return msg.has_attachment
    if kind == "isList":
        return msg.is_list
    return False                             # unknown kind — never excludes


def excluded_by(exceptions, msg, mailbox):
    """The first exception that excludes `msg`, if any."""
    for ex in exceptions:
        if _exception_holds(ex, msg, mailbox):
            return ex
    return None


# -------------------------------------------------------------------- public API

def applies(match, exceptions, msg, mailbox):
    """Matched *and* not excluded. The fast path: builds no trace."""
    for field in _present_fields(match):
        if not _field_ok(field, match, msg, mailbox):
            return False
    return excluded_by(exceptions, msg, mailbox) is None


def match_message(match, exceptions, msg, mailbox):
    """Per-criterion explanation of why the automation did or did not apply (D5)."""
    criteria = []
    for field in _present_fields(match):
        ok = _field_ok(field, match, msg, mailbox)
        criteria.append({"field": field, "expected": _expected_of(field, match),
                         "actual": _actual_of(field, msg, mailbox, ok), "ok": ok})
    excluded = excluded_by(exceptions, msg, mailbox)
    trace = {"matched": all(c["ok"] for c in criteria) and excluded is None,
             "criteria": criteria}
    if excluded is not None:
        trace["excludedBy"] = excluded
    return trace


def matching_messages(match, exceptions, mailbox, at=None):
    """Baseline set: messages that had arrived by `at` (None = no bound), neither
    trashed nor deleted (D6), matching and not excluded. Sorted by `(received_at, id)`.
    """
    hits = [msg for msg in mailbox.messages
            if (at is None or msg.received_at <= at)
            and msg.location not in ("trash", "deleted")
            and applies(match, exceptions, msg, mailbox)]
    hits.sort(key=_by_arrival)
    return hits
