#!/usr/bin/env python3
"""Put the test Gmail account back to the imported baseline, between two participants.

    python3 gmail_reset.py --account TEST@gmail.com

What a participant can change in the account: create filters, create labels, and — by
ticking "also apply filter to matching conversations", or by hand — label, star, archive,
trash, mark read, move to another tab. In Gmail every one of those is a label on the message
(INBOX, UNREAD, STARRED, IMPORTANT, TRASH, SPAM, CATEGORY_*, the user's labels), so the reset
is: delete every filter, delete every label the import did not create, and put each
imported message's labels back to what the dataset says — the same `label_names` the import
asked Gmail for. The checkpoint maps dataset ids to Gmail ids; a message a participant
deleted for good is imported again from the dataset. One batchModify per distinct label
set (up to 1 000 messages each), so 13 000 messages take about a minute.

Self-check: python3 test_gmail_reset.py
"""
import argparse
import collections
from pathlib import Path
import re
import sqlite3

import gmail_import as g

TOGGLES = {'INBOX', 'UNREAD', 'STARRED', 'IMPORTANT', 'TRASH', 'SPAM'} | set(g.CATEGORIES.values())
# SENT and DRAFT are Gmail's own and cannot be set through modify; the import never toggles them either


def plan(rows, checkpoint, label_ids, marker):
    """{(add, remove): [gmail ids]} — what batchModify must do so every imported message
    carries exactly its dataset labels (among the ones a participant can change)."""
    ours = TOGGLES | {lid for lid in label_ids.values() if lid.startswith('Label_')}   # never SENT, DRAFT, CHAT
    groups = collections.defaultdict(list)
    for r in rows:
        if g.is_draft(r):
            continue
        saved = checkpoint.get(r['gm_msgid'])
        if not saved or saved['status'] != 'done':
            continue
        want = {label_ids.get(n, n) for n in g.label_names(r)} | {label_ids[marker]}
        add, remove = want & ours, ours - want
        groups[(tuple(sorted(add)), tuple(sorted(remove)))].append(saved['gmail_id'])
    return groups


def reset(gmail, rows, owner, fingerprint, account, checkpoint):
    if gmail.profile()['emailAddress'].lower() != account.lower():
        raise ValueError('Signed-in Gmail does not match --account. Nothing was changed.')
    marker = f'{g.MARKER}/{fingerprint[:10]}'
    done = {'filters': 0, 'labels': 0, 'reimported': 0, 'batches': 0}

    for f in gmail.filters():
        gmail.delete_filter(f['id'])
        done['filters'] += 1

    # the labels the import created, by name; everything else a participant made
    ours = {marker} | {n for r in rows if not g.is_draft(r) for n in g.label_names(r)}
    for label in gmail.labels():
        if label['id'].startswith('Label_') and label['name'] not in ours:
            gmail.delete_label(label['id'])
            done['labels'] += 1
    label_ids = {x['name']: x['id'] for x in gmail.labels()}
    for name in sorted(ours - TOGGLES - label_ids.keys()):   # a baseline label the participant deleted
        label_ids[name] = gmail.create_label(name, hidden=name == marker)['id']

    # deleted for good: forget them in the checkpoint and let the importer put them back
    on_gmail = set(gmail.list_ids())
    missing = [r['gm_msgid'] for r in rows if (s := checkpoint.get(r['gm_msgid']))
               and s['status'] == 'done' and s['gmail_id'] not in on_gmail]
    if missing:
        checkpoint.db.executemany('DELETE FROM imports WHERE source_id=?', [(m,) for m in missing])
        checkpoint.db.commit()
        done['reimported'] = g.transfer(gmail, rows, owner, fingerprint, account, checkpoint)

    for (add, remove), ids in plan(rows, checkpoint, label_ids, marker).items():
        for i in range(0, len(ids), 1000):
            gmail.batch_modify(ids[i:i + 1000], list(add), list(remove))
            done['batches'] += 1
    return done


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--db', default='demo.db')
    p.add_argument('--account', required=True, help='Exact address of the dedicated test Gmail account')
    p.add_argument('--credentials', default='.gmail-test/credentials.json')
    p.add_argument('--token', default='.gmail-test/token.json')
    p.add_argument('--state', default='.gmail-test/import-state.db')
    p.add_argument('--snapshot', default='.gmail-test/mail-e.db')
    args = p.parse_args()
    try:
        if not re.fullmatch(r'[^\s@]+@gmail\.com', args.account, re.I):
            raise ValueError('--account must name the @gmail.com test account')
        rows, owner, fingerprint = g.read_dataset(args.db)
        if not Path(args.state).exists():
            raise ValueError('No import checkpoint — run gmail_import.py first; there is nothing to reset to.')
        gmail = g.Gmail(g.authorize(args.credentials, args.token))
        with g.exclusive_run(args.state):
            checkpoint = g.Checkpoint(args.state, fingerprint, args.account)
            try:
                done = reset(gmail, rows, owner, fingerprint, args.account, checkpoint)
                g.snapshot(args.snapshot, rows, owner, args.account, checkpoint,
                           {x['id']: x['name'] for x in gmail.labels()})
            finally:
                checkpoint.db.close()
        print(f"Reset: {done['filters']} filters and {done['labels']} labels removed, "
              f"{done['reimported']} messages imported again, labels restored in {done['batches']} batches.")
    except (ValueError, OSError, sqlite3.Error) as e:
        p.exit(1, f'Reset stopped: {e}\n')


if __name__ == '__main__':
    main()
