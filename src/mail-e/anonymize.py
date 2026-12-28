#!/usr/bin/env python3
"""Local, structure-preserving mailbox pseudonymisation (no translation or network).

python3 anonymize.py --db mail.db --out mail-anonymized-v2.db

Subjects and bodies retain their language and wording except for recognised identifiers.
This is NOT a guarantee of full anonymisation: context, dates, places and names appearing
only in prose can identify people. No source-to-alias mapping is written to the output.
"""
import argparse
import collections
import datetime as dt
import email.utils
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import tempfile
import unicodedata
from urllib.parse import urlsplit

from dump import SCHEMA, INSERT_COLUMNS
from export import SYSTEM

FIRST = ('Aurelian Cressida Evander Eulalia Isambard Lysandra Melisande Octavian '
         'Peregrine Philomena Seraphina Thelonious Amaryllis Cassander Demelza '
         'Elowen Florian Ginevra Leocadia Morwenna Ophelian Quintilian Rosamund '
         'Severian Theodora Valerian Wilhelmina Xanthe Ysolde Zephyrine').split()
LAST = ('Quensthorpe Wetherquill Vexenhurst Thistlemere Ashenbourne Brackenwythe '
        'Cressenthorne Davenquill Evernhurst Fernswick Gildenmere Haverthorne '
        'Iverquill Kestrelbourne Loxenwythe Merrivale Nettlehurst Orvenquill '
        'Peverthorne Quillenshaw Ravenwythe Sablehurst Thornquill Ulvermere '
        'Valenwick Westervane Yarrowhurst Zevenquill Briarcombe Caerlewyn '
        'Dunquenshaw Eldermere Fallowquill Greythorne Halverwyck Invercombe').split()
BRANDS = ('Velquorin Quenveris Asterquill Virellion Thalverne Cressovant '
          'Eldervex Orinthal Phaedriven Wynthoria Zevernith Caldrivane').split()
ROLES = {'noreply': 'no-reply', 'no-reply': 'no-reply', 'no_reply': 'no-reply',
         'info': 'info', 'kontakt': 'contact', 'contact': 'contact', 'biuro': 'office',
         'office': 'office', 'support': 'support', 'help': 'help', 'orders': 'orders',
         'newsletter': 'newsletter', 'news': 'news', 'billing': 'billing', 'alerts': 'alerts'}
CATS = {'primary', 'social', 'updates', 'forums', 'promotions'}
FLAGS = {'\\Seen', '\\Answered', '\\Flagged', '\\Deleted', '\\Draft', '\\Recent'}
EMAIL = r"[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+"
URL = r"(?:https?://|www\.)[^\s<>\"\u201c\u201d]+"
DOMAIN = r"(?<![\w@.-])(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+(?:com|org|net|edu|gov|info|biz|app|dev|io|ai|co|uk|pl|dk|de|fr|eu|se|no|fi|it|es|nl|be|ch|at|cz|us|ca|au|xyz|me)(?![\w-]|\.[a-zA-Z0-9])"
IBAN = r"\b[A-Z]{2}\d{2}(?:[ -]?\d){11,30}\b"
PHONE = r"(?<!\w)\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\w)|(?<!\w)(?:\+\d{1,3}[ .()-]*)?(?:\d{3}[ .-]){2}\d{3}(?!\w)|(?<!\w)\+\d[\d ()-]{7,20}\d(?!\w)"
LONG_NUMBER = r"(?<![\w.,])\d{9,34}(?![\w.,])"
TOKEN = r"\b(?=[A-Za-z0-9_-]{20,}\b)(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]+\b"
# Explicit street markers only; this does not claim to recognise every postal address.
STREET = r"\b(?:ul\.|ulica|al\.)[ \t]+[\w .'-]{2,55}?[ \t]+\d+[A-Za-z]?(?:/\d+)?\b"


def normal(value):
    return unicodedata.normalize('NFKC', value or '').strip().casefold()


def trie_pattern(strings):
    tree = {}
    for s in strings:
        node = tree
        for ch in s:
            node = node.setdefault(ch, {})
        node[''] = {}
    def emit(node):
        parts = [re.escape(ch) + emit(child) for ch, child in sorted(node.items()) if ch]
        out = '(?:' + '|'.join(parts) + ')' if len(parts) > 1 else (parts[0] if parts else '')
        return '(?:' + out + ')?' if '' in node and parts else out
    return emit(tree)


class Anonymizer:
    """One registry for the entire mailbox, including To, Cc and quoted correspondence."""
    def __init__(self, rows, key, extra_names=()):
        self.key = key
        self.counts = collections.Counter()
        self.names = {}
        self.name_terms = set()
        self.address_names = collections.defaultdict(collections.Counter)
        self.aliases = {}
        self.used_aliases = set()
        self.used_addresses = {}
        self.address_cache = {}
        self.domain_cache = {}
        self.used_domains = {}
        self.id_cache = {}
        self.used_ids = {}
        self.self_addresses = set()
        names = set(extra_names)
        for r in rows:
            parties = [{'name': r['from_name'], 'email': r['from_email']}]
            parties += json.loads(r['to_addrs'] or '[]') + json.loads(r['cc_addrs'] or '[]')
            if '\\Sent' in json.loads(r['labels'] or '[]'):
                self.self_addresses.add(normal(r['from_email']))
            for a in parties:
                addr, name = normal(a.get('email')), (a.get('name') or '').strip()
                if name:
                    names.add(name)
                    self.address_names[addr][name] += 1
        # Register full names first; aliases are allocated independently of row order.
        for name in sorted(names, key=lambda n: (normal(n), n)):
            if len(name) >= 3:
                self.names[normal(name)] = self.name(name)
                self.name_terms.add(name)
        # Surnames in signatures and quoted text. Ambiguous surnames remain ambiguous:
        # their replacement is shared by everyone with that surname.
        for name in sorted(names):
            if self.is_person(name):
                words = name.split()
                for word, kind in [(words[0], 'first'), (words[-1], 'last')]:
                    if len(word) >= 4 and normal(word) not in self.names:
                        self.names[normal(word)] = self.word_alias(word, kind)
                        self.name_terms.add(word)
        known = trie_pattern(sorted(self.name_terms))
        patterns = [('url', URL), ('email', EMAIL), ('iban', IBAN), ('phone', PHONE),
                    ('number', LONG_NUMBER), ('token', TOKEN), ('street', STREET), ('domain', DOMAIN)]
        if known:
            patterns.append(('name', r'(?<!\w)' + known + r'(?!\w)'))
        self.pattern = re.compile('|'.join(f'(?P<{k}>{v})' for k, v in patterns), re.I)

    def digest(self, kind, value, n=12):
        return hashlib.blake2b((kind + '\0' + normal(value)).encode(), key=self.key,
                               digest_size=32).hexdigest()[:n]

    @staticmethod
    def is_person(name):
        words = name.split()
        companies = {'team', 'support', 'bank', 'office', 'store', 'shop', 'university',
                     'group', 'newsletter', 'news', 'service', 'services', 'account',
                     'noreply', 'no-reply', 'sp.', 'ltd', 'inc', 'centrum', 'sklep', 'zespół'}
        return (2 <= len(words) <= 4 and all(re.fullmatch(r"[^\W\d_][^\W\d_'-]*['-]?[^\W\d_]*", w)
                                          for w in words)
                and not any(normal(w) in companies for w in words))

    def word_alias(self, word, kind):
        choices = FIRST if kind == 'first' else LAST
        return choices[int(self.digest(kind, word, 8), 16) % len(choices)]

    def name(self, original):
        k = normal(original)
        if not k:
            return ''
        if k not in self.aliases:
            if self.is_person(original):
                words = original.split()
                alias = f'{self.word_alias(words[0], "first")} {self.word_alias(words[-1], "last")}'
            else:
                a = int(self.digest('brand', k, 8), 16)
                alias = f'{BRANDS[a % len(BRANDS)]} {LAST[(a // len(BRANDS)) % len(LAST)]}'
            if alias in self.used_aliases:
                first, last = alias.split(' ', 1)
                start = int(self.digest('name-collision', k, 8), 16)
                for offset in range(len(FIRST) * len(LAST)):
                    middle = FIRST[(start + offset) % len(FIRST)]
                    ending = LAST[((start + offset) // len(FIRST)) % len(LAST)]
                    candidate = f'{first} {middle} {last}' if offset < len(FIRST) else f'{first} {middle} {last}-{ending}'
                    if candidate not in self.used_aliases:
                        alias = candidate
                        break
                else:
                    raise ValueError('Fictional name pool exhausted')
            self.used_aliases.add(alias)
            self.aliases[k] = alias
        return self.aliases[k]

    def domain(self, original):
        original = normal(original).rstrip('.')
        if original not in self.domain_cache:
            root = self.digest('domain', original, 10)
            alias = f'{BRANDS[int(root[:6], 16) % len(BRANDS)].lower()}-{root[6:]}.example'
            if alias in self.used_domains and self.used_domains[alias] != original:
                alias = f'{root}.example'
            self.domain_cache[original] = alias
            self.used_domains[alias] = original
        return self.domain_cache[original]

    def address(self, original):
        addr = normal(original)
        if not addr:
            return ''
        if addr not in self.address_cache:
            local, _, domain = addr.rpartition('@')
            choices = self.address_names.get(addr, {})
            name = sorted(choices, key=lambda n: (-choices[n], normal(n), n))[0] if choices else ''
            prefix = ROLES.get(local)
            if not prefix:
                prefix = self.name(name).lower().replace(' ', '.') if name else 'correspondent'
            # Keep distinct addresses distinct, even when their display name is identical.
            candidate = f'{prefix}.{self.digest("address", addr, 8)}@{self.domain(domain or addr)}'
            if candidate in self.used_addresses and self.used_addresses[candidate] != addr:
                raise ValueError('Pseudonym address collision; use a different key')
            self.used_addresses[candidate] = addr
            self.address_cache[addr] = candidate
        return self.address_cache[addr]

    def identifier(self, value, kind='message'):
        key = (kind, str(value))
        if key not in self.id_cache:
            result = str(100000000000000000 + int(self.digest(kind, str(value), 15), 16))
            if (kind, result) in self.used_ids and self.used_ids[kind, result] != str(value):
                raise ValueError('Identifier collision')
            self.used_ids[kind, result] = str(value)
            self.id_cache[key] = result
        return self.id_cache[key]

    def scrub(self, value):
        def replace(m):
            kind, original = m.lastgroup, m.group()
            self.counts[kind] += 1
            if kind == 'name':
                return self.names[normal(original)]
            if kind == 'email':
                return self.address(original)
            if kind == 'domain':
                return self.domain(original)
            if kind == 'url':
                # Drop tracking paths, query strings, credentials and anchors. No live links.
                value = original.rstrip('.,;!?)')
                try:
                    host = urlsplit(value if '://' in value else 'https://' + value).hostname or value
                except ValueError:
                    host = value
                return f'https://{self.domain(host)}/ref/{self.digest("url", value)}' + original[len(value):]
            if kind == 'iban':
                return '[account-' + self.digest('account', re.sub(r'\s|-', '', original), 10) + ']'
            if kind == 'street':
                return '[address-' + self.digest('street', original, 10) + ']'
            if kind in ('number', 'phone'):
                canonical = re.sub(r'\D', '', original)
                return '[' + ('phone' if kind == 'phone' else 'reference') + '-' + self.digest(kind, canonical, 10) + ']'
            return '[reference-' + self.digest(kind, original, 10) + ']'
        # One pass over the source: generated aliases are never scrubbed again.
        return self.pattern.sub(replace, value or '')

    def party(self, a):
        return {'name': self.name(a.get('name') or ''), 'email': self.address(a.get('email') or '')}

    def row(self, r, uid):
        out = dict(r)
        out['gm_msgid'] = self.identifier(r['gm_msgid'])
        out['gm_thrid'] = self.identifier(r['gm_thrid'] or r['gm_msgid'], 'thread')
        out['uid'] = uid
        for field in ('to_addrs', 'cc_addrs'):
            out[field] = json.dumps([self.party(a) for a in json.loads(r[field] or '[]')], ensure_ascii=False)
        out['from_name'] = self.name(r['from_name'] or '')
        out['from_email'] = self.address(r['from_email'] or '')
        for field in ('subject', 'body'):
            out[field] = self.scrub(r[field])
        # Rebuild this header instead of copying arbitrary original header text.
        ms = r['received_ms']
        out['date_header'] = email.utils.format_datetime(dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc)) if ms else ''
        labels = []
        for label in json.loads(r['labels'] or '[]'):
            if label in SYSTEM or label in {f'CATEGORY_{c.upper()}' for c in CATS}:
                labels.append(label)
            else:
                labels.append('Collection-' + self.digest('label', label, 8))
        out['labels'] = json.dumps(labels)
        out['flags'] = json.dumps([f for f in json.loads(r['flags'] or '[]') if f in FLAGS])
        out['category'] = r['category'] if r['category'] in CATS else 'primary'
        out['list_id'] = f'list-{self.digest("list", r["list_id"] or r["from_email"])}@{self.domain("lists")}' if r['is_list'] else None
        # size remains the original message size for existing size-filter experiments;
        # the dump has no attachment bytes, so this is NOT the size of a rebuilt MIME mail.
        return out


def build(source, target, *, key=None, extra_names=()):
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file():
        raise ValueError('Source database does not exist')
    if target.exists() or source == target:
        raise ValueError('Output already exists; refusing to overwrite any database')
    db = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute('SELECT * FROM messages ORDER BY received_ms, gm_msgid').fetchall()
    finally:
        db.close()
    if not rows:
        raise ValueError('Source mailbox is empty')
    ps = Anonymizer(rows, key or secrets.token_bytes(32), extra_names)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.anonymize-', suffix='.db', dir=target.parent)
    os.close(fd)
    conn = None
    try:
        conn = sqlite3.connect(temp)
        conn.executescript(SCHEMA)
        columns = INSERT_COLUMNS + ['category']
        sql = f'INSERT INTO messages ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})'
        for i, original in enumerate(rows, 1):
            safe = ps.row(original, i)
            conn.execute(sql, [safe[c] for c in columns])
        conn.execute('INSERT INTO state VALUES (?,?)', ('dataset_type', 'pseudonymised-original-language-v2'))
        conn.commit()
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        report = {
            'messages': len(rows), 'threads': len({r['gm_thrid'] or r['gm_msgid'] for r in rows}),
            'senders': len({normal(r['from_email']) for r in rows}),
            'owner_aliases': sorted(ps.address(a) for a in ps.self_addresses if a),
            'replacements': dict(sorted(ps.counts.items())),
            'translation': False, 'original_language_preserved': True,
            'new_scenarios_added': 0,
            'limitations': [
                'Pseudonymisation, not a guarantee of full anonymity.',
                'Names found only in prose, locations and identifying context may remain.',
                'Original dates, amounts, thread structure and attachment flags are retained.',
                'Source bodies already truncated by dump.py remain truncated.',
                'Stored size is the source MIME size; no attachment files are copied.',
                'Filters using original names or addresses must be recreated for these aliases.',
            ],
        }
        conn.close()
        conn = None
        # Atomic publication without replacing an existing file, including a racing writer.
        os.link(temp, target)
    finally:
        if conn:
            conn.close()
        Path(temp).unlink(missing_ok=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--db', default='mail.db')
    p.add_argument('--out', default='mail-anonymized-v2.db')
    p.add_argument('--entities', help='Local JSON list of extra names/organisations to replace, e.g. export/entities.json')
    args = p.parse_args()
    try:
        extra = json.loads(Path(args.entities).read_text()) if args.entities else []
        if not isinstance(extra, list) or not all(isinstance(x, str) and len(x.strip()) >= 3 for x in extra):
            raise ValueError('Entity file must contain a JSON list of names (at least 3 characters)')
        report = build(args.db, args.out, extra_names=extra)
    except (ValueError, sqlite3.Error) as e:
        p.exit(1, f'Cannot build mailbox: {e}\n')
    print(json.dumps(report, indent=2))
    print(f'Created {args.out}. Review before sharing; this is pseudonymised data.')


if __name__ == '__main__':
    main()
