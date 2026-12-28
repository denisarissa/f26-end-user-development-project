"""Offline reset test: a participant's changes undone against a fake Gmail. No OAuth/network."""
import json
from pathlib import Path
import tempfile

from gmail_import import Checkpoint, MARKER, label_names, transfer
import gmail_reset
from test_gmail_import import ACCOUNT, FINGERPRINT, OWNER, FakeGmail, safe_message


class FakeGmailWithReset(FakeGmail):
    def __init__(self):
        super().__init__()
        self.filters_ = [{'id': 'f1'}, {'id': 'f2'}]
        self.deleted_labels, self.modified, self._ids = [], [], {}

    def filters(self):
        return list(self.filters_)

    def delete_filter(self, fid):
        self.filters_ = [f for f in self.filters_ if f['id'] != fid]

    def delete_label(self, lid):
        self.deleted_labels.append(lid)
        self.created_labels = [n for n in self.labels() if n['id'] != lid]
        self.created_labels = [n['name'] for n in self.created_labels]

    def labels(self):        # ids must survive a deletion, so number from a stable list
        return [{'name': name, 'id': f'Label_{self._ids[name]}'} for name in self.created_labels]

    def create_label(self, name, hidden=False):
        self._ids.setdefault(name, len(self._ids))
        self.created_labels.append(name)
        return self.labels()[-1]

    def batch_modify(self, ids, add, remove):
        self.modified.append((sorted(ids), sorted(add), sorted(remove)))

    def list_ids(self):
        return list(self.saved)


def test_reset_undoes_a_participant():
    rows = [safe_message(gm_msgid='1', gm_thrid='1', labels=json.dumps(['\\Inbox', 'Invoices']), flags='[]',
                         category='updates'),
            safe_message(gm_msgid='2', gm_thrid='2', labels=json.dumps(['\\Inbox', '\\Starred']),
                         flags='["\\\\Seen"]', category='primary'),
            safe_message(gm_msgid='3', gm_thrid='3', labels=json.dumps([]), flags='["\\\\Seen"]',
                         category='promotions')]
    gmail = FakeGmailWithReset()
    with tempfile.TemporaryDirectory() as tmp:
        state = Checkpoint(Path(tmp, 'checkpoint.db'), FINGERPRINT, ACCOUNT)
        assert transfer(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state) == 3
        marker = f'{MARKER}/{FINGERPRINT[:10]}'
        ids = {name: lid for name, lid in ((x['name'], x['id']) for x in gmail.labels())}
        # the participant: a filter-made label, a label on message 1, message 3 deleted for good
        personal = gmail.create_label('Personal')['id']
        del gmail.saved[state.get('3')['gmail_id']]

        done = gmail_reset.reset(gmail, rows, OWNER, FINGERPRINT, ACCOUNT, state)

        assert done == {'filters': 2, 'labels': 1, 'reimported': 1, 'batches': 3}, done
        assert gmail.filters() == [] and gmail.deleted_labels == [personal]
        assert state.get('3')['status'] == 'done' and state.get('3')['gmail_id'] in gmail.saved
        by_message = {i: (add, remove) for ids_, add, remove in gmail.modified for i in ids_}
        add1, remove1 = by_message[state.get('1')['gmail_id']]
        assert add1 == sorted(['CATEGORY_UPDATES', 'INBOX', 'UNREAD', ids['Invoices'], ids[marker]]), add1
        assert 'TRASH' in remove1 and 'STARRED' in remove1 and 'CATEGORY_PERSONAL' in remove1
        add2, _ = by_message[state.get('2')['gmail_id']]
        assert 'STARRED' in add2 and 'UNREAD' not in add2
        add3, remove3 = by_message[state.get('3')['gmail_id']]
        assert 'INBOX' in remove3 and add3 == sorted(['CATEGORY_PROMOTIONS', ids[marker]]), add3
        assert set(label_names(rows[0])) <= {'CATEGORY_UPDATES', 'INBOX', 'UNREAD', 'Invoices'}


if __name__ == '__main__':
    test_reset_undoes_a_participant()
    print('ok')
