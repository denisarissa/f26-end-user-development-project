#!/usr/bin/env python3
"""Turn the dump into mail-E fixtures, or describe the mailbox's shape.

    ./export.py --stats                      # distributions, no message content
    ./export.py --out export/mailbox.json    # pseudonymised Message[] for the app
    ./export.py --out export/real.json --raw # real names and addresses, local only

The JSON matches `Message` in the mail-E app's src/domain/types.ts, so it drops straight into
the mock mailbox. Pseudonymisation is the default: addresses and personal names become
stable fakes, while amounts, order and tracking numbers survive untouched because
extraction (family C) is scored against them.
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import sys

# --------------------------------------------------------------------------- kinds

KIND_RULES = [
    ("receipt",      r"\b(faktur|rachunek|receipt|invoice|potwierdzenie (zam[oó]wienia|p[lł]atno)"
                     r"|order confirm|paragon|zap[lł]a[ct])"),
    ("booking",      r"\b(rezerwacj|booking|bilet|ticket|boarding|lot |check-?in|nocleg)"),
    ("bank",         r"\b(bank|przelew|saldo|transakcj|blik|revolut|paypal|mbank|ing|pko)"),
    ("newsletter",   r"\b(newsletter|biuletyn|weekly|digest|wydanie|nowo[śs]ci)"),
    ("promo",        r"\b(promocj|rabat|znizk|zni[żz]k|sale|-\d+%|wyprzeda|kod rabatowy|oferta)"),
    ("notification", r"\b(powiadomienie|notification|alert|przypomnienie|reminder|verify|kod )"),
]
KIND_RX = [(k, re.compile(p, re.I)) for k, p in KIND_RULES]

FACTS = {
    "amount":         re.compile(r"(\d[\d  ]{0,9}[.,]\d{2})\s?(z[lł]|PLN|EUR|USD|€|\$)", re.I),
    "orderNumber":    re.compile(r"(?:zam[oó]wieni\w*|order|nr\.?)\D{0,12}([A-Z0-9][A-Z0-9-]{4,19})", re.I),
    "trackingNumber": re.compile(r"\b(\d{10,24}|[A-Z]{2}\d{9}[A-Z]{2})\b"),
    "date":           re.compile(r"\b(\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}|\d{4}-\d{2}-\d{2})\b"),
}

# --------------------------------------------------------------------- pseudonyms

FIRST = ["Anna", "Piotr", "Maria", "Tomasz", "Katarzyna", "Marcin", "Agnieszka", "Michał",
         "Magdalena", "Paweł", "Ewa", "Jakub", "Zofia", "Krzysztof", "Julia", "Adam",
         "Natalia", "Wojciech", "Alicja", "Grzegorz", "Karolina", "Bartosz"]
LAST = ["Kowalska", "Nowak", "Wiśniewski", "Wójcik", "Kamińska", "Lewandowski", "Zielińska",
        "Szymański", "Woźniak", "Dąbrowska", "Kozłowski", "Jankowska", "Mazur", "Krawczyk",
        "Piotrowska", "Grabowski", "Pawłowska", "Michalski"]
BRANDS = ["sklep", "poczta", "serwis", "portal", "bank", "przewoznik", "uczelnia", "forum"]


class Pseudonymiser:
    """Same input always yields the same fake, so threads stay coherent across exports."""

    def __init__(self, me, salt):
        self.salt, self.me = salt, me
        self.people, self.domains, self.taken = {}, {}, set()

    def _n(self, key, mod):
        return int(hashlib.blake2b((self.salt + key).encode(), digest_size=8).hexdigest(), 16) % mod

    def domain(self, real):
        if real not in self.domains:
            if real == self.me.split("@")[-1]:
                self.domains[real] = "example.com"
            else:
                self.domains[real] = f"{BRANDS[self._n(real, len(BRANDS))]}{self._n(real, 90) + 10}.example"
        return self.domains[real]

    def address(self, addr, name=""):
        if not addr:
            return {"name": "", "email": ""}
        addr = addr.lower()
        if addr == self.me:
            return {"name": "Ja", "email": "ja@example.com"}
        if addr not in self.people:
            local, _, dom = addr.partition("@")
            f, l = FIRST[self._n(addr, len(FIRST))], LAST[self._n(addr + "l", len(LAST))]
            handle = f"{f.lower()}.{l.lower()[:4]}"
            n = 0
            while (cand := f"{handle}{n or ''}@{self.domain(dom)}") in self.taken:
                n += 1
            self.taken.add(cand)
            # a role address (noreply@, kontakt@) keeps its role, it is not a person
            role = local if re.fullmatch(r"(no[-_.]?reply|info|kontakt|biuro|support|help|sklep)\w*",
                                         local, re.I) else None
            self.people[addr] = {
                "name": (name and f"{f} {l}") or ("" if role else f"{f} {l}"),
                "email": f"{role}@{self.domain(dom)}" if role else cand,
                "_first": f, "_last": l,
            }
        p = self.people[addr]
        return {"name": p["name"], "email": p["email"]}

    def scrub(self, text, seen):
        """Replace the real addresses and names of everyone in this message."""
        if not text:
            return text
        for real, fake in seen:
            if real:
                text = re.sub(re.escape(real), fake, text, flags=re.I)
        # any address we never met, plus phone numbers and IBANs
        text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]{2,}", "ktos@example.com", text)
        text = re.sub(r"\b(?:\+48[\s-]?)?(?:\d{3}[\s-]?){2}\d{3}\b", "+48 000 000 000", text)
        text = re.sub(r"\b[A-Z]{2}\d{2}(?:[\s-]?\d{4}){4,7}\b", "PL00 0000 0000 0000", text)
        return text


# ------------------------------------------------------------------------ mapping

SYSTEM = {"\\Inbox", "\\Sent", "\\Draft", "\\Drafts", "\\Trash", "\\Spam", "\\Junk",
          "\\Starred", "\\Important", "\\Muted", "\\All", "\\Archive", "\\Flagged", "\\Seen"}
CATEGORIES = {"promotions": "promotions", "social": "social", "updates": "updates",
              "forums": "forums", "personal": "primary"}


def category(labels, stored=None):
    """Gmail's tab. dump.py asks for it explicitly (X-GM-RAW); labels are the fallback."""
    if stored in CATEGORIES.values():
        return stored
    for l in labels:
        low = l.lower().replace("category_", "").lstrip("\\")
        if low in CATEGORIES:
            return CATEGORIES[low]
    return "primary"


def location(labels, flags):
    if "\\Trash" in labels or "\\Trash" in flags:
        return "trash"
    return "inbox" if "\\Inbox" in labels else "archive"


def classify(subject, body, frm, is_list, is_auto):
    hay = f"{subject}\n{body[:1500]}"
    if re.search(r"\b(uczelni|sdu|dziekan|wyk[lł]ad|zaj[eę]ci|promotor|egzamin|university|faculty)",
                 hay, re.I):
        return "work"
    for kind, rx in KIND_RX:
        if rx.search(hay):
            return kind
    if is_list:
        return "list"
    if is_auto:
        return "notification"
    return "personal"


def facts_from(text):
    out = {}
    for key, rx in FACTS.items():
        m = rx.search(text)
        if m:
            out[key] = m.group(1).strip()
    if "amount" in out:
        m = FACTS["amount"].search(text)
        out["currency"] = {"zl": "PLN", "zł": "PLN"}.get(m.group(2).lower(), m.group(2).upper())
    return out


def to_message(r, ps, me, anonymise):
    labels = json.loads(r["labels"] or "[]")
    flags = json.loads(r["flags"] or "[]")
    to = json.loads(r["to_addrs"] or "[]")
    subject, body = r["subject"] or "", r["body"] or ""
    frm = {"name": r["from_name"] or "", "email": r["from_email"] or ""}

    if anonymise:
        seen = []
        for a in [frm] + to:
            fake = ps.address(a["email"], a["name"])
            seen.append((a["email"], fake["email"]))
            if a["name"]:
                seen.append((a["name"], fake["name"] or fake["email"]))
            p = ps.people.get((a["email"] or "").lower())
            if p:  # the surname alone often appears in the body
                seen.append((a["name"].split()[-1], p["_last"])) if a["name"].count(" ") else None
        subject, body = ps.scrub(subject, seen), ps.scrub(body, seen)
        frm = ps.address(frm["email"], frm["name"])
        to = [ps.address(a["email"], a["name"]) for a in to]

    kind = classify(subject, body, frm["email"], r["is_list"], r["is_auto"])
    msg = {
        "id": r["gm_msgid"],
        "threadId": r["gm_thrid"] or r["gm_msgid"],
        "from": frm,
        "to": [a["email"] for a in to],
        "subject": subject,
        "body": body,
        "receivedAt": r["received_ms"],
        "category": category(labels, r["category"] if "category" in r.keys() else None),
        "labels": sorted({l for l in labels if l not in SYSTEM and not l.lower().startswith("category_")}),
        "starred": "\\Starred" in labels or "\\Flagged" in flags,
        "read": "\\Seen" in flags,
        "hasAttachment": bool(r["has_attachment"]),
        "isFromMe": (r["from_email"] or "").lower() == me,
        "isList": bool(r["is_list"]),
        "isAutoGenerated": bool(r["is_auto"]),
        "kind": kind,
        "location": location(labels, flags),
    }
    if kind in ("receipt", "booking", "bank"):
        f = facts_from(f"{subject}\n{body}")
        if f:
            msg["facts"] = f
    return msg


# -------------------------------------------------------------------------- stats

def stats(db, me):
    rows = db.execute("SELECT * FROM messages").fetchall()
    if not rows:
        sys.exit("the database is empty — run dump.py first")
    print(f"messages          {len(rows)}")

    senders = collections.Counter(r["from_email"] for r in rows)
    top = sum(n for _, n in senders.most_common(20))
    print(f"senders           {len(senders)}  (top 20 = {top / len(rows):.0%} of mail)")

    threads = collections.Counter(r["gm_thrid"] for r in rows)
    buckets = collections.Counter(min(n, 4) for n in threads.values())
    print("thread length     " + "  ".join(
        f"{'4+' if k == 4 else k}:{v / len(threads):.0%}" for k, v in sorted(buckets.items())))

    hours = collections.Counter(dt.datetime.fromtimestamp(r["received_ms"] / 1000, dt.UTC).hour
                                for r in rows if r["received_ms"])
    peak = ", ".join(f"{h:02d}:00 {n / len(rows):.0%}" for h, n in hours.most_common(4))
    print(f"busiest hours     {peak}")

    days = collections.Counter(dt.datetime.fromtimestamp(r["received_ms"] / 1000, dt.UTC).strftime("%a")
                               for r in rows if r["received_ms"])
    print("by weekday        " + "  ".join(f"{d}:{days[d] / len(rows):.0%}"
                                           for d in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]))

    cats = collections.Counter(category(json.loads(r["labels"] or "[]"),
                                        r["category"] if "category" in r.keys() else None)
                               for r in rows)
    print("categories        " + "  ".join(f"{k}:{v / len(rows):.0%}" for k, v in cats.most_common()))

    kinds = collections.Counter(classify(r["subject"] or "", r["body"] or "", r["from_email"],
                                         r["is_list"], r["is_auto"]) for r in rows)
    print("kinds (heuristic) " + "  ".join(f"{k}:{v / len(rows):.0%}" for k, v in kinds.most_common()))

    mine = sum(1 for r in rows if (r["from_email"] or "").lower() == me)
    replied = sum(1 for t, n in threads.items() if n > 1)
    print(f"lists             {sum(r['is_list'] for r in rows) / len(rows):.0%}   "
          f"auto-generated {sum(r['is_auto'] for r in rows) / len(rows):.0%}   "
          f"attachments {sum(r['has_attachment'] for r in rows) / len(rows):.0%}")
    print(f"sent by me        {mine / len(rows):.0%}   "
          f"threads with a reply {replied / len(threads):.0%}")

    lens = sorted(len(r["body"] or "") for r in rows)
    if lens:
        print(f"body length       median {lens[len(lens) // 2]} chars, "
              f"90th {lens[int(len(lens) * .9)]}, max {lens[-1]}")

    user_labels = collections.Counter(
        l for r in rows for l in json.loads(r["labels"] or "[]")
        if l not in SYSTEM and not l.lower().startswith("category_"))
    if user_labels:
        print("your labels       " + ", ".join(f"{l} ({n})" for l, n in user_labels.most_common(8)))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="mail.db")
    ap.add_argument("--me", help="your address (defaults to the most frequent sender you wrote as)")
    ap.add_argument("--out", help="write Message[] JSON here")
    ap.add_argument("--stats", action="store_true", help="print the mailbox's shape and stop")
    ap.add_argument("--raw", action="store_true", help="do NOT pseudonymise (local use only)")
    ap.add_argument("--weeks", type=int, help="keep only the most recent N weeks")
    ap.add_argument("--limit", type=int, help="keep at most N messages (newest first)")
    args = ap.parse_args()

    db = sqlite3.connect(args.db)
    db.row_factory = sqlite3.Row

    me = (args.me or "").lower()
    if not me:
        row = db.execute("""SELECT from_email, COUNT(*) n FROM messages
                            WHERE flags LIKE '%Sent%' OR labels LIKE '%Sent%'
                            GROUP BY from_email ORDER BY n DESC LIMIT 1""").fetchone()
        me = (row["from_email"] if row else "") or ""

    if args.stats:
        stats(db, me)
        return
    if not args.out:
        sys.exit("give --out FILE, or --stats")

    where, params = "", []
    if args.weeks:
        cutoff = int((dt.datetime.now(dt.UTC) - dt.timedelta(weeks=args.weeks)).timestamp() * 1000)
        where, params = "WHERE received_ms >= ?", [cutoff]
    sql = f"SELECT * FROM messages {where} ORDER BY received_ms DESC"
    if args.limit:
        sql += f" LIMIT {args.limit}"

    ps = Pseudonymiser(me, hashlib.blake2b(me.encode(), digest_size=8).hexdigest())
    rows = db.execute(sql, params).fetchall()
    messages = [to_message(r, ps, me, not args.raw) for r in rows]
    messages.sort(key=lambda m: m["receivedAt"])

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(messages, ensure_ascii=False, indent=1))

    span = ""
    if messages:
        f = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%d")
        span = f", {f(messages[0]['receivedAt'])} → {f(messages[-1]['receivedAt'])}"
    print(f"{out}  —  {len(messages)} messages{span}, "
          f"{'REAL DATA' if args.raw else 'pseudonymised'}, {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
