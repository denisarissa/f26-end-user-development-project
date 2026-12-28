#!/usr/bin/env python3
"""Import the experiment mailbox (demo.db from synth.py, or a pseudonymised dump) into a dedicated Gmail account (never sends mail).

Offline preflight: python3 gmail_import.py --plan
First batch: python3 gmail_import.py --apply --account NEW@gmail.com --limit 25
Resume/all: python3 gmail_import.py --apply --account NEW@gmail.com
"""
import argparse
import base64
from contextlib import contextmanager
import fcntl
import datetime as dt
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time

from dump import SCHEMA, INSERT_COLUMNS

# full mailbox access: the reset between participants deletes messages for good (batchDelete)
# and removes the filters they created, which gmail.modify alone does not allow
SCOPES = ['https://mail.google.com/', 'https://www.googleapis.com/auth/gmail.settings.basic']
MARKER = 'mail-E experiment'
SYSTEM = {'\\Inbox': 'INBOX', '\\Starred': 'STARRED', '\\Important': 'IMPORTANT',
          '\\Spam': 'SPAM', '\\Junk': 'SPAM', '\\Trash': 'TRASH'}
CATEGORIES = {'primary': 'CATEGORY_PERSONAL', 'social': 'CATEGORY_SOCIAL',
              'updates': 'CATEGORY_UPDATES', 'forums': 'CATEGORY_FORUMS', 'promotions': 'CATEGORY_PROMOTIONS'}
REVERSE_SYSTEM = {v: k for k, v in SYSTEM.items()}
REVERSE_SYSTEM.update({'SENT': '\\Sent', 'DRAFT': '\\Draft', 'SPAM': '\\Spam'})


def read_dataset(path):
    path = Path(path).resolve()
    con = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    try:
        kind = con.execute('SELECT value FROM state WHERE key=?', ('dataset_type',)).fetchone()
        if not kind or kind[0] not in ('pseudonymised-original-language-v2', 'synthetic-v1'):
            raise ValueError('Only a synthetic (synth.py) or v2 pseudonymised database is accepted; never use mail.db here.')
        rows = [dict(r) for r in con.execute('SELECT * FROM messages ORDER BY received_ms,uid')]
    finally:
        con.close()
    if not rows:
        raise ValueError('Empty dataset')
    for r in rows:
        addresses = [r['from_email']] + [a.get('email') for field in ('to_addrs', 'cc_addrs')
                                       for a in json.loads(r[field] or '[]')]
        if any(a and not a.lower().endswith('.example') for a in addresses):
            raise ValueError('A message header contains an address outside .example; review the database.')
    owners = {r['from_email'].lower() for r in rows if r['from_email'] and '\\Sent' in json.loads(r['labels'])}
    if len(owners) != 1:
        raise ValueError('Expected exactly one owner address inferred from Sent mail.')
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    return rows, owners.pop(), fingerprint


def is_draft(row):
    return bool({'\\Draft', '\\Drafts'} & set(json.loads(row['labels'] or '[]'))
                or '\\Draft' in json.loads(row['flags'] or '[]'))


def thread_key(row):
    # Gmail requires matching subjects; do not force incompatible subjects into one thread.
    subject = re.sub(r'^(?:(?:re|fw|fwd):\s*)+', '', row['subject'] or '', flags=re.I).strip().casefold()
    return row['gm_thrid'], subject


def message_id(row, fingerprint):
    return f'mail-e.{fingerprint[:20]}.{row["gm_msgid"]}@experiment.example'


def remap_owner(row, owner, account):
    row = dict(row)
    def address(a):
        return account if a.lower() == owner.lower() else a
    row['from_email'] = address(row['from_email'])
    if not row['from_email']:
        row['from_email'] = account if '\\Sent' in json.loads(row['labels']) or is_draft(row) else 'unknown-sender@experiment.example'
    for field in ('to_addrs', 'cc_addrs'):
        row[field] = json.dumps([{**a, 'email': address(a.get('email', ''))}
                                for a in json.loads(row[field] or '[]')], ensure_ascii=False)
    for field in ('subject', 'body'):
        row[field] = re.sub(re.escape(owner), lambda _: account, row[field] or '', flags=re.I)
    return row


def mime_bytes(row, fingerprint, parent=None):
    msg = EmailMessage(policy=policy.SMTP)
    msg['From'] = formataddr((row['from_name'] or '', row['from_email'] or 'unknown-sender@experiment.example'))
    for field, header in [('to_addrs', 'To'), ('cc_addrs', 'Cc')]:
        parties = json.loads(row[field] or '[]')
        if parties:
            msg[header] = ', '.join(formataddr((a.get('name') or '', a.get('email') or '')) for a in parties)
    # EmailMessage rejects CR/LF in headers, so imported bodies cannot inject headers.
    msg['Subject'] = re.sub(r'[\r\n]+', ' ', row['subject'] or '')
    msg['Date'] = format_datetime(dt.datetime.fromtimestamp(row['received_ms'] / 1000, dt.timezone.utc))
    mid = message_id(row, fingerprint)
    msg['Message-ID'] = f'<{mid}>'
    if parent:
        msg['In-Reply-To'] = f'<{parent}>'
        msg['References'] = f'<{parent}>'
    if row['is_auto']:
        msg['Auto-Submitted'] = 'auto-generated'
    if row['is_list']:
        msg['List-ID'] = f'<list.{hashlib.sha256(row["from_email"].encode()).hexdigest()[:16]}.example>'
        msg['List-Unsubscribe'] = '<mailto:unsubscribe@experiment.example>'
    msg.set_content(row['body'] or '', charset='utf-8')
    if row['has_attachment']:
        # The dump retained only the flag. A harmless binary placeholder preserves has:attachment.
        msg.add_attachment(bytes(64), maintype='application', subtype='octet-stream', filename='sample-attachment.bin')
        msg.set_boundary('mail-e-' + hashlib.sha256(mid.encode()).hexdigest()[:24])
    return msg.as_bytes()


def label_names(row):
    original = json.loads(row['labels'] or '[]')
    flags = json.loads(row['flags'] or '[]')
    names = {SYSTEM[x] for x in original if x in SYSTEM}
    names.update(x for x in original if not x.startswith('\\') and not x.startswith('CATEGORY_'))
    names.add(CATEGORIES.get(row['category'], 'CATEGORY_PERSONAL'))
    if '\\Seen' not in flags:
        names.add('UNREAD')
    if '\\Flagged' in flags:
        names.add('STARRED')
    # SENT is assigned by Gmail for insertions whose From equals the authenticated account.
    return sorted(names)


def secure_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.token-')
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def authorize(credentials, token):
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        raise ValueError('Install dependencies first: python3 -m pip install -r gmail-import-requirements.txt')
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if Path(token).exists() else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            config = json.loads(Path(credentials).read_text())
            if 'installed' not in config:
                raise ValueError('OAuth credentials must be for a Desktop app.')
            flow = InstalledAppFlow.from_client_config(config, SCOPES, autogenerate_code_verifier=True)
            creds = flow.run_local_server(host='127.0.0.1', port=0, prompt='select_account consent',
                                          access_type='offline', timeout_seconds=300)
        secure_json(token, json.loads(creds.to_json()))
    return build('gmail', 'v1', credentials=creds, cache_discovery=False)


class Gmail:
    def __init__(self, service):
        self.api = service.users()

    @staticmethod
    def read(request):
        # Reads are retryable. Insertions deliberately are not (an acknowledgement can be lost).
        return request.execute(num_retries=4)

    def profile(self):
        return self.read(self.api.getProfile(userId='me'))

    def labels(self):
        return self.read(self.api.labels().list(userId='me')).get('labels', [])

    def create_label(self, name, hidden=False):
        # the dataset marker is for this script, not for the participant: hidden in Gmail's UI
        return self.api.labels().create(userId='me', body={'name': name,
            'labelListVisibility': 'labelHide' if hidden else 'labelShow',
            'messageListVisibility': 'hide' if hidden else 'show'}).execute(num_retries=0)

    def lookup(self, mid):
        return self.read(self.api.messages().list(userId='me', q=f'rfc822msgid:{mid}',
                                                 includeSpamTrash=True, maxResults=3)).get('messages', [])

    def get(self, mid):
        return self.read(self.api.messages().get(userId='me', id=mid, format='metadata',
                        fields='id,threadId,labelIds,internalDate,sizeEstimate'))

    # the reset between participants (gmail_reset.py): what it deletes and what it puts back
    def filters(self):
        return self.read(self.api.settings().filters().list(userId='me')).get('filter', [])

    def delete_filter(self, fid):
        self.api.settings().filters().delete(userId='me', id=fid).execute(num_retries=2)

    def delete_label(self, lid):
        self.api.labels().delete(userId='me', id=lid).execute(num_retries=2)

    def batch_modify(self, ids, add, remove):
        self.api.messages().batchModify(userId='me', body={'ids': ids, 'addLabelIds': add,
                                                            'removeLabelIds': remove}).execute(num_retries=2)

    def list_ids(self):
        ids, page = [], None
        while True:
            resp = self.read(self.api.messages().list(userId='me', includeSpamTrash=True, maxResults=500,
                                                      pageToken=page))
            ids += [m['id'] for m in resp.get('messages', [])]
            page = resp.get('nextPageToken')
            if not page:
                return ids

    def insert(self, raw, labels, thread=None, draft=False):
        body = {'raw': base64.urlsafe_b64encode(raw).decode()}
        if thread:
            body['threadId'] = thread
        if draft:
            return self.api.drafts().create(userId='me', body={'message': body}).execute(num_retries=0)['message']
        body['labelIds'] = labels
        return self.api.messages().insert(userId='me', internalDateSource='dateHeader', body=body).execute(num_retries=0)


class Checkpoint:
    def __init__(self, path, fingerprint, account):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        self.db = sqlite3.connect(path)
        existing_tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if existing_tables and not {'config', 'imports'} <= existing_tables:
            self.db.close()
            raise ValueError('Checkpoint path contains another database; refusing to modify it.')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS imports (
                source_id TEXT PRIMARY KEY, source_thread TEXT, mid TEXT, status TEXT,
                gmail_id TEXT, gmail_thread TEXT, metadata TEXT);''')
        for key, value in [('fingerprint', fingerprint), ('account', account.lower())]:
            got = self.db.execute('SELECT value FROM config WHERE key=?', (key,)).fetchone()
            if got and got[0] != value:
                self.db.close()
                raise ValueError('Checkpoint belongs to another dataset/account; do not reuse it.')
            self.db.execute('INSERT OR IGNORE INTO config VALUES (?,?)', (key, value))
        self.db.commit()

    def get(self, sid):
        return self.db.execute('SELECT * FROM imports WHERE source_id=?', (sid,)).fetchone()

    def pending(self, row, mid):
        self.db.execute('INSERT OR REPLACE INTO imports (source_id,source_thread,mid,status) VALUES (?,?,?,?)',
                        (row['gm_msgid'], row['gm_thrid'], mid, 'pending'))
        self.db.commit()

    def acknowledged(self, sid, result):
        # Save the acknowledgement BEFORE making another network request.
        self.db.execute('UPDATE imports SET status=?,gmail_id=?,gmail_thread=? WHERE source_id=?',
                        ('acknowledged', result['id'], result['threadId'], sid))
        self.db.commit()

    def complete(self, sid, metadata):
        self.db.execute('UPDATE imports SET status=?,metadata=?,gmail_id=?,gmail_thread=? WHERE source_id=?',
                        ('done', json.dumps(metadata), metadata['id'], metadata['threadId'], sid))
        self.db.commit()

    def count(self):
        return self.db.execute("SELECT count(*) FROM imports WHERE status='done'").fetchone()[0]


def transfer(gmail, rows, owner, fingerprint, account, checkpoint, *, limit=None, retry_uncertain=False):
    if gmail.profile()['emailAddress'].lower() != account.lower():
        raise ValueError('Signed-in Gmail does not match --account. No messages were imported.')
    labels = {x['name']: x['id'] for x in gmail.labels()}
    for system in set(SYSTEM.values()) | set(CATEGORIES.values()) | {'UNREAD'}:
        labels.setdefault(system, system)
    marker = f'{MARKER}/{fingerprint[:10]}'
    remote_ready = checkpoint.db.execute("SELECT value FROM config WHERE key='remote_ready'").fetchone()
    if marker in labels and not remote_ready:
        raise ValueError('Dataset label already exists but checkpoint is empty. Restore the checkpoint before importing.')
    checkpoint.db.execute("INSERT OR IGNORE INTO config VALUES ('remote_ready', 'yes')")
    checkpoint.db.commit()
    required = {marker}
    for r in rows:
        if not is_draft(r):
            required.update(label_names(r))
    for name in sorted(required - labels.keys()):
        labels[name] = gmail.create_label(name, hidden=name == marker)['id']
    # every thread already on Gmail, so a message put back by the reset (gmail_reset.py) joins its
    # thread even when it was the thread's first — the loop below only sees what came before it
    threads = {thread_key(r): (p['gmail_thread'], p['mid']) for r in rows
               if (p := checkpoint.get(r['gm_msgid'])) and p['status'] == 'done'}
    processed = 0
    for r in rows:
        sid = r['gm_msgid']
        previous = checkpoint.get(sid)
        if previous and previous['status'] == 'done':
            threads[thread_key(r)] = (previous['gmail_thread'], previous['mid'])
            continue
        if limit is not None and processed >= limit:
            break
        mid = message_id(r, fingerprint)
        if previous and previous['status'] == 'acknowledged':
            result = {'id': previous['gmail_id'], 'threadId': previous['gmail_thread']}
        else:
            result = None
            if previous and previous['status'] == 'pending':
                matches = gmail.lookup(mid)
                if len(matches) > 1:
                    raise ValueError('Duplicate Message-ID found on Gmail. Stop and review before resuming.')
                if matches:
                    result = matches[0]
                elif not retry_uncertain:
                    raise ValueError('Previous insert has an uncertain outcome. Wait for Gmail indexing, then rerun. '
                                     'Only after confirming it is absent use --retry-uncertain.')
            if result is None:
                parent = threads.get(thread_key(r))
                mapped = remap_owner(r, owner, account)
                raw = mime_bytes(mapped, fingerprint, parent[1] if parent else None)
                checkpoint.pending(r, mid)
                # Never automatically retry this write on a timeout or a server error — the
                # acknowledgement may have been lost. A quota refusal is the one exception:
                # Gmail rejects it before writing, so waiting out the minute and retrying is safe.
                for attempt in range(3):
                    try:
                        result = gmail.insert(raw, [labels[n] for n in label_names(r)] + [labels[marker]]
                                              if not is_draft(r) else [],
                                              parent[0] if parent else None, draft=is_draft(r))
                        break
                    except Exception as e:
                        if 'quota' not in str(e).lower() or attempt == 2:
                            raise
                        time.sleep(65)
            checkpoint.acknowledged(sid, result)
        for attempt in range(5):       # a just-inserted message can take a moment to become readable
            try:
                metadata = gmail.get(result['id'])
                break
            except Exception as e:
                if 'notfound' not in str(e).lower() or attempt == 4:
                    raise
                time.sleep(3)
        checkpoint.complete(sid, metadata)
        threads[thread_key(r)] = (metadata['threadId'], mid)
        processed += 1
        time.sleep(0.25)   # ponytail: ~240 msg/min keeps under Gmail's per-minute quota; token bucket if it still 403s
        if processed % 25 == 0:
            print(f'Imported/verified {checkpoint.count()} of {len(rows)} messages', flush=True)
    return processed


def validate_snapshot_path(path):
    path = Path(path)
    if path.exists():
        existing = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            kind = existing.execute("SELECT value FROM state WHERE key='dataset_type'").fetchone()
            if not kind or kind[0] != 'gmail-test-snapshot':
                raise ValueError('Snapshot path is not a previous Gmail test snapshot; refusing to replace it.')
        finally:
            existing.close()


def snapshot(path, rows, owner, account, checkpoint, gmail_labels):
    """Build mail-E's view of the imported subset using actual Gmail IDs, dates and sizes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    validate_snapshot_path(path)
    fd, temp = tempfile.mkstemp(prefix='.snapshot-', suffix='.db', dir=path.parent)
    os.close(fd)
    db = None
    try:
        db = sqlite3.connect(temp)
        db.executescript(SCHEMA)
        columns = INSERT_COLUMNS + ['category']
        for row in rows:
            saved = checkpoint.get(row['gm_msgid'])
            if not saved or saved['status'] != 'done':
                continue
            meta = json.loads(saved['metadata'])
            r = remap_owner(row, owner, account)
            r['gm_msgid'], r['gm_thrid'] = str(int(meta['id'], 16)), str(int(meta['threadId'], 16))
            r['received_ms'] = int(meta['internalDate'])
            r['size'] = int(meta.get('sizeEstimate', len(mime_bytes(r, 'snapshot'))))
            remote_labels = meta.get('labelIds', [])
            r['labels'] = json.dumps([REVERSE_SYSTEM.get(x, gmail_labels.get(x, x)) for x in remote_labels])
            r['flags'] = json.dumps(([] if 'UNREAD' in remote_labels else ['\\Seen']) +
                                   (['\\Flagged'] if 'STARRED' in remote_labels else []))
            r['category'] = next((k for k,v in CATEGORIES.items() if v in remote_labels), 'primary')
            db.execute(f'INSERT INTO messages ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})',
                       [r[c] for c in columns])
        db.execute('INSERT INTO state VALUES (?,?)', ('dataset_type', 'gmail-test-snapshot'))
        db.commit()
        db.close()
        db = None
        os.replace(temp, path)
    finally:
        if db:
            db.close()
        Path(temp).unlink(missing_ok=True)


@contextmanager
def exclusive_run(state_path):
    path = Path(str(state_path) + '.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Another import is using this checkpoint. Wait for it to finish.')
        yield
    finally:
        os.close(fd)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--plan', action='store_true', help='Offline validation only; no login or upload')
    mode.add_argument('--apply', action='store_true', help='Import into the explicitly named test account')
    p.add_argument('--db', default='demo.db')
    p.add_argument('--account', help='Exact address of the dedicated test Gmail account')
    p.add_argument('--credentials', default='.gmail-test/credentials.json')
    p.add_argument('--token', default='.gmail-test/token.json')
    p.add_argument('--state', default='.gmail-test/import-state.db')
    p.add_argument('--snapshot', default='.gmail-test/mail-e.db')
    p.add_argument('--limit', type=int, help='Maximum new/recovered messages in this run (e.g. 25)')
    p.add_argument('--retry-uncertain', action='store_true', help='Retry a pending insert only after manually confirming it is absent')
    args = p.parse_args()
    try:
        if args.limit is not None and args.limit < 1:
            raise ValueError('--limit must be positive')
        rows, owner, fingerprint = read_dataset(args.db)
        if args.plan:
            total_bytes = 0
            parents = {}
            for row in rows:
                raw = mime_bytes(row, fingerprint, parents.get(thread_key(row)))
                parents[thread_key(row)] = message_id(row, fingerprint)
                total_bytes += len(raw)
            print(json.dumps({'messages': len(rows), 'source_threads': len({r['gm_thrid'] for r in rows}), 'subject_compatible_thread_groups': len(parents),
                'drafts': sum(is_draft(r) for r in rows),
                'placeholder_attachments': sum(bool(r['has_attachment']) for r in rows),
                'mime_megabytes': round(total_bytes / 1000000, 2),
                'owner_alias': owner, 'all_mime_messages_valid': True,
                'network_requests': 0, 'translated': False}, indent=2))
            return
        if not args.account or not re.fullmatch(r'[^\s@]+@gmail\.com', args.account, re.I):
            raise ValueError('--account must name the new @gmail.com test account')
        if Path(args.snapshot).resolve() in {Path(args.db).resolve(), Path(args.state).resolve()}:
            raise ValueError('Snapshot must not overwrite the input database or checkpoint')
        validate_snapshot_path(args.snapshot)
        gmail = Gmail(authorize(args.credentials, args.token))
        with exclusive_run(args.state):
            checkpoint = Checkpoint(args.state, fingerprint, args.account)
            try:
                transfer(gmail, rows, owner, fingerprint, args.account, checkpoint,
                         limit=args.limit, retry_uncertain=args.retry_uncertain)
                snapshot(args.snapshot, rows, owner, args.account, checkpoint,
                         {x['id']: x['name'] for x in gmail.labels()})
                print(f'{checkpoint.count()}/{len(rows)} messages imported. mail-E database: {args.snapshot}')
            finally:
                checkpoint.db.close()
    except (ValueError, OSError, sqlite3.Error) as e:
        p.exit(1, f'Import stopped: {e}\n')


if __name__ == '__main__':
    main()
