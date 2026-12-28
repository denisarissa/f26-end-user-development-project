#!/usr/bin/env python3
"""Dump a Gmail mailbox into SQLite over IMAP, for building mail-E's replica inbox (working name Lookahead in the course note).

    ./dump.py you@gmail.com                    # everything Gmail still has
    ./dump.py you@gmail.com --since 2026-01-01 # only from a date
    ./dump.py you@gmail.com --headers-only     # skip bodies

The most recent mail is fetched first, so --limit gives you this month rather than
whatever Gmail happens to hold from years ago.

Needs an app password (Google account → Security → 2-Step Verification → App passwords);
a normal account password will not work. Pass it in GMAIL_APP_PASSWORD or be prompted.

Messages are fetched with BODY.PEEK, so nothing in the mailbox is marked as read, and
nothing is ever written back. Re-running continues where the last run stopped.
"""
import argparse
import email
import email.policy
import email.utils
import getpass
import html.parser
import imaplib
import json
import os
import pathlib
import re
import sqlite3
import sys
import time

def load_env(name=".env"):
    """Read KEY=value lines from .env next to this script. A real environment
    variable always wins, so an export on the command line still overrides the file."""
    path = pathlib.Path(__file__).with_name(name)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, val = line.removeprefix("export ").partition("=")
        if sep:
            os.environ.setdefault(key.strip(), val.strip().strip("\"'"))


BATCH = 100
BODY_CAP = 64 * 1024          # per message; enough for extraction, keeps the file sane
imaplib._MAXLINE = 10_000_000  # Gmail sends long untagged responses for big fetches

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    gm_msgid       TEXT PRIMARY KEY,   -- X-GM-MSGID, stable across folders
    gm_thrid       TEXT,               -- X-GM-THRID, the conversation
    uid            INTEGER,
    received_ms    INTEGER,            -- INTERNALDATE, epoch ms
    date_header    TEXT,
    from_name      TEXT,
    from_email     TEXT,
    to_addrs       TEXT,               -- JSON array
    cc_addrs       TEXT,               -- JSON array
    subject        TEXT,
    body           TEXT,               -- text/plain, or HTML flattened to text
    body_truncated INTEGER,
    labels         TEXT,               -- JSON array, Gmail's own X-GM-LABELS
    flags          TEXT,               -- JSON array, IMAP flags
    is_list        INTEGER,            -- List-Unsubscribe / List-Id present
    list_id        TEXT,
    is_auto        INTEGER,            -- Auto-Submitted, or a no-reply sender
    has_attachment INTEGER,
    size           INTEGER,
    category       TEXT                -- primary/promotions/social/updates/forums
);
CREATE INDEX IF NOT EXISTS messages_thrid ON messages(gm_thrid);
CREATE INDEX IF NOT EXISTS messages_from  ON messages(from_email);
CREATE INDEX IF NOT EXISTS messages_time  ON messages(received_ms);

CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
"""


# --------------------------------------------------------------------------- parsing

class Detag(html.parser.HTMLParser):
    """Crude HTML to text, for messages that carry no text/plain part."""

    def __init__(self):
        super().__init__()
        self.out = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("p", "br", "div", "tr", "li", "h1", "h2", "h3"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)

    def text(self):
        return re.sub(r"\n{3,}", "\n\n", "".join(self.out)).strip()


def detag(markup):
    p = Detag()
    try:
        p.feed(markup)
    except Exception:
        pass
    return p.text()


# X-GM-LABELS values are quoted strings or bare atoms, e.g. (\Inbox "Faktury" \Sent)
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')


def parse_labels(blob):
    out = []
    for quoted, bare in TOKEN.findall(blob):
        val = quoted.replace('\\"', '"').replace("\\\\", "\\") if quoted else bare
        if val not in ("(", ")"):
            out.append(val)
    return out


ATTR = {
    "uid": re.compile(rb"UID (\d+)"),
    "msgid": re.compile(rb"X-GM-MSGID (\d+)"),
    "thrid": re.compile(rb"X-GM-THRID (\d+)"),
    "size": re.compile(rb"RFC822\.SIZE (\d+)"),
    "internaldate": re.compile(rb'INTERNALDATE "([^"]+)"'),
    "labels": re.compile(rb"X-GM-LABELS \((.*?)\) ", re.S),
    "flags": re.compile(rb"FLAGS \((.*?)\)", re.S),
}


def parse_prefix(prefix):
    """The untagged FETCH header that precedes the raw message bytes."""
    got = {}
    for key, rx in ATTR.items():
        m = rx.search(prefix)
        got[key] = m.group(1) if m else None
    return got


def decode_bytes(text, enc):
    """The declared charset first; if the bytes are not what it says (a Polish shop
    labelling ISO-8859-2 bytes as utf-8 is the case seen in the wild), ISO-8859-2
    never fails and turns the same bytes into the right letters instead of U+FFFD."""
    for charset in (enc or "utf-8", "iso-8859-2"):
        try:
            return text.decode(charset)
        except (UnicodeDecodeError, LookupError):
            continue
    return text.decode("utf-8", "replace")


def decode_header(raw):
    if not raw:
        return ""
    try:
        parts = email.header.decode_header(raw)
        out = []
        for text, enc in parts:
            out.append(decode_bytes(text, enc) if isinstance(text, bytes) else text)
        return "".join(out).strip()
    except Exception:
        return str(raw)


def addresses(msg, field):
    vals = msg.get_all(field, [])
    out = []
    for name, addr in email.utils.getaddresses(vals):
        if addr:
            out.append({"name": decode_header(name), "email": addr.lower()})
    return out


def body_text(msg, cap=BODY_CAP):
    """Prefer text/plain; fall back to the HTML part flattened. Returns (text, truncated)."""
    plain, rich = [], []
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        if part.get_filename() or ctype not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True)
        except Exception:
            continue
        if not payload:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            text = payload.decode(charset, "replace")
        except (LookupError, UnicodeDecodeError):
            text = payload.decode("utf-8", "replace")
        (plain if ctype == "text/plain" else rich).append(text)

    text = "\n".join(plain).strip() or detag("\n".join(rich))
    text = re.sub(r"[ \t]+\n", "\n", text)
    return (text[:cap], 1) if len(text) > cap else (text, 0)


def has_attachment(msg):
    for part in msg.walk():
        if part.get_filename():
            return 1
        disp = (part.get("Content-Disposition") or "").lower()
        if "attachment" in disp:
            return 1
    return 0


# exactly the columns row() returns, in order; `category` is filled later by
# tag_categories(), so it is deliberately not here
INSERT_COLUMNS = [
    "gm_msgid", "gm_thrid", "uid", "received_ms", "date_header",
    "from_name", "from_email", "to_addrs", "cc_addrs", "subject",
    "body", "body_truncated", "labels", "flags",
    "is_list", "list_id", "is_auto", "has_attachment", "size",
]

AUTO_SENDER = re.compile(r"no[-_.]?reply|donotreply|do-not-reply|mailer-daemon|notifications?@",
                         re.I)


def row(attrs, raw, keep_body):
    msg = email.message_from_bytes(raw, policy=email.policy.compat32)
    frm = addresses(msg, "From")
    frm = frm[0] if frm else {"name": "", "email": ""}

    internal = attrs["internaldate"]
    received = 0
    if internal:
        try:
            received = int(time.mktime(imaplib.Internaldate2tuple(
                b'INTERNALDATE "' + internal + b'"')) * 1000)
        except Exception:
            received = 0

    body, truncated = body_text(msg) if keep_body else ("", 0)
    list_id = decode_header(msg.get("List-Id")) or None
    is_list = 1 if (msg.get("List-Unsubscribe") or list_id) else 0
    is_auto = 1 if (msg.get("Auto-Submitted", "no").lower() != "no"
                    or msg.get("X-Auto-Response-Suppress")
                    or AUTO_SENDER.search(frm["email"] or "")) else 0

    return (
        attrs["msgid"].decode(), attrs["thrid"].decode() if attrs["thrid"] else None,
        int(attrs["uid"]) if attrs["uid"] else None,
        received, decode_header(msg.get("Date")),
        frm["name"], frm["email"],
        json.dumps(addresses(msg, "To"), ensure_ascii=False),
        json.dumps(addresses(msg, "Cc"), ensure_ascii=False),
        decode_header(msg.get("Subject")),
        body, truncated,
        json.dumps(parse_labels(attrs["labels"].decode("utf-8", "replace"))
                   if attrs["labels"] else [], ensure_ascii=False),
        json.dumps(parse_labels(attrs["flags"].decode("utf-8", "replace"))
                   if attrs["flags"] else [], ensure_ascii=False),
        is_list, list_id, is_auto, has_attachment(msg),
        int(attrs["size"]) if attrs["size"] else len(raw),
    )


# --------------------------------------------------------------------------- imap

# Gmail does not put its tabs in X-GM-LABELS, so they have to be asked for the way the
# web client would — X-GM-RAW takes Gmail search syntax over IMAP.
CATEGORIES = ("primary", "promotions", "social", "updates", "forums")


def tag_categories(M, db):
    """Ask Gmail which messages sit in each tab and record it per message."""
    for cat in CATEGORIES:
        try:
            typ, data = M.uid("SEARCH", "X-GM-RAW", f'"category:{cat}"')
        except imaplib.IMAP4.error as e:
            print(f"  category:{cat} unsupported ({e})", file=sys.stderr)
            continue
        if typ != "OK" or not data or not data[0]:
            continue
        uids = [int(u) for u in data[0].split()]
        db.executemany("UPDATE messages SET category = ? WHERE uid = ?",
                       [(cat, u) for u in uids])
        db.commit()
        print(f"  category:{cat}: {len(uids)}")




def all_mail_folder(M):
    """Find the \\All mailbox by its special-use flag — its name is localised."""
    typ, data = M.list()
    if typ != "OK":
        sys.exit("could not list mailboxes")
    for line in data:
        line = line.decode("utf-8", "replace") if isinstance(line, bytes) else line
        if "\\All" in line:
            return '"' + line.split(' "')[-1].strip().strip('"') + '"'
    return '"[Gmail]/All Mail"'


def connect(address, password):
    """Log in and open the \\All mailbox read-only: nothing is ever modified."""
    M = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        M.login(address, password.replace(" ", ""))
    except imaplib.IMAP4.error as e:
        sys.exit(f"login refused: {e}\nAn app password is required — a normal password "
                 f"will not work, and the account needs 2-Step Verification enabled.")
    folder = all_mail_folder(M)
    typ, data = M.select(folder, readonly=True)
    if typ != "OK":
        sys.exit(f"cannot open {folder}: {data}")
    return M, folder, int(data[0])


def fetch_batches(M, uids, items, reconnect):
    """Yield (connection, uids, FETCH response) per batch of BATCH. Now and then Gmail sends
    a message whose literal does not match its declared length and imaplib loses the stream
    (abort); the connection is dead then, so reconnect and take that batch one message at a
    time — only the culprit is lost, and it is named."""
    queue = [uids[i:i + BATCH] for i in range(0, len(uids), BATCH)]
    while queue:
        group = queue.pop(0)
        try:
            typ, resp = M.uid("FETCH", b",".join(group).decode(), items)
        except (imaplib.IMAP4.abort, OSError) as e:
            M = reconnect()
            if len(group) > 1:
                queue[:0] = [[u] for u in group]
                continue
            print(f"\n  skipped uid {group[0].decode()}: {type(e).__name__}: {str(e)[:80]}",
                  file=sys.stderr)
            typ, resp = "OK", []
        if typ != "OK":
            print(f"\n  fetch failed for {len(group)} messages: {resp}", file=sys.stderr)
            resp = []
        yield M, group, resp


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("address", nargs="?", help="your Gmail address (or GMAIL_ADDRESS in .env)")
    ap.add_argument("--since", help="only messages on or after this date (YYYY-MM-DD)")
    ap.add_argument("--headers-only", action="store_true", help="skip message bodies")
    ap.add_argument("--db", default="mail.db")
    ap.add_argument("--limit", type=int, help="stop after this many new messages")
    ap.add_argument("--oldest-first", action="store_true",
                    help="start from the oldest mail instead of the most recent")
    args = ap.parse_args()

    load_env()
    address = args.address or os.environ.get("GMAIL_ADDRESS", "").strip()
    if not address:
        sys.exit("give your Gmail address as an argument, or set GMAIL_ADDRESS in .env")

    password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not password or password == "abcd efgh ijkl mnop":   # still the .env.example placeholder
        password = getpass.getpass(
            "App password (Google account → Security → App passwords): ")

    db = sqlite3.connect(args.db)
    db.executescript(SCHEMA)
    if "category" not in {r[1] for r in db.execute("PRAGMA table_info(messages)")}:
        db.execute("ALTER TABLE messages ADD COLUMN category TEXT")
    known = {r[0] for r in db.execute("SELECT gm_msgid FROM messages")}
    print(f"{len(known)} messages already in {args.db}")

    M, folder, count = connect(address, password)
    print(f"{folder}: {count} messages")
    # UIDs are stable within one UIDVALIDITY, so messages already stored under it can be
    # skipped before the fetch instead of after — a rerun no longer re-downloads everything
    validity = M.response("UIDVALIDITY")[1][0].decode()
    known_uids = set()
    if db.execute("SELECT value FROM state WHERE key = 'uidvalidity'").fetchone() == (validity,):
        known_uids = {r[0] for r in db.execute("SELECT uid FROM messages WHERE uid IS NOT NULL")}
    db.execute("INSERT OR REPLACE INTO state VALUES ('uidvalidity', ?)", (validity,))
    db.commit()

    criteria = ["ALL"]
    if args.since:
        stamp = time.strftime("%d-%b-%Y", time.strptime(args.since, "%Y-%m-%d"))
        criteria = ["SINCE", stamp]
    typ, data = M.uid("SEARCH", None, *criteria)
    uids = [u for u in data[0].split() if int(u) not in known_uids]
    if not args.oldest_first:
        uids.reverse()   # IMAP returns UIDs ascending, i.e. oldest first; the recent
                         # weeks are what a replica needs, so take them first
    print(f"{len(uids)} messages match and are not stored yet; fetching "
          f"{'oldest' if args.oldest_first else 'newest'} first")

    added = scanned = 0
    items = ("(UID X-GM-MSGID X-GM-THRID X-GM-LABELS FLAGS INTERNALDATE RFC822.SIZE "
             + ("BODY.PEEK[HEADER]" if args.headers_only else "BODY.PEEK[]") + ")")
    for M, group, resp in fetch_batches(M, uids, items, lambda: connect(address, password)[0]):
        rows = []
        for item in resp:
            if not isinstance(item, tuple):
                continue
            attrs = parse_prefix(item[0])
            if not attrs["msgid"] or attrs["msgid"].decode() in known:
                continue
            try:
                rows.append(row(attrs, item[1], not args.headers_only))
                known.add(attrs["msgid"].decode())
            except Exception as e:
                print(f"  skipped a message: {type(e).__name__}: {e}", file=sys.stderr)

        if args.limit and added + len(rows) > args.limit:
            rows = rows[:args.limit - added]     # stop exactly at the requested count
        if rows:
            db.executemany(
                f"INSERT OR REPLACE INTO messages ({','.join(INSERT_COLUMNS)}) "
                f"VALUES ({','.join('?' * len(INSERT_COLUMNS))})", rows)
            db.commit()
            added += len(rows)
        scanned += len(group)
        print(f"  {scanned}/{len(uids)} scanned, {added} new", end="\r")
        if args.limit and added >= args.limit:
            break

    print("\ntagging Gmail's categories")
    tag_categories(M, db)
    db.execute("UPDATE messages SET category = 'primary' WHERE category IS NULL")
    db.commit()
    M.logout()

    total, senders, threads, lo, hi = db.execute("""
        SELECT COUNT(*), COUNT(DISTINCT from_email), COUNT(DISTINCT gm_thrid),
               MIN(received_ms), MAX(received_ms) FROM messages""").fetchone()
    span = ""
    if lo and hi:
        f = lambda ms: time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))
        span = f", {f(lo)} → {f(hi)}"
    print(f"{added} new. {args.db} now holds {total} messages from {senders} senders, "
          f"{threads} threads{span}")


if __name__ == "__main__":
    main()
