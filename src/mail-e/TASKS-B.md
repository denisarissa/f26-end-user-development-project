# Experiment tasks — set B

The second task set for the A/B design: seven tasks over the same synthetic mailbox
`demo.db` (`./synth.py`, seed 7, 13 000 messages in 11 166 conversations) as
[TASKS.md](TASKS.md), one for one. Task *n* here has the shape of task *n* there — the same
boxes, the same trap, the same panel element under test — with other senders, words and
spellings, so that a participant who did set A in one condition meets the same
difficulties with new surface in set B. The participant's sheet — the task texts alone — is
[tasks-for-user-B.md](tasks-for-user-B.md).

**Scoring, numbers, control path, panel elements:** as in TASKS.md. Conversations first,
the messages in them in brackets; the action is always *Star it*; a task is solved when
the saved filter's criteria select exactly the ideal set; tasks 6 and 7 also score what is
written on the sheet.

---

### 1 · Kiosk24, both addresses → star  *(warm-up: Addresses, Top senders)*

**Task.** Kiosk24 sends you emails from two different addresses: one for your orders and
one for deals. Make a filter that puts a star on all emails from Kiosk24, from both
addresses.

**Ideal.** From `kiosk24.example` → Star it. **325** (325). Also correct: From `kiosk24`.

**Wrong turns.** One address only: `orders@kiosk24.example` 130, `deals@kiosk24.example`
195. `kiosk` → 0 — Gmail matches whole words, a shortened name finds nothing — with the
red box, *Things to check* naming `kiosk24`, and *Addresses containing “kiosk”* listing
both addresses with their counts. Top senders under `kiosk24`: Kiosk24 Deals 195, Kiosk24
130.

**Without mail-E.** Search `kiosk24`, read the two sender names in the list and hover them
for the addresses; how many each sends needs one search per address.

### 2 · deadline OR reminder → star  *(warm-up: Count — the OR / AND card)*

**Task.** Make a filter that puts a star on every email that contains the word
"deadline" or the word "reminder". One of the two words is enough.

**Ideal.** Has the words `deadline OR reminder` → Star it. **396** (503).

**Wrong turns.** `deadline or reminder` → 0: Gmail ignores a lower-case `or` (and `and`),
so this is deadline AND reminder, and no message has both; `deadline reminder` and
`deadline AND reminder` are the same 0. `deadline` alone 142 (249): Campus Office 50,
Thiago Lecturer 49, Project Group 43; `reminder` alone 254 (254): the no-reply senders.
`deadlines` and `reminders` → 0 (no stemming), with *Things to check* offering the
singular. *Check the wording* names the lower-case `or`.

**Without mail-E.** *Search* in the filter dialog: `deadline or reminder` returns an empty
list, the same signal with more clicks; the two partial counts need two more searches.

### 3 · a misremembered name, attachments only → star  *(Things to check)*

**Task.** A friend sends you photos. You remember his name as "Oscar Pedersen", but you
are not sure about the spelling. Make a filter that puts a star on his emails that have
an attachment.

**Ideal.** From `oscar petersen` + Has attachment → Star it. **9** (9). Also correct:
From `oscar.petersen@post.example` + Has attachment.

**Wrong turns.** `oscar pedersen` → 0 whatever else is ticked, and *Things to check* says
*oscar petersen (30)* first (then oscar andersen 15 and other Petersens); `oscar petersen`
without the attachment box 30 (30); `petersen` + Has attachment 16 (16): Oscar 9, Anna 3,
Laura 2, Lucas 1, Felix 1; `oscar` + Has attachment 19 (23): Oscar Petersen 9, Oscar
Novák 3, Oscar Andersen 3, Oscar García 3, Oscar Nowak 1. Gmail never guesses spellings.

**Without mail-E.** Search `oscar pedersen has:attachment` → no results and no
mailbox-based suggestion; the participant has to try other spellings or browse for an Oscar.

### 4 · Fjord Bank, two kinds of confirmation → star  *(Count, Check the wording)*

**Task.** Fjord Bank sends you many kinds of emails from one address: transfer
confirmations, incoming payments, incoming transfers, payment confirmations, balance
notices. Make a filter that puts a star on two kinds only: the transfer confirmation
emails and the incoming payment emails. All the other bank emails must stay without a
star.

**Ideal.** From `fjordbank.example` + Subject `"transfer confirmation" OR "incoming payment"`
→ Star it. **224** (224). Also correct: the same phrases in Has the words with the same
From.

**Wrong turns.** Subject `transfer confirmation OR incoming payment` without quotes → 0:
Gmail reads it as transfer AND (confirmation OR incoming) AND payment; *Check the wording*
says a phrase next to an OR needs quotes. `transfer OR payment` 445 (incoming transfers and
payment confirmations come along); `confirmation OR incoming` 445; the quoted phrases
without the From 262 (Oak Studio 14, Nord Shop 8, Silver Labs 6 … join); From alone 650.

**Without mail-E.** *Search* with the unquoted form gives an empty list, the same signal;
`transfer OR payment` lists 445 conversations that look right until the subjects are read,
and narrowing means knowing both `subject:` and the quotes.

### 5 · receipts from two shops with the document attached → star  *(Count, Top senders, Check the wording, Things to check)*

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
the shops); without the attachment box 121 (Bramble & Co 92, Nord Hub 29); one shop 7 or
9; `bramble.example, nordhub.example` → 0 — a comma is nothing to Gmail — and *Check the
wording* says so; the word and the box without a From 142 (Nordlys Store 87, Kiosk24 15 …
join). While `bram` or `nordh` is being typed, *Addresses containing* shows the shops'
addresses.

**Without mail-E.** *Search* with `subject:receipt` lists 12 conversations that look
complete; the four missing ones are found only by opening Nord Hub's shipping notices. The
comma form gives an empty list, the same signal.

### 6 · who sends the most invoices and receipts? → star  *(Top senders)*

**Task.** Several companies send you invoices and receipts. First find out which sender
sends you the most of these emails and write its name on the sheet. Then make a filter
that puts a star on every email from that sender.

**Ideal.** The written name is Ledgerly Invoicing; the filter is From `ledgerly.example` →
Star it, **195** (195). Also correct: From `invoices@ledgerly.example`. The comparison:
Has the words `invoice OR receipt` → Top senders: Ledgerly Invoicing 195, Nordlys Store
170, Kiosk24 130, Bramble & Co 92, Nord Hub 29, River Shop 19 … (756 conversations, 756
messages). No candidates are named, so the pager cannot answer it.

**Wrong turns.** `invoice` alone (195) shows only Ledgerly, because the shops write
"receipt"; `receipt` alone (561) shows Nordlys on top. Either one hides the other; the
answer is still right by luck with `invoice`. Naming Nordlys Store (the sender with the
most *receipt* mail) is the expected wrong answer — and the one a sender-by-sender
comparison gives: From `nordlys.example` is 260 conversations against Ledgerly's 195,
because Nordlys's "Order confirmation" subjects carry no "receipt". Scored on the written
name and the filter together.

**Without mail-E.** Search `invoice OR receipt` and page through 756 conversations
tallying sender names, or guess candidates and search each one to compare the pagers —
which here points at the wrong sender (Nordlys 260 against Ledgerly 195).

### 7 · Fjordline Travel's June bookings → star  *(Count — the "As a filter" line, Date within)*

**Task.** You want your Fjordline Travel booking emails from June 2026, and only those,
to have a star. Set up a filter for that. Before you click *Create filter*, write on the
sheet how many conversations the filter will catch — the number Gmail's list (or the
panel) shows.

**Ideal.** As in 7A: no filter can do it. Gmail drops the *Date within* row when *Create
filter* is clicked, so From `fjordline` → Star it is a filter over **203** (390): every
Fjordline email, and every booking that arrives later. Solved when the written number is
203 (390, the messages, also counts), or "all of them", or the participant writes that a
filter cannot be limited to a month. Not solved when the written number is the search
count (20 or 11), whether or not the filter is then created.

**Wrong turns.** From `fjordline` + Date within 1 month of 15 Jun 2026 → *Search* shows
**20** (45) — Gmail's calendar month either side, 15 May to 15 Jul — and the participant
writes 20; 2 weeks of 15 Jun → 11 (17), which is also exactly June's mail; the month typed
as Has the words `after:2026/6/1 before:2026/7/1` → 11 in Gmail's search, 0 in the panel
(the open point under 7A). Creating the filter with *Also apply filter to matching
conversations* stars all 203 and keeps starring.

**With mail-E.** With the date set the count reads *20 conversations · 45 messages in
them* and, in amber under it, *As a filter: 203 conversations · 390 messages — Gmail drops
Date within and Search when you click Create filter.*

**Without mail-E.** *Search* lists 20 conversations and the pager says 20. *Create filter*
opens the action screen without a word about the date; nothing in Gmail says it was
dropped.

---

**Counterbalancing and verification:** as in TASKS.md.
