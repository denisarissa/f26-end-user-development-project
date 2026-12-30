# mail-E

mail-E is a Chrome side panel that shows what a Gmail filter will catch while it is being
written. It reads the fields of Gmail's own search options / *Create filter* dialog and, on
every change, counts the matching conversations in a local copy of the mailbox. It never
writes to Gmail.

The panel shows the number of matching conversations, a warning when the wording is read
differently by Gmail (a lower-case `or`, a comma, a phrase without quotes), sender addresses
that contain what is typed in *From*, close matches when a field matches nothing, the top
senders behind the match, and the count of the saved filter when Gmail drops a field.

## Requirements

- Python 3.11 or newer. The server uses the standard library only.
- Google Chrome.

## Run it

1. Start the server from this directory:
   ```bash
   ./serve.py
   ```
   On a fresh clone it builds `demo.db`, the synthetic mailbox of 13 000 messages used in the
   study (`synth.py`, seed 7). It listens on `127.0.0.1:8765` and prints the panel's URL. If
   a `mail.db` is present it is served instead; `./serve.py --db demo.db` selects the
   synthetic mailbox.
2. Load the extension: `chrome://extensions` → *Developer mode* → *Load unpacked* → the
   `extension/` folder.
3. Open Gmail and click the mail-E icon. The side panel opens.
4. Open Gmail's search options or *Create filter* and type. The panel follows every change.

Without Chrome, the URL that `serve.py` prints
(`http://127.0.0.1:8765/extension/panel.html?port=8765`) opens the same panel as a plain
page, without the link to Gmail's dialog.

## Tests

```bash
python3 test_mailbox.py && python3 test_matcher.py && python3 test_rules.py && python3 test_serve.py && python3 test_synth.py
```

The tests need no network and no test framework. `extension/test/` holds two pages that
check the extension in headless Chrome against a copy of Gmail's dialog.

## What is where

| File | Role |
|---|---|
| `extension/` | `content.js` reads Gmail's filter dialog and sends a snapshot on every change; `panel.html`, `panel.js` and `panel.css` are the side panel |
| `serve.py` | the local server: loads the mailbox once and answers `POST /match` on every change |
| `matcher.py` | Gmail's matching rules: whole words, `OR`, quoted phrases, the From, To and Subject fields |
| `rules.py` | reads a Gmail filter export (`mailFilters.xml`) |
| `synth.py` | builds the synthetic mailbox `demo.db` |
| `dump.py` | copies a real Gmail mailbox, read-only, over IMAP into `mail.db` (see `.env.example`) |
| `score.py` | scores a participant's exported filters against the tasks (precision, recall, F1) |
| `TASKS.md`, `TASKS-B.md` | the two task sets with the ideal filters and counts |
| `tasks-for-user-A.md`, `tasks-for-user-B.md` | the task sheets given to participants |
| `gmail_import.py`, `gmail_reset.py`, `*.command` | load the synthetic mailbox into a test Gmail account and reset it between participants (need the packages in `gmail-import-requirements.txt`) |
| `anonymize.py`, `export.py` | pseudonymise a mailbox dump and export it as JSON |
| `probe-gmail.js`, `probe-theme.js` | DevTools snippets that record the markup and colours of Gmail's dialog for the tests |
| `filters.sample.xml` | sample filters loaded when there is no `filters.xml` |

## Data

The demo mailbox is synthetic and every address in it ends in `.example`. Real mail and
credentials stay out of the repository: `*.db`, `.env`, `filters.xml` and `export/` are in
`.gitignore` and must not be committed.

## Limitations

mail-E is a prototype. The local copy of the mailbox is not synchronised with Gmail, and the
matcher covers only part of Gmail's search operators (for example, `list:`, `older_than:` and
`filename:` are not evaluated).

## License

MIT, see [LICENSE](LICENSE).
