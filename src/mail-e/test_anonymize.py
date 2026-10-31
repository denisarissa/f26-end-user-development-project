"""Self-contained regression checks for the v2 pseudonymiser; no real mailbox/network."""
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from anonymize import Anonymizer, build
from dump import SCHEMA, INSERT_COLUMNS
from serve import Dump

KEY = b'test-only-key'


def message(**over):
    r = dict(gm_msgid='real-message-001', gm_thrid='real-thread-001', uid=901,
             received_ms=1758000000000, date_header='PRIVATE HEADER',
             from_name='Alexandra Secretson', from_email='alexandra@private-company.com',
             to_addrs=json.dumps([{'name': 'Mailbox Owner', 'email': 'owner@private-mail.com'}]),
             cc_addrs=json.dumps([{'name': 'Benedict Secretley', 'email': 'benedict@private.net'}]),
             subject='Invoice for the project', body='Hello! Please pay EUR 249.00 by Friday.\n'
             'Alexandra Secretson; Secretson; benedict@private.net\n'
             'https://private-company.com/account?token=SUPERSECRET\n'
             'Contact: +48 501 234 567\nIBAN: PL12 3456 7890 1234 5678 9012 3456\n'
             'Address: ul. Tajna 17/2\nTracking: 1234567890123\n',
             body_truncated=0, labels=json.dumps(['\\Inbox', 'Secret collection', 'CATEGORY_UPDATES']),
             flags=json.dumps(['\\Seen', 'PRIVATE_FLAG']), is_list=1,
             list_id='Private list <staff.private-company.com>', is_auto=0,
             has_attachment=1, size=123456, category='updates')
    r.update(over)
    return r


def write_source(path, rows):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    cols = INSERT_COLUMNS + ['category']
    for r in rows:
        db.execute(f'INSERT INTO messages ({",".join(cols)}) VALUES ({",".join("?" for _ in cols)})',
                   [r[c] for c in cols])
    db.execute('INSERT INTO state VALUES (?,?)', ('private', 'DO NOT COPY THIS'))
    db.commit()
    db.close()


class Tests(unittest.TestCase):
    def test_all_fields_and_consistency(self):
        r = message()
        ps = Anonymizer([r], KEY)
        out = ps.row(r, 1)
        blob = json.dumps(out, ensure_ascii=False)
        for secret in ('Secretson', 'Secretley', 'private-company', 'private.net', 'private-mail',
                       'SUPERSECRET', '501 234 567', '3456 7890', '1234567890123', 'Tajna',
                       'Secret collection', 'PRIVATE_FLAG', 'PRIVATE HEADER', 'real-message', 'real-thread'):
            self.assertNotIn(secret, blob)
        self.assertIn('Please pay EUR 249.00 by Friday.', out['body'])
        self.assertIn(out['from_name'], out['body'])
        self.assertIn(json.loads(out['cc_addrs'])[0]['email'], out['body'])
        self.assertEqual(out['received_ms'], r['received_ms'])
        self.assertEqual(out['size'], r['size'])
        self.assertEqual(out['has_attachment'], 1)
        self.assertIn('\\Inbox', json.loads(out['labels']))
        self.assertEqual(json.loads(out['flags']), ['\\Seen'])
        self.assertTrue(out['from_email'].endswith('.example'))

    def test_same_display_name_multiple_addresses_and_domains(self):
        rows = [message(), message(from_email='alexandra.second@private-company.com'),
                message(from_email='alexandra@another.org')]
        ps = Anonymizer(rows, KEY)
        out = [ps.row(r, i) for i, r in enumerate(rows)]
        self.assertEqual(len({r['from_name'] for r in out}), 1)
        self.assertEqual(len({r['from_email'] for r in out}), 3)
        self.assertEqual(out[0]['from_email'].split('@')[1], out[1]['from_email'].split('@')[1])
        self.assertNotEqual(out[0]['from_email'].split('@')[1], out[2]['from_email'].split('@')[1])

    def test_original_language_and_meaning_are_not_rewritten(self):
        r = message(subject='Potwierdzenie zamówienia', body='Dziękuję! Spotkanie w piątek o 14:30. Kwota: 249,00 zł.')
        out = Anonymizer([r], KEY).row(r, 1)
        self.assertEqual(out['subject'], r['subject'])
        self.assertEqual(out['body'], r['body'])

    def test_quoted_contacts_unknown_addresses_and_bare_domains(self):
        r = message(body='Benedict Secretley replied. New contact: unknown@hidden.org; visit hidden.org.')
        ps = Anonymizer([r], KEY)
        out = ps.row(r, 1)
        self.assertNotIn('Benedict Secretley', out['body'])
        self.assertNotIn('hidden.org', out['body'])
        self.assertIn(ps.address('unknown@hidden.org'), out['body'])
        self.assertIn(ps.domain('hidden.org'), out['body'])

    def test_unicode_names_and_word_boundaries(self):
        r = message(from_name='Jürgen Weißmann', body='Jürgen Weißmann wrote. Weißmann replied. ABob is a code.')
        ps = Anonymizer([r, message(from_name='Bob')], KEY)
        out = ps.row(r, 1)
        self.assertNotIn('Weißmann', out['body'])
        self.assertIn('ABob is a code.', out['body'])
        self.assertIn(out['from_name'], out['body'])

    def test_phone_formats_do_not_remove_dates_or_amounts(self):
        ps = Anonymizer([message()], KEY)
        text = 'Call (212) 555-0199 or 501 234 567. Due 2026-10-27: EUR 123.45.'
        result = ps.scrub(text)
        self.assertNotIn('555-0199', result)
        self.assertNotIn('501 234 567', result)
        self.assertIn('2026-10-27: EUR 123.45', result)

    def test_extra_entities_and_ambiguous_surnames(self):
        rows = [message(from_name='Alexandra Secretson'), message(from_name='Benedict Secretson')]
        ps = Anonymizer(rows, KEY, extra_names=['Hidden Corporation'])
        a, b = [ps.row(r, i) for i, r in enumerate(rows)]
        self.assertNotEqual(a['from_name'], b['from_name'])
        self.assertEqual(a['from_name'].split()[-1], b['from_name'].split()[-1])
        self.assertNotIn('Hidden Corporation', ps.scrub('Ask Hidden Corporation for details.'))

    def test_deterministic_with_key_and_distinct_with_new_key(self):
        rows = [message(), message(from_name='Someone Else')]
        a, b = Anonymizer(rows, KEY), Anonymizer(list(reversed(rows)), KEY)
        self.assertEqual(a.row(rows[0], 1), b.row(rows[0], 1))
        self.assertNotEqual(a.row(rows[0], 1)['from_email'],
                            Anonymizer(rows, b'other-key').row(rows[0], 1)['from_email'])

    def test_database_source_untouched_and_mail_e_reads_threads_contacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp, 'source.db'), Path(tmp, 'safe.db')
            rows = [message(), message(gm_msgid='real-message-002', uid=902,
                    from_name='Mailbox Owner', from_email='owner@private-mail.com',
                    to_addrs=json.dumps([{'name': 'Alexandra Secretson', 'email': 'alexandra@private-company.com'}]),
                    labels=json.dumps(['\\Sent']), received_ms=1758000100000)]
            write_source(src, rows)
            before = hashlib.sha256(src.read_bytes()).digest()
            report = build(src, dst, key=KEY)
            self.assertEqual(before, hashlib.sha256(src.read_bytes()).digest())
            self.assertEqual(report['messages'], 2)
            self.assertEqual(report['threads'], 1)
            self.assertEqual(dst.stat().st_mode & 0o777, 0o600)
            dump = Dump(dst)
            self.assertEqual(len(dump.mailbox.messages), 2)
            self.assertEqual(len(dump.mailbox.contacts), 2)  # To and Cc on the sent message
            self.assertEqual(len({m.thread_id for m in dump.mailbox.messages}), 1)
            db = sqlite3.connect(dst)
            self.assertNotIn(('private', 'DO NOT COPY THIS'), db.execute('SELECT * FROM state').fetchall())
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            db.close()
            with self.assertRaises(ValueError): build(src, dst)
            with self.assertRaises(ValueError): build(src, src)


if __name__ == '__main__':
    unittest.main()
