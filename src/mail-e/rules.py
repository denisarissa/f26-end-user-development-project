#!/usr/bin/env python3
"""Gmail's exported filters (mailFilters.xml) read as mail-E `Match` blocks.

    from rules import parse_filters
    for rule in parse_filters("filters.xml"):
        print(rule.name, rule.actions, rule.match)

Self-check: python3 test_rules.py

Gmail: Settings -> Filters and Blocked Addresses -> select all -> Export. The file is an
Atom feed with one <entry> per filter and every criterion and action as an
<apps:property name= value=>. This module turns that into the same `match` dict the
panel's own form produces, so an existing filter can be run through matcher.py and
intersected with whatever the form currently matches — that intersection is what the
panel calls a collision (lookahead/DESIGN.md D14).

The translation is lossy in exactly three places, and says so instead of lying:

  * **from / to / subject.** Gmail writes `a OR b` or `(a OR (b OR c))`; a `Match` field
    is a comma-separated OR of substrings, so the alternatives are flattened and rejoined
    with ", ". Quotes around one alternative are dropped (`from:"John Smith"` becomes the
    substring `John Smith`, which is what it meant); a `-negated` alternative is kept as
    literal text, because a `Match` field cannot exclude. Both leave a line in `notes`.

  * **hasTheWord / doesNotHaveTheWord.** The query language *is* the one matcher.py
    parses, so words, quotes, braces, OR and `-` pass through untouched. Gmail's search
    **operators** are not in that grammar and would silently become ordinary words —
    `is:unread` would match any mail containing "unread" — so they are pulled out first.
    `has:attachment`, `category:x` and `label:x` become real criteria; everything else is
    dropped into `unsupported`, which the panel shows as 'approximated'. An operator
    inside doesNotHaveTheWord means its negation, which no criterion can express, so it
    is always dropped rather than mapped the wrong way round.

  * **excludeChats** has no `Match` equivalent at all: straight into `unsupported`.
    (`size` / `sizeOperator` / `sizeUnit` do have one — they are the Size row of Gmail's
    own Create-filter dialog and map onto the `size` criterion.)

When *every* criterion ends up in `unsupported` the leftover `match` is `{}` — which
matcher.py reads as "no criteria", i.e. the whole mailbox. For `hasTheWord: larger:10M`
that is the opposite of the truth, so `scope_lost` says so and `total` is None: the rule
is displayed, never counted. An actions-only filter really does match everything and is
not scope-lost.

Nothing here raises. A missing file, a truncated document, properties in places the
schema never puts them: one line on stderr and one less rule. The export names real
addresses, so it is gitignored and simply absent on a fresh clone.
"""
import dataclasses
import functools
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

_CATEGORIES = frozenset(("primary", "promotions", "social", "updates", "forums"))
_TRUE = ("true", "1", "yes")


def _crit(raw, name):
    return (raw.get(name) or "").strip()


def _truthy(value):
    return (value or "").strip().lower() in _TRUE


# ------------------------------------------------------------------- criteria (1/3)

#: a quoted run first, so `"Kowalska, Anna"` is one name and not two alternatives
_OR = re.compile(r'"[^"]*"|\bOR\b|,')          # upper case, whole word — Gmail's own rule
_SPACE = re.compile(r"\s+")


def _split_or(value):
    """Gmail's separators, honouring quotes: `"a, b" OR c` → ['"a, b" ', ' c']."""
    parts, start = [], 0
    for m in _OR.finditer(value):
        if m.group()[0] == '"':
            continue                           # inside quotes a comma is text, not an OR
        parts.append(value[start:m.start()])
        start = m.end()
    parts.append(value[start:])
    return parts


def _unprefix(value, prop):
    """`from:(a OR b)` → `(a OR b)`.

    Gmail's From/To/Subject boxes accept their own search notation and export it verbatim,
    so the operator names the field we are already in — as literal text it would match
    nothing (no address contains "from:").
    """
    return value[len(prop) + 1:].lstrip() if value[:len(prop) + 1].lower() == prop + ":" else value


def _alternatives(value, prop):
    """Gmail's `a OR b`, `(a OR (b OR c))`, `a,b` → the list a comma-OR field wants."""
    alts, notes = [], []
    for part in _split_or(value):
        p = _unprefix(part.strip(), prop)
        # only *unbalanced* parens are grouping — `John (work)` is a substring, not a group
        while p.startswith("(") and p.count("(") > p.count(")"):
            p = p[1:].strip()
        while p.endswith(")") and p.count(")") > p.count("("):
            p = p[:-1].strip()
        p = _unprefix(p, prop)                 # `(from:a OR from:b)`: the group came off first
        if len(p) > 1 and p[0] == p[-1] == '"':
            p = p[1:-1].strip()
            notes.append(f'dropped the quotes around "{p}"'
                         + (", whose comma now reads as OR" if "," in p else ""))
        elif p.startswith("-"):
            notes.append(f"kept `{p}` as literal text — a Match field cannot exclude")
        elif prop in ("from", "to") and "@" in p and _SPACE.search(p):
            # `a@x.pl or b@y.pl`, `a@x.pl b@y.pl`: Gmail ORs these, a substring cannot
            notes.append(f"kept `{p}` as one substring — Gmail may read it as several addresses")
        if p:
            alts.append(p)
    return alts, notes


# ------------------------------------------------------------------- criteria (2/3)

#: `name:value` starting at a token boundary; the value may be quoted, bracketed or bare.
_OPERATOR = re.compile(r'(?<![^\s({])(-?)([A-Za-z_]+):("[^"]*"|\([^)]*\)|\{[^}]*\}|[^\s)}]+)')


def _extract_operators(query):
    """(query with the operators removed, [(negated, name, value)]).

    `from:` / `to:` / `subject:` are left where they are — matcher.py scopes on them.
    """
    found = []

    def take(m):
        neg, name, value = m.group(1), m.group(2).lower(), m.group(3)
        if name in ("from", "to", "subject") or value.startswith("//"):
            return m.group(0)                  # a scope matcher.py knows, or a URL
        found.append((neg == "-", name, value.strip('"(){}').strip()))
        return " "

    return _SPACE.sub(" ", _OPERATOR.sub(take, query)).strip(), found


_DOUBLE_OR = re.compile(r"\bOR(?:\s+OR\b)+")
_EDGE_OR = re.compile(r"^\s*(?:OR\b\s*)+|(?:\s*\bOR)+\s*$")


def _drop_stray_or(text):
    """(text, changed) — an OR whose operand was just extracted is not an alternation.

    `list:sdu.dk OR faktura` keeps only `faktura`, and the OR left behind would otherwise
    become the literal word "OR". Dropping it silently turns Gmail's alternation into an
    implicit AND, which is a narrower rule than the user wrote, so the caller notes it.
    """
    out = _EDGE_OR.sub("", _DOUBLE_OR.sub("OR", text)).strip()
    return out, out != text.strip()


def _apply_operator(op, match, unsupported, inverted=False):
    """Map one operator onto a criterion, or record it as dropped."""
    negated, name, value = op
    negated ^= inverted                        # inside doesNotHaveTheWord it means the opposite
    if not negated:
        if name == "has" and value.lower() == "attachment":
            match["hasAttachment"] = True
            return
        if name == "category" and value.lower() in _CATEGORIES and "category" not in match:
            match["category"] = value.lower()
            return
        if name == "label" and value and "label" not in match:
            match["label"] = value
            return
    unsupported.append(f"{'-' if negated else ''}{name}:{value}")


# ------------------------------------------------------------------- criteria (3/3)

_ADDRESS_FIELDS = (("from", "from"), ("to", "to"), ("subject", "subject"))
_QUERY_FIELDS = (("hasTheWord", "hasWords"), ("doesNotHaveTheWord", "doesntHave"))
#: The Size row of Gmail's Create-filter dialog. "większy niż" (larger) is the dialog's
#: default and the default hash says s_sl, so s_sl is *larger*, s_ss smaller.
_SIZE_OPS = {"s_sl": "larger", "s_ss": "smaller"}
_SIZE_UNITS = {"s_sb": 1, "s_skb": 1024, "s_smb": 1024 * 1024}
_SIZE_SUFFIX = {"s_skb": "K", "s_smb": "M"}


def _size(raw):
    """(criterion, note) for Gmail's Size row — an unusable number is ignored, with a note.

    An export always writes sizeOperator and sizeUnit, meaningful or not; the defaults are
    only for a hand-written file. A blank or "0" size is the row simply being empty.
    """
    text = _crit(raw, "size")
    if not text or text == "0":
        return None, ""
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n <= 0:
        return None, f"size: ignored `{text}` — not a positive number"
    return {"op": _SIZE_OPS.get(_crit(raw, "sizeOperator"), "larger"),
            "bytes": n * _SIZE_UNITS.get(_crit(raw, "sizeUnit"), 1)}, ""


def _size_notation(raw):
    """Gmail's own spelling of the Size row: `larger:5M`, `smaller:200K`, `larger:1024`."""
    size, _ = _size(raw)
    if not size:
        return ""
    unit = _SIZE_SUFFIX.get(_crit(raw, "sizeUnit"), "")
    return f"{size['op']}:{_crit(raw, 'size')}{unit}"


def _map(raw):
    """(match, unsupported, notes) — the whole Gmail → mail-E translation."""
    match, unsupported, notes = {}, [], []
    for prop, field in _ADDRESS_FIELDS:
        value = _crit(raw, prop)
        if not value:
            continue
        alts, why = _alternatives(value, prop)
        if alts:
            match[field] = ", ".join(alts)
        notes += [f"{prop}: {w}" for w in why]
    for prop, field in _QUERY_FIELDS:
        value = _crit(raw, prop)
        if not value:
            continue
        rest, ops = _extract_operators(value)
        for op in ops:
            _apply_operator(op, match, unsupported, inverted=(field == "doesntHave"))
        if ops:
            rest, narrowed = _drop_stray_or(rest)
            if narrowed:
                notes.append(f"{prop}: an OR beside a dropped operator became an AND")
        if rest:
            match[field] = rest
    size, why = _size(raw)                     # Gmail's order: … hasnot, size, attachment
    if size:
        match["size"] = size
    if why:
        unsupported.append(why)   # a dropped criterion, not a nuance: it decides scope_lost
    if _truthy(raw.get("hasAttachment")):
        match["hasAttachment"] = True
    if _truthy(raw.get("excludeChats")):
        unsupported.append("excludeChats")
    return match, unsupported, "; ".join(notes)


# ----------------------------------------------------------------------- actions

_FLAG_ACTIONS = (("shouldArchive", "archive"), ("shouldMarkAsRead", "markRead"),
                 ("shouldStar", "star"), ("shouldTrash", "trash"),
                 ("shouldNeverSpam", "neverSpam"),
                 ("shouldAlwaysMarkAsImportant", "important"),
                 ("shouldNeverMarkAsImportant", "notImportant"))
#: `^smartlabel_promo` and friends are Gmail's tabs under another name.
_SMART_LABELS = {"promo": "promotions", "social": "social", "notification": "updates",
                 "group": "forums", "personal": "primary"}


def actions_of(rule):
    """What the filter does, in one fixed order — exports list properties in any order."""
    raw = rule.raw
    out = []
    label = _crit(raw, "label")
    if label:
        out.append(f"label:{label}")
    out += [name for prop, name in _FLAG_ACTIONS if _truthy(raw.get(prop))]
    forward = _crit(raw, "forwardTo")
    if forward:
        out.append(f"forward:{forward}")
    smart = _crit(raw, "smartLabelToApply")
    if smart:
        category = _SMART_LABELS.get(smart.lstrip("^").removeprefix("smartlabel_").lower())
        # an unmapped smart label (^smartlabel_receipt, _travel…) really is just a label
        out.append(f"category:{category}" if category else f"label:{smart}")
    return out


#: How the panel says an action in a sentence — "one trashes what the other labels X".
_SAID = {"archive": "skips inbox", "markRead": "marks read", "star": "stars",
         "neverSpam": "never-spams", "important": "marks important",
         "notImportant": "marks not important"}
_SAID_WITH = {"label": "labels {}", "forward": "forwards to {}", "category": "categorises as {}"}


def _say(action):
    kind, _, value = action.partition(":")
    return _SAID_WITH[kind].format(value) if value and kind in _SAID_WITH else _SAID.get(action, action)


def _values(actions, kind):
    return {a.partition(":")[2] for a in actions if a.startswith(kind + ":")}


def conflict(a_actions, b_actions):
    """One sentence naming how two filters' actions contradict each other, or None.

    Two filters that act on the same message both run, so the question is only which
    actions cannot both hold. The pair is sorted first, so conflict(a, b) is literally
    conflict(b, a) — the panel shows it for a pair, not for an ordered couple.
    """
    a, b = sorted((list(a_actions), list(b_actions)))
    for x, y in ((a, b), (b, a)):
        other = next((act for act in y if act != "trash"), None)
        # a filter that labels *and* trashes is not contradicted by one that trashes
        if "trash" in x and "trash" not in y and other:
            return f"one trashes what the other {_say(other)}"
    if any("important" in x and "notImportant" in y for x, y in ((a, b), (b, a))):
        return "one marks important, the other not important"
    for x in sorted(_values(a, "category")):
        for y in sorted(_values(b, "category")):
            if x != y:
                return f"categorises as {x} on one side, {y} on the other — only one can win"
    fa, fb = _values(a, "forward"), _values(b, "forward")
    if fa and fb and fa != fb:
        return "forwards to two addresses"
    return None


# -------------------------------------------------------------------------- name

_NAME_CRITERIA = (("from", "from:{}", False), ("to", "to:{}", False),
                  ("subject", "subject:{}", False), ("hasTheWord", "has:{}", True),
                  ("doesNotHaveTheWord", "-has:{}", True))


def _grouped(value):
    """Already one quoted string or one balanced group — `"a" OR b` is neither."""
    if value.startswith('"'):
        return len(value) > 1 and value.endswith('"') and '"' not in value[1:-1]
    if not value.startswith("("):
        return False
    depth = 0
    for i, ch in enumerate(value):
        depth += (ch == "(") - (ch == ")")
        if not depth:
            return i == len(value) - 1         # the group closed before the end: not one group
    return False


def _notation(value, quoted):
    """Gmail's own filter-list spelling: `(a OR b)` for an address, `"a b"` for words."""
    if not _SPACE.search(value) or _grouped(value):
        return value
    return f'"{value}"' if quoted else f"({value})"


def name_of(rule):
    """The label it applies, else its first criterion in Gmail notation, else its place."""
    label = _crit(rule.raw, "label")
    if label:
        return label
    for prop, form, quoted in _NAME_CRITERIA:
        value = _crit(rule.raw, prop)
        if value:
            if not quoted:                     # from/to/subject: `from:(a OR b)` is the box's
                value = _unprefix(value, prop) # own notation, not part of the name
            return form.format(_notation(value, quoted))
    size = _size_notation(rule.raw)
    if size:
        return size
    if _truthy(rule.raw.get("hasAttachment")):
        return "has:attachment"
    return f"filter #{rule.n}"


def to_match(rule):
    """The `Match` block matcher.py can run. See the module docstring for what is lost."""
    return rule.match


# -------------------------------------------------------------------------- rule

@dataclasses.dataclass
class Rule:
    """One <entry>: the properties as exported, plus everything derived from them."""

    id: str
    n: int                                     # 1-based position in the file
    raw: dict                                  # every property, unknown ones included
    #: the messages it matches — serve.py fills this in once, at load
    ids: set = dataclasses.field(default_factory=set, repr=False)

    @functools.cached_property
    def _mapped(self):
        return _map(self.raw)

    @property
    def match(self):
        return self._mapped[0]

    @property
    def unsupported(self):
        return self._mapped[1]

    @property
    def notes(self):
        return self._mapped[2]

    @functools.cached_property
    def name(self):
        return name_of(self)

    @functools.cached_property
    def actions(self):
        return actions_of(self)

    @property
    def scope_lost(self):
        """Every criterion was untranslatable, so `match` is empty for the wrong reason.

        An empty `match` matches the whole mailbox, which is right for an actions-only
        filter and badly wrong for `hasTheWord: larger:10M` — same dict, opposite meaning.
        serve.py leaves these out of the collision counts instead of claiming 100 %.
        """
        return not self.match and bool(self.unsupported)

    @property
    def total(self):
        return None if self.scope_lost else len(self.ids)

    @property
    def destructive(self):
        return "trash" in self.actions

    @property
    def hides(self):
        return "archive" in self.actions

    @property
    def outward(self):
        return any(a.startswith("forward:") for a in self.actions)

    def json(self):
        """The shape /stats publishes."""
        return {"id": self.id, "name": self.name, "match": self.match,
                "actions": self.actions, "total": self.total,
                "destructive": self.destructive, "hides": self.hides,
                "outward": self.outward, "unsupported": self.unsupported,
                "scopeLost": self.scope_lost, "notes": self.notes}


# --------------------------------------------------------------------------- xml

_ENTITY_DECL = re.compile(rb"<!ENTITY", re.I)


def _local(tag):
    """A name without its namespace — an export may declare the prefixes any way it likes."""
    return tag.rpartition("}")[2] if isinstance(tag, str) else ""


def _read(source):
    """Bytes, so ElementTree honours the document's own <?xml encoding=…?> declaration."""
    if isinstance(source, bytes):
        return source
    if isinstance(source, str) and source.lstrip("﻿ \t\r\n").startswith("<"):
        return source.encode()
    return pathlib.Path(source).read_bytes()


def _properties(entry):
    """Every <apps:property>, unknown names included — the panel shows the raw dict."""
    raw = {}
    for el in entry.iter():
        if _local(el.tag) != "property":
            continue
        attrs = {_local(k): v for k, v in el.attrib.items()}
        name = (attrs.get("name") or "").strip()
        if name:
            raw[name] = attrs.get("value") or ""
    return raw


def _entry_id(entry, n, seen):
    """`tag:mail.google.com,2008:filter:171…` → `171…`, deduplicated: exports repeat ids."""
    text = next((e.text or "" for e in entry.iter() if _local(e.tag) == "id"), "")
    rid = text.strip().rpartition(":")[2].strip() or f"f{n}"
    if rid in seen:
        rid = f"{rid}-{n}"
    seen.add(rid)
    return rid


def parse_filters(source):
    """Every filter in an exported mailFilters.xml: a path, a Path, or the XML itself.

    Never raises — anything unreadable is one stderr line and one less rule.
    """
    try:
        data = _read(source)
        if _ENTITY_DECL.search(data):
            # ET expands internal entities with no budget: six levels of `&a;&a;…` is a
            # 3 MB attribute value, eight is 300 MB. A Gmail export declares none.
            raise ValueError("entity declarations are not read from a filters file")
        entries = [e for e in ET.fromstring(data).iter() if _local(e.tag) == "entry"]
    except Exception as err:                   # OSError, ParseError, TypeError, ValueError…
        print(f"filters: {type(err).__name__}: {err}", file=sys.stderr)
        return []
    if not entries:
        # well-formed, but not this feed: an RSS file, a contacts export, the wrong .xml
        print("filters: no <entry> elements — is this a Gmail filter export?", file=sys.stderr)
    out, seen = [], set()
    for n, entry in enumerate(entries, 1):
        try:
            rule = Rule(_entry_id(entry, n, seen), n, _properties(entry))
            rule.json()                        # map it now: a bad entry must not surface
            out.append(rule)                   # halfway through answering a /match
        except Exception as err:
            print(f"filters: entry {n} skipped: {type(err).__name__}: {err}", file=sys.stderr)
    return out
