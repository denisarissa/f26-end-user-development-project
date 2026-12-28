"""Offline importer tests: fake Gmail, real MIME/checkpoint/snapshot code. No OAuth/network."""
from email import policy
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from anonymize import build
from gmail_import import (Checkpoint, MARKER, label_names, message_id, mime_bytes, read_dataset,
                         remap_owner, snapshot, thread_key, transfer, exclusive_run)
from test_anonymize import message, write_source
from serve import Dump

ACCOUNT = 'mail-e-test@gmail.com'
OWNER = 'owner@fictional.example'
FINGERPRINT = 'abcdef0123456789' * 4


def safe_message(**over):
    row = message(from_name='Cressida Wetherquill', from_email='cressida@fictional.example',
                  to_addrs=json.dumps([{'name': 'Mailbox Owner', 'email': OWNER}]),
                  cc_addrs='[]', subject='Project update', body='Please reply by Friday. ' + OWNER,
                  labels=json.dumps(['\\Inbox']), flags='[]', is_list=0, list_id=None)
    row.update(over)
    return row


class FakeGmail:
    def __init__(self, account=ACCOUNT):
        self.account = account
        self.writes = []
        self.created_labels = []
        self.saved = {}
        self.fail_after_insert = False
        self.fail_get_once = False

    def profile(self):
        return {'emailAddress': self.account}

    def labels(self):
        return [{'name': name, 'id': f'Label_{i}'} for i, name in enumerate(self.created_labels)]

    def create_label(self, name, hidden=False):
        self.created_labels.append(name)
        return self.labels()[-1]

    def insert(self, raw, labels, thread=None, draft=False):
        parsed = BytesParser(policy=policy.default).parsebytes(raw)
        gid = f'{len(self.saved) + 1000:016x}'
        meta = {'id': gid, 'threadId': thread or gid, 'labelIds': list(labels),
                'internalDate': '1758000000000', 'sizeEstimate': len(raw)}
        if draft:
            meta['labelIds'] = ['DRAFT']
        elif ACCOUNT in str(parsed['From']):
            meta['labelIds'].append('SENT')
        self.saved[gid] = (parsed, meta)
        self.writes.append({'raw': raw, 'labels': labels, 'thread': thread, 'draft': draft})
        if self.fail_after_insert:
            self.fail_after_insert = False
            raise TimeoutError('Server accepted the message; response was lost')
        return {'id': gid, 'threadId': meta['threadId']}

    def lookup(self, mid):
        return [{'id': k, 'threadId': m['threadId']} for k, (p, m) in self.saved.items()
                if str(p['Message-ID']).strip('<>') == mid]

    def get(self, mid):
        if self.fail_get_once:
            self.fail_get_once = False
            raise TimeoutError('Metadata read failed')
        return self.saved[mid][1]


class Tests(unittest.TestCase):
    def checkpoint(self, tmp):
        return Checkpoint(Path(tmp, 'checkpoint.db'), FINGERPRINT, ACCOUNT)

    def test_mime_preserves_text_cc_dates_and_creates_placeholder(self):
        row = safe_message(cc_addrs=json.dumps([{'name': 'Evander Quensthorpe', 'email': 'e@fictional.example'}]))
        mapped = remap_owner(row, OWNER, ACCOUNT)
        raw = mime_bytes(mapped, FINGERPRINT, 'parent@experiment.example')
        parsed = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertIn(ACCOUNT, str(parsed['To']))
        self.assertIn('e@fictional.example', str(parsed['Cc']))
        self.assertEqual(parsed.get_body().get_content().strip(), 'Please reply by Friday. ' + ACCOUNT)
        self.assertEqual(len(list(parsed.iter_attachments())), 1)
        self.assertEqual(str(parsed['In-Reply-To']), '<parent@experiment.example>')
        self.assertEqual(raw, mime_bytes(mapped, FINGERPRINT, 'parent@experiment.example'))
        self.assertNotIn('Bcc', parsed)

    def test_sent_and_draft_labels_are_not_manually_assigned(self):
        row = safe_message(labels=json.dumps(['\\Sent', '\\Draft', '\\Important', 'Collection-test']))
        self.assertNotIn('SENT', label_names(row))
        self.assertNotIn('DRAFT', label_names(row))
        self.assertIn('IMPORTANT', label_names(row))
        missing = remap_owner(safe_message(from_email='', labels=json.dumps(['\\Sent'])), OWNER, ACCOUNT)
        self.assertEqual(missing['from_email'], ACCOUNT)

    def test_wrong_account_stops_before_any_remote_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            gmail = FakeGmail('wrong@gmail.com')
            with self.assertRaises(ValueError):
                transfer(gmail, [safe_message()], OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertEqual(gmail.writes, [])
            self.assertEqual(gmail.created_labels, [])
            state.db.close()

    def test_batch_resume_and_thread_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            gmail = FakeGmail()
            rows = [safe_message(), safe_message(gm_msgid='second', subject='Re: Project update')]
            self.assertEqual(transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state, limit=1), 1)
            self.assertEqual(transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state), 1)
            self.assertEqual(transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state), 0)
            self.assertEqual(len(gmail.writes), 2)
            self.assertEqual(gmail.writes[1]['thread'], state.get(rows[0]['gm_msgid'])['gmail_thread'])
            state.db.close()

    def test_lost_acknowledgement_is_reconciled_without_duplicate_insert(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            gmail = FakeGmail()
            gmail.fail_after_insert = True
            rows = [safe_message()]
            with self.assertRaises(TimeoutError):
                transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertEqual(state.get(rows[0]['gm_msgid'])['status'], 'pending')
            transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertEqual(len(gmail.writes), 1)
            self.assertEqual(state.count(), 1)
            state.db.close()

    def test_unresolved_pending_insert_is_not_retried_blindly(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            row = safe_message()
            state.pending(row, message_id(row, FINGERPRINT))
            gmail = FakeGmail()
            with self.assertRaises(ValueError):
                transfer(gmail, [row], OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertEqual(gmail.writes, [])
            state.db.close()

    def test_metadata_failure_keeps_acknowledgement(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            gmail = FakeGmail()
            gmail.fail_get_once = True
            rows = [safe_message()]
            with self.assertRaises(TimeoutError):
                transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertEqual(state.get(rows[0]['gm_msgid'])['status'], 'acknowledged')
            transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertEqual(len(gmail.writes), 1)
            state.db.close()

    def test_draft_and_snapshot_for_mail_e(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            gmail = FakeGmail()
            rows = [safe_message(), safe_message(gm_msgid='draft', labels=json.dumps(['\\Draft']),
                                                from_email=OWNER, from_name='Mailbox Owner')]
            transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state)
            self.assertTrue(gmail.writes[-1]['draft'])
            self.assertEqual(gmail.writes[-1]['labels'], [])
            target = Path(tmp, 'snapshot.db')
            snapshot(target, rows, OWNER, ACCOUNT, state, {x['id']: x['name'] for x in gmail.labels()})
            dump = Dump(target)
            self.assertEqual(len(dump.mailbox.messages), 2)
            self.assertTrue(any('draft' in m.system for m in dump.mailbox.messages))
            self.assertEqual({m.id for m in dump.mailbox.messages}, {'1000', '1001'})
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            state.db.close()

    def test_source_database_is_never_accepted_as_checkpoint_or_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, 'source.db')
            write_source(source, [message()])
            original = source.read_bytes()
            with self.assertRaises(ValueError):
                Checkpoint(source, FINGERPRINT, ACCOUNT)
            state = self.checkpoint(tmp)
            with self.assertRaises(ValueError):
                snapshot(source, [], OWNER, ACCOUNT, state, {})
            self.assertEqual(source.read_bytes(), original)
            state.db.close()

    def test_dataset_validation_rejects_real_mail_and_reads_anonymised_mail(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp, 'source.db'), Path(tmp, 'safe.db')
            write_source(source, [message(labels=json.dumps(['\\Sent']))])
            with self.assertRaises(ValueError): read_dataset(source)
            build(source, target, key=b'test')
            rows, owner, fingerprint = read_dataset(target)
            self.assertEqual(len(rows), 1)
            self.assertTrue(owner.endswith('.example'))
            self.assertEqual(len(fingerprint), 64)

    def test_checkpoint_is_bound_to_account_and_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.checkpoint(tmp)
            state.db.close()
            for fingerprint, account in [('other', ACCOUNT), (FINGERPRINT, 'other@gmail.com')]:
                with self.assertRaises(ValueError): Checkpoint(Path(tmp, 'checkpoint.db'), fingerprint, account)

    def test_parallel_run_and_missing_checkpoint_are_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'checkpoint.db')
            with exclusive_run(path):
                with self.assertRaises(ValueError):
                    with exclusive_run(path): pass
            gmail = FakeGmail()
            gmail.create_label(f'{MARKER}/{FINGERPRINT[:10]}')
            for _ in range(2):
                state = Checkpoint(path, FINGERPRINT, ACCOUNT)
                with self.assertRaises(ValueError):
                    transfer(gmail, [safe_message()], OWNER, FINGERPRINT, ACCOUNT, state)
                state.db.close()
            self.assertEqual(gmail.writes, [])

    def test_incompatible_subjects_have_separate_thread_groups(self):
        self.assertEqual(thread_key(safe_message()), thread_key(safe_message(subject='Re: Project update')))
        self.assertNotEqual(thread_key(safe_message()), thread_key(safe_message(subject='New topic')))


if __name__ == '__main__':
    unittest.main()
