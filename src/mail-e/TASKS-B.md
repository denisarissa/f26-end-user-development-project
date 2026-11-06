# Experiment tasks — set B

The second task set for the A/B design: twelve tasks, and a thirteenth on the date a filter cannot hold, over the same synthetic
mailbox
`demo.db` (`./synth.py`, seed 7, 13 000 messages) as [TASKS.md](TASKS.md), one for one.
Task *n* here has the shape of task *n* there — the same boxes, the same trap, the same
panel element under test — with other senders, words and labels, so that a participant who
did set A in one condition meets the same difficulties with new surface in set B.
The participant's sheet — the task texts alone, nothing below — is
[tasks-for-user-B.md](tasks-for-user-B.md).

**Scoring, control path, panel elements:** as in TASKS.md. A task is solved when the saved
filter's criteria select exactly the ideal set and the action is the one asked; "also
correct" forms count as solved; both groups are scored after the session by running the
criteria through the panel (`POST /match`) or Gmail search.

**Where the numbers come from.** Every ideal, alternative and wrong turn below (94 criteria)
was counted on 2026-11-03 twice: through the panel's own matcher on `demo.db`, and through
Gmail's search on the test account (`messages.list(q=…)` and `threads.list(q=…)`, paged).
Plain numbers are messages, the number in brackets is the conversations Gmail's list and
pager show. 91 of the 94 agree to the message. The three that do not are all the
multi-word *Doesn't have* forms of task 7 — see the box in task 7, it concerns task 7 of
set A too. Task 13 was added and counted the same way on 2026-11-06 (8 criteria, zero
differences).

**What differs from set A, said up front.** Task 5 uses the same sender as 5A (Fjord Bank,
its two other kinds) because no other sender has subject kinds that fall into the
unquoted-phrase trap as cleanly. Task 8 loses part of one shop under *Subject*, not a whole
shop, because Kiosk24 (in set A) is the only shop whose receipts say "receipt" in the body
only. Task 11 keeps the city in the body, so the box is *Has the words*, not *Subject*.
Task 12 has no person with two addresses (Anna Kowalska is the only one); the two-address
element sits in task 2 (Bramble & Co) and task 8 instead. Task 7 is a smaller set (314
against 5 148) with the same mechanics.

**Labels** "Shop", "Bots", "Bank", "Campus", "Finance", "Hotels", "Friends" and "June" are created
by the participant in the action step (*Apply the label* → *New label…*), as in set A;
task 1 uses the built-in *Categorise as: Updates*. `gmail_reset.py` deletes every label the
import did not create.

---

### 1 · Kiosk24, every address → Updates  *(warm-up: Top senders)*

**Task.** Kiosk24 sends you emails from two different addresses: one for your orders and
one for deals. Make a filter that catches all emails from Kiosk24, from both addresses,
and puts them in the Updates category.

**Ideal.** From `kiosk24.example` → Categorise as: Updates. **325** (325). Also correct:
From `kiosk24`.

**Wrong turns.** One address only: `orders@kiosk24.example` 130, `deals@kiosk24.example`
195. `kiosk` 0 — Gmail matches whole words, a shortened name finds nothing, and the panel
shows the red box with *Things to check* naming `kiosk24`. Top senders lists both rows,
*Kiosk24 130* and *Kiosk24 Deals 195*, under `kiosk24`.

**Without mail-E.** Search `kiosk24`, read the two sender names in the list and hover them
for the addresses; how many each sends needs one search per address.

### 2 · Bramble & Co, both addresses → label "Shop"  *(warm-up: Top senders)*

**Task.** The shop Bramble & Co writes to you from two different email addresses. Make a
filter that catches its emails from both addresses and gives them the label "Shop".

**Ideal.** From `bramble.example` → Apply the label: Shop. **325** (325). Also correct:
From `bramble`, From `"bramble & co"`, From `no-reply@bramble.example OR news@bramble.example`.

**Wrong turns.** `news@bramble.example` alone 195 (the other address has 130);
`no-reply@bramble.example` alone 130. Top senders shows the two rows with the same name,
*Bramble & Co*, and different addresses — the same picture as Anna Kowalska in set A.

**Without mail-E.** Search `bramble`; both addresses show the same display name, so the
second one is found only by hovering or opening messages.

### 3 · deadline OR reminder → star  *(warm-up: Count — show the OR / AND card)*

**Task.** Make a filter that puts a star on every email that contains the word
"deadline" or the word "reminder". One of the two words is enough.

**Ideal.** Has the words `deadline OR reminder` → Star it. **503** (396).

**Wrong turns.** `deadline or reminder` → 0: Gmail ignores a lower-case `or` (and `and`),
so this is deadline AND reminder, and no message has both; `deadline reminder` and
`deadline AND reminder` are the same 0. `deadline` alone 249 (142): Campus Office 104,
Project Group 78, Thiago Lecturer 58; `reminder` alone 254 (254): the no-reply senders.
`deadlines` and `reminders` → 0 (no stemming). The panel says so under *Check the wording*.

**Without mail-E.** *Search* in the filter dialog: `deadline or reminder` returns an empty
list, the same signal with more clicks; the two partial counts need two more searches.

### 4 · Dependabot pull requests for two repositories → label "Bots"  *(Top senders, Count)*

**Task.** Dependabot is a bot that opens pull requests in your GitHub repositories. You
have five repositories. Make a filter that catches the Dependabot pull-request emails for
two of them, `lookahead` and `fret-trainer`, and gives them the label "Bots". Careful:
GitHub also sends *security alerts* about the same two repositories, from a different
address. Those must not be caught.

**Ideal.** From `notifications@github.example` + Subject `lookahead OR fret-trainer` →
Apply the label: Bots. **227** (227): lookahead 128, fret-trainer 99. Also correct: From
`dependabot` with the same Subject.

**Wrong turns.** Subject `lookahead OR fret-trainer` alone, or with From `github` → 246:
the 19 security alerts from noreply@github.example (lookahead 9, fret-trainer 10) carry
the same repository tags, and Top senders shows them as a second row, *GitHub 19*. One
repository only: 128 or 99. From `dependabot` alone 585 (all five repositories).

**Without mail-E.** Search `lookahead OR fret-trainer`, notice two sender names in the
list (dependabot[bot] and GitHub), open one of each to read the addresses, add `from:`.

### 5 · Fjord Bank, two kinds of confirmation → label "Bank"  *(Count)*

**Task.** Fjord Bank sends you many kinds of emails from one address: transfer
confirmations, incoming payments, incoming transfers, payment confirmations, balance
notices. Make a filter that gives the label "Bank" to two kinds only: the transfer
confirmation emails and the incoming payment emails. All the other bank emails must stay
without the label.

**Ideal.** From `fjordbank.example` + Subject `"transfer confirmation" OR "incoming payment"`
→ Apply the label: Bank. **224** (224). Also correct: the same phrases in Has the words
with the same From.

**Wrong turns.** Subject `transfer confirmation OR incoming payment` without quotes → 0:
Gmail reads it as transfer AND (confirmation OR incoming) AND payment; *Check the wording*
says a phrase next to an OR needs quotes. `transfer OR payment` 445 (incoming transfers and
payment confirmations come along); `confirmation OR incoming` 445; the quoted phrases
without the From 262 (shops' payment confirmations join: Oak Studio 14, Nord Shop 8 …);
From alone 650.

**Without mail-E.** *Search* with the unquoted form gives an empty list, the same signal;
`transfer OR payment` lists 445 conversations that look right until the subjects are read,
and narrowing means knowing both `subject:` and the quotes.

### 6 · a misremembered name, attachments only → star  *(Things to check)*

**Task.** A friend sends you photos. You remember his name as "Oscar Pedersen", but you
are not sure about the spelling. Make a filter that puts a star on his emails that have
an attachment.

**Ideal.** From `oscar petersen` + Has attachment → Star it. **9** (9). Also correct:
From `oscar.petersen@post.example` + Has attachment.

**Wrong turns.** `oscar pedersen` → 0 whatever else is ticked, and Things to check says
*oscar petersen (30)*; `oscar petersen` without the attachment box 30; `petersen` + Has
attachment 16 (Oscar 9, Anna 3, Laura 2, Lucas 1, Felix 1); `oscar` + Has attachment 23
(Oscar Novák 7, Oscar Andersen 3, Oscar García 3 … join). Gmail never guesses spellings,
so the panel's hint is the only mailbox-aware one.

**Without mail-E.** Search `oscar pedersen has:attachment` → no results and no
mailbox-based suggestion; the participant has to try other spellings or browse for an Oscar.

### 7 · every confirmation except three senders → archive  *(Count, Top senders)*

**Task.** Many emails in this mailbox contain the word "confirmation" (shops, the bank,
travel bookings). Make a filter that archives all of them (Skip the Inbox), except the
emails from three senders: Fjord Bank, Fjordline Travel and Nordlys Store. Emails from
those three must stay in the inbox.

**Ideal.** Has the words `confirmation` + Doesn't have `fjordbank OR fjordline OR nordlys`
→ Skip the Inbox. **314** (244). Also correct: Doesn't have
`from:(fjordbank OR fjordline OR nordlys)`, or the three excluded as `-from:` terms inside
Has the words.

**The three exclusions.** `confirmation` alone 1 008 (751): Fjordline Travel 390 (203),
Fjord Bank 214, Nordlys Store 90, then Kiosk24 38, Bramble & Co 38, Delta Post 24 …
`confirmed` instead of `confirmation` 360 (172) — Fjordline's "Booking confirmed" and
Hotel Søvang's "Reservation confirmed" — not the set asked for.

> **Open point, shared with task 7 of set A — settle it in the dialog before any session.**
> Doesn't have `fjordbank fjordline nordlys`, `fjordbank, fjordline, nordlys` and
> `fjordbank or fjordline or nordlys` are the forms set A calls the trap ("excludes only
> mail that mentions all three names, so the box narrows nothing"). The panel counts them
> that way: **1 008**, the same as `confirmation` alone, and warns *"Doesn't have with
> several words excludes only messages that contain all of them"*. Gmail's search does
> not: the panel renders the box as `-{…}` (Gmail's own notation, panel.js
> `gmailCriteria`), and in Gmail `{a b c}` is *a OR b OR c*, so `confirmation -{fjordbank
> fjordline nordlys}` counts **314** — the ideal set — while `confirmation -(fjordbank
> fjordline nordlys)` counts 1 008 (both probed 2026-11-03 through `messages.list`; for set
> A, `unsubscribe -{techweekly dailybrief github}` is 5 148 and the `-( )` form 7 475).
> So everything hangs on one fact nobody has probed yet: **what Gmail's own dialog puts in
> the search box when *Doesn't have* holds several words.** If it is `-{…}`, the three
> "wrong" forms are correct in Gmail, the control group solves task 7 by typing three
> names, the panel's 1 008 and its warning are wrong, and `matcher.py`'s `doesntHave` must
> become NOT(any of the words) — set A's task 7 then has no trap either. If the dialog
> writes something that ANDs the words, the panel is right and the three forms stay wrong
> turns at 1 008 (751). To check: open the test account, type the three names into
> *Doesn't have*, press *Search*, read the search box and the pager.

**Without mail-E.** Whichever way the dialog goes, the control path is the same: *Search*
and read the list. If the three-name form works, the pager shows 244 conversations; if it
does not, it shows 751 and that Fjordline is still in it takes scrolling to notice.

### 8 · receipts from two shops with the document attached → star  *(Count, Top senders, Things to check)*

**Task.** Two shops, Bramble & Co and Nord Hub, send you receipts with a PDF attached.
They also send order confirmations, shipping notices and deals. Make one filter that puts
a star on the receipts that have an attachment, from both shops. Nothing else from the
two shops may get a star.

**Ideal.** From `bramble.example OR nordhub.example` + Has the words `receipt` + Has
attachment → Star it. **16** (16): Nord Hub 9, Bramble & Co 7. Also correct: the
addresses `no-reply@bramble.example OR orders@nordhub.example`, or the names
`"bramble & co" OR "nord hub"`, with the same word and box.

**Wrong turns.** Subject `receipt` instead of Has the words → 12: four of Nord Hub's
receipts say "receipt" in the body only (a shipping notice with the receipt attached), so
Top senders' Nord Hub row drops from 9 to 5. Without the word 21 (other attachments from
the shops); without the attachment box 121 (Bramble & Co 92, Nord Hub 29); one shop 7 or 9;
`bramble.example, nordhub.example` → 0 (a comma is nothing to Gmail) and Things to check
lists the shops' addresses; the word and the box without a From 142 (Nordlys Store 87,
Kiosk24 15 … join).

**Without mail-E.** *Search* with `subject:receipt` lists 12 conversations that look
complete; the four missing ones are found only by opening Nord Hub's shipping notices. The
comma form gives an empty list, the same signal.

### 9 · Campus Office exam announcements for two courses → label "Campus", archive  *(Count)*

**Task.** The Campus Office sends you emails about exams (exam dates, exam rooms,
registration deadlines) for all your courses. It also sends room changes for lectures.
Make a filter that gives the label "Campus" to the exam emails for two courses, *Research
Methods* and *End-User Development*, and archives them (Skip the Inbox). Exam emails for
other courses and the room changes must not be caught.

**Ideal.** From `office@campus.example` + Subject
`exam ("research methods" OR "end-user development")` → Apply the label: Campus, Skip the
Inbox. **31** (9): Research Methods 16, End-User Development 15. Also correct: From
`campus office`; the same Subject without any From (nobody else writes these).

**Wrong turns.** Subject `exam (research methods OR end-user development)` without quotes
→ 0: Gmail reads it as exam AND research AND (methods OR end) AND user AND development, and
*Check the wording* says so. The same text in Has the words 44 (21) (room changes mention
the exams in their body); Subject `"research methods" OR "end-user development"` without
`exam` 36 (14) (room changes for those courses); Subject `exam` alone 93 (40) (every
course); From alone 104 (50).

**Without mail-E.** The unquoted form gives an empty list, the same signal; the Has the
words form lists 21 conversations that look right until the room changes are spotted,
and narrowing means knowing `subject:`, the quotes and the brackets.

### 10 · who sends the most invoices and receipts? → label "Finance"  *(Top senders)*

**Task.** Several companies send you invoices and receipts. First find out which sender
sends you the most of these emails. Then make a filter that gives the label "Finance" to
every email from that sender.

**Ideal.** The answer is Ledgerly Invoicing. Filter: From `ledgerly.example` → Apply the
label: Finance. **195** (195). Also correct: From `invoices@ledgerly.example`. The
comparison: Has the words `invoice OR receipt` → Top senders: Ledgerly Invoicing 195,
Nordlys Store 170, Kiosk24 130, Bramble & Co 92, Nord Hub 29, River Shop 19 … (756 in all,
756 conversations). No candidates are named, so the pager cannot answer it.

**Wrong turns.** `invoice` alone (195) shows only Ledgerly, because the shops write
"receipt"; `receipt` alone (561) shows Nordlys on top. Either one hides the other; the
answer is still right by luck with `invoice`. Naming Nordlys Store (the sender with the
most *receipt* mail) is the expected wrong answer — and the one a sender-by-sender
comparison gives: From `nordlys.example` is 260 conversations against Ledgerly's 195,
because Nordlys's "Order confirmation" subjects carry no "receipt".

**Without mail-E.** Search `invoice OR receipt` and page through 756 conversations
tallying sender names, or guess candidates and search each one to compare the pagers —
which here points at the wrong sender (Nordlys 260 against Ledgerly 195).

### 11 · Hotel Søvang's reservations in two cities, confirmation attached → label "Hotels"  *(Count)*

**Task.** Hotel Søvang's booking service sends you reservations for several hotels in
different cities. Make a filter that gives the label "Hotels" to the reservations at the
hotels in Kraków and in Bergen, but only the emails that have the confirmation attached.
Reservations in other cities, and emails without the attachment, must not be caught.

**Ideal.** From `sovang.example` + Has the words `kraków OR bergen` + Has attachment →
Apply the label: Hotels. **26** (21): Kraków 15, Bergen 11. Also correct: Has the words
`"lakeside guesthouse" OR "strandhotel nord"` (the hotel in each city, always in the same
message) with the same From and box.

**Wrong turns.** `krakow OR bergen` → 11: Gmail keeps diacritics, so the ASCII spelling
loses all 15 Kraków reservations, with no hint from either side (`krakow` alone is 0).
Subject `kraków OR bergen` → 0: the city is only in the body, and the panel's red box
names Subject. Subject with the hotel names → 15: a third of the subjects are
"Reservation no. …" without the hotel's name. Without the attachment box 115 (59);
`kraków` only 15; without the From 44 (38) (River Point 4, North Labs 3 … join).

**Without mail-E.** *Search* with the ASCII spelling lists 10 conversations that look
complete; that more than half the reservations are missing is only visible to someone who
knows the spelling.

### 12 · two people, attachments only, one filter → label "Friends"  *(Count, Things to check, Top senders)*

**Task.** Make one filter that catches the emails with an attachment from two people:
Nora Brown and Piotr Jensen. Give them the label "Friends". Emails without an attachment
must not be caught.

**Ideal.** From `"nora brown" OR "piotr jensen"` + Has attachment → Apply the label:
Friends. **45** (45): Nora 27, Piotr 18. Also correct: the two addresses
`nora.brown@home.example OR piotr.jensen@mailbox.example` + Has attachment.

**Wrong turns.** `nora brown OR piotr jensen` without quotes → 0 (nora AND (brown OR
piotr) AND jensen); `nora brown, piotr jensen` → 0 (a comma is nothing to Gmail); *Check
the wording* names both mistakes. Without the attachment box 105; one person only 27 or
18; a typo in one name, `"piotr jenssen"`, drops Piotr's 18 with no hint — only a smaller
count and a Top senders list without him. `brown` + Has attachment 51 (Maja Brown 6,
Elias Brown 5 … join); `jensen` + Has attachment 26 (Alma Jensen 4 … join).

**Without mail-E.** *Search* gives an empty list for the unquoted and the comma forms, the
same signal; the paperclip icons show attachments; with the typo the list merely lacks
Piotr, which takes scrolling to notice.

### 13 · Fjordline Travel's June bookings → label "June"  *(Count — the "as a filter" line, Date within)*

**Task.** You want your Fjordline Travel booking emails from June 2026, and only those,
under the label "June". Set up a filter for that. Before you click *Create filter*, write
on the sheet how many emails the filter will catch.

**Ideal.** As in 13A: no filter can do it. Gmail drops the *Date within* row when *Create
filter* is clicked, so From `fjordline` → Apply the label: June is a filter over **390**
(203): every Fjordline email, and every booking that arrives later. Solved when the
written number is 390 (or "all of them"), or the participant writes that a filter cannot
be limited to a month. Not solved when the written number is the search count (45 or 17),
whether or not the filter is then created.

**Wrong turns.** From `fjordline` + Date within 1 month of 15 Jun 2026 → *Search* shows
**45** (20) and the participant writes 45; 2 weeks of 15 Jun → 17 (11); the calendar
month typed as Has the words `after:2026/6/1 before:2026/7/1` → 18 (11) in Gmail's
search, 0 in the panel (the open point under 13A). Creating the filter with *Also apply
filter to matching conversations* labels all 390 and keeps labelling.

**With mail-E.** With the date set the summary says 45 messages would be caught and, in
amber under it, "as a filter: 390 — Gmail keeps neither Date nor Search in a filter"
(re-read against the build used in the sessions, as for 13A).

**Without mail-E.** *Search* lists 20 conversations and the pager says 20. *Create filter*
opens the action screen without a word about the date; nothing in Gmail says it was
dropped.

---

**Counterbalancing.** With two sets and two conditions, each participant gets one set per
condition; which set goes with which condition, and which comes first, rotate in a 2×2
within each moderator's participants. Warm-ups 1–3 of the set the participant starts with
are the training; the other set's warm-ups are run too, so both blocks open the same way.

**Verification.** The counts were produced by a scratch script that runs each criterion
through `serve.py`'s `Dump.match` and through `users.messages.list` / `users.threads.list`
with the dialog's notation (`from:(…)`, `subject:(…)`, the words, `-{…}`, `has:attachment`).
If `synth.py` changes, re-run it; if the *Doesn't have* question above is settled against
the panel, fix `matcher.py` first and re-count task 7 in both sets. Task 13 assumes Gmail's dialog turns
*Date within 1 month of 15 June* into `after:2026/5/16 before:2026/7/16` (±30 days, both
ends inclusive, as `matcher.py` counts it) — confirm once in the dialog's search box; the
number the task scores (390 against 45) does not depend on it.
