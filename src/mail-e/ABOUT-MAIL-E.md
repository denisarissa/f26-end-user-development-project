# mail-E — what it is, and what it is not

*Working name in the course note: Lookahead. The app (the study replica) lives in its own
repository; this one holds the part that runs against a mailbox — a synthetic one by default,
or your own.*

## What it is

**A live-programming preview for Gmail filters.** While you type a filter in Gmail's native
search-options / "Create filter" dialog — the panel mirrors it and has no fields of its own — it shows,
on every keystroke, how many messages of *your* mailbox that filter would catch, which ones,
what is risky about them, and which of your existing filters already act on the same mail.
Gmail shows you a number only after you click *Create filter*, and only the number.

Four pieces, all in this repository:

| piece | role |
|---|---|
| `dump.py` → `mail.db` | a read-only IMAP copy of the mailbox: headers, bodies, labels, Gmail's tabs, thread ids |
| `synth.py` → `demo.db` | a synthetic mailbox of the same schema and shape, built on the numbers of `export.py --stats` and nothing else — what the group shares |
| `serve.py` (+ `matcher.py`, `rules.py`) | loads the dump once, answers `/match` in milliseconds; parses a Gmail filter export into rules and computes collisions |
| `extension/` | a Chrome side panel with no fields of its own, painted in Gmail's theme, and a content script that reads Gmail's dialog — and Gmail's colours — into it |

**The semantics are the app's.** `matcher.py` is a function-by-function port of the mail-E
app's `src/domain/query.ts` and `match.ts`, with every test case ported and the parse trees
and evaluations diffed against the TypeScript. A count here is the count the app's
simulator gives for the same `Match`. That is the point: the study's replica inbox and this
real inbox answer the same question the same way.

**It is the note's §5 "Chrome side-panel extension" and its "match preview"** — the baseline
condition's match-only preview, made real — plus the verification half the concept note's
*Verdict* asks for: **test cases** (a message marked *must* / *must not* match, a verdict
line re-run on every keystroke), near misses, the search-versus-filter count, the rate and
the last match, split conversations and plain-sentence hints read off the numbers; plus
risk flags on the matched set (`risk.ts`, the action-independent ones) and collisions
grouped by rule pair (DESIGN D14: *"'Receipts' also acts on 11 of these mails"*), now with
the contradiction named and the user's own filters checked against each other.

**It is an EUD/EUSE instrument for one person's mailbox** — the shared synthetic one, or
their own. The user is the only audience; nothing leaves the machine.

## What it is not

**Not the Lookahead simulator.** There is no clock, no timeline, no pending timers, no
"after 15 days", no hidden next month, no gold intents, no scoring. It answers *what matches
now*, not *what would happen*. Families A–H, the clock anchor, retroactivity as a
consequence, the four-lane preview, the approval queue — all of that is the app, not this.

**Not the study tool.** The study runs on a constructed mailbox with seeded faults, in a
replica UI, with consent that says nothing real is touched (note §5, §7). This runs on
whatever mailbox it is given: by default the synthetic `demo.db`, nobody's mail;
pointed at a real dump, real mail full of other people's personal data. A real dump is for
building, calibrating and demoing on its owner's machine — never for a participant, never
committed, never shared. What the group's repository shares is the generator (`synth.py`)
and its sample filters; the dump, the filter export and the `.env` are gitignored.

**Not a Gmail client and not a filter manager.** It never creates, edits or deletes a
filter, never labels, archives or trashes a message, never writes to Gmail at all. The IMAP
session is read-only and fetches with `BODY.PEEK`, so it does not even mark mail as read.
The content script only reads the dialog. If you want the filter, you still click Gmail's
own *Create filter*.

**Not live-synced.** The panel is live against the *dump*, not against Gmail. New mail
appears after the next `dump.py` run and `POST /reload`. When Gmail's own count on the
"also apply to N matching conversations" line differs from mail-E's, that lag is the first
reason; the panel says so rather than declaring one of them wrong.

**Not Gmail's search engine.** The criteria are exactly the search-options dialog's
nine — From, To, Subject, Has the words, Doesn't have, Size, Date within, Search, Has
attachment — of which Date within and Search are *search only*: Gmail drops them when the
filter is created, so the panel counts the search and the filter separately. The query
language inside *has the words* is the app's deliberate subset: words, `OR`, `{a b}`,
`"phrases"`, `-term`, `from:`/`to:`/`subject:` scopes. Gmail operators outside it (`list:`,
`is:`, `older_than:`, `in:`, `filename:`, …) are not evaluated; in an imported filter they
are pulled out and the rule is marked *approximated*. Size compares the raw message size,
the number Gmail's own `larger:`/`smaller:` use.
`To:` matches To only, not Cc. Contacts are "people you have written to", not Google
Contacts. Matching folds diacritics (`zamówienie` = `zamowienie`), which Gmail also does,
but it does not stem (`zamowienia` ≠ `zamowienie`).

**Not stable against Gmail's DOM.** The mirror is built on what Gmail rendered on
2026-09-24 (`extension/content.js` documents it: classes `aQa`…`aP9`, `bs1`, `btj`, the
`#create-filter/` hash). It falls back to label text in Polish and English and to row order,
and the hash is a second source of truth, but when Gmail changes its markup the mirror can
go quiet. The panel keeps working on its own; `probe-gmail.js` re-derives the facts and
`extension/test/` holds a replica of the dialog so the wiring is testable without Gmail.

**Not an eye tracker.** The panel's *gaze* (WebGazer.js, GPLv3, not shipped — fetched by
hand into `extension/vendor/`, loaded only when pressed) is a webcam estimate good to a block of the panel, not a
word; it is a prototype of the study's "was the stage looked at" measure, runs entirely in
the page, records nothing, and needs its own consent line before any participant sees it.

**Not a product.** Localhost, one user, a development API key's worth of ambition. The
ceilings are marked in the code (`ponytail:` comments) and in the README's checks section.

## Where it sits

- Course note: `mail-automation-timeline-preview.md` — §3 rule language, §4 fault taxonomy,
  §5 tool, D14 collisions.
- The app (Lookahead / mail-e): its `src/domain/` is the reference for every semantic
  decision here.
- This repository: read [README.md](README.md) for how to run it.
