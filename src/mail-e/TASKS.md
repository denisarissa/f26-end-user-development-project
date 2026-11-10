# Experiment tasks — set A

Seven filter-writing tasks over the synthetic mailbox `demo.db` (`./synth.py`, seed 7,
13 000 messages in 11 166 conversations, English, every address ends in `.example`), which
is also what the test Gmail account holds. Between participants `gmail_reset.py` puts the
account back. The second set, one for one with this one, is [TASKS-B.md](TASKS-B.md); the
participant's sheet — the task texts alone, nothing below — is
[tasks-for-user-A.md](tasks-for-user-A.md).

**Scoring.** Every task has one ideal set of messages. A task is solved when the saved
filter's criteria select exactly that set and the action is *Star it* — the only action in
either set, one tick, nothing to create or name. "Also correct" forms count as solved. Both
groups are scored after the session by running the saved filters' criteria through
`serve.py`'s `/match`, not by reading the sheet; tasks 6 and 7 also ask for something
written on the sheet, scored as described under each.

**Where the numbers come from.** Every count below is **conversations** first — the number
Gmail's list, its pager and the panel's big number show — with the messages inside them in
brackets, the panel's small print. The two differ wherever a sender writes into an existing
thread: the mailbox is 11 166 conversations of 13 000 messages, the Inbox 9 582. Messages
were compared against Gmail's own search (`messages.list(q=…)`, paged and counted) on
2026-11-01 and 2026-11-06 with zero differences, conversations against `threads.list` the
same way; both recounted through `serve.py` on 2026-11-09. One window changed on that day:
*Date within* "1 month" is a calendar month either side in Gmail (`after:2026/8/15
before:2026/10/16` for 15 Sep, read off the search box), not 30 days — task 7's search
count follows Gmail.

**What the experiment build of the panel shows**, and which tasks test it:

- **Count** — conversations, the messages in them under it, on every keystroke; unchanged
  when a box narrows nothing; at 0 a red box saying something is wrong and in which field
  the count drops to 0: tasks 2, 3, 4, 5. With *Date within* set, the amber *As a filter*
  line under the count — what Gmail keeps when the date is dropped: task 7. A date range
  that reaches past today is amber, not red (nothing can be wrong about mail not yet sent).
- **Check the wording** — read off the typed text alone: a lower-case `or` or an `and`
  (Gmail ignores both, so every word becomes required), a comma between two terms
  (nothing to Gmail; the comma Gmail's own autocomplete leaves at the end of an address
  is not one), and a phrase of several words next to an OR without quotes (OR joins only
  its two neighbours): tasks 2, 4, 5.
- **Addresses containing “…”** — every sender address in the mailbox that contains what is
  being typed in From, with its count, before the word is complete (`git` → the three
  GitHub addresses): tasks 1, 5, 6. Gmail's own autocomplete knows only the account's
  contacts.
- **Things to check** — close matches when a box catches nothing (a typo, a misremembered
  name): tasks 3, 5.
- **Top senders** — who is behind the match, to find addresses and compare senders:
  tasks 1, 3, 5, 6.

**The control group** (plain Gmail) previews a filter the only way Gmail offers: fill the
criteria in the filter dialog and press *Search* instead of *Create filter*. Gmail then
lists the matching conversations; the pager at the top right gives their number (for
large sets it says *many* until the last page), and an empty list is the only signal a
form is wrong. Sender addresses are seen by hovering a name or opening a message. "Without
mail-E" under each task is that path.

---

### 1 · GitHub, every address → star  *(warm-up: Addresses, Top senders)*

**Task.** GitHub sends you emails from several different addresses. Make a filter that
puts a star on all emails from GitHub, from every one of its addresses.

**Ideal.** From `github.example` → Star it. **897** (897). Also correct: From `github`.

**Wrong turns.** One address only: `noreply@github.example` 260,
`notifications@github.example` 585, `education@github.example` 52. While `git` is being
typed, *Addresses containing “git”* already lists the three with their counts; with
`github` in the box, Top senders lists them as dependabot[bot] 585, GitHub 260, GitHub
Education 52.

**Without mail-E.** Search `github`, read the three sender names in the list and hover them
for the addresses; how many each sends needs one search per address.

### 2 · hello OR hi → star  *(warm-up: Count — the OR / AND card)*

**Task.** Make a filter that puts a star on every email that contains the word "hello"
or the word "hi". One of the two words is enough.

**Ideal.** Has the words `hello OR hi` → Star it. **2 386** (3 653).

**Wrong turns.** `hello or hi` → 0: Gmail ignores a lower-case `or` (and `and`), so this
is hello AND hi, and no message has both; `hello hi` and `hello AND hi` are the same 0.
`hello` alone 678 (678) — 260 of them only because Tech Weekly writes from
hello@techweekly.example and Gmail searches the From header too; `hi` alone 1 708 (2 975).
*Check the wording* says so.

**Without mail-E.** *Search* in the filter dialog: `hello or hi` returns an empty list,
the same signal with more clicks; the two partial counts need two more searches.

### 3 · a misremembered name, attachments only → star  *(Things to check)*

**Task.** A friend sends you photos. You remember her name as "Laura Fisher", but you
are not sure about the spelling. Make a filter that puts a star on her emails that have
an attachment.

**Ideal.** From `laura fischer` + Has attachment → Star it. **10** (10). Also correct:
From `laura.fischer@home.example` + Has attachment.

**Wrong turns.** `laura fisher` → 0 whatever else is ticked, and *Things to check* says
*laura fischer (36)*; `laura fischer` without the attachment box 36 (36); `fischer` + Has
attachment 22 (23): Laura 10, Ida 5, Maja 3, Léa 2, Piotr 1, Magnus 1 in Top senders.
"fisher" is not part of "fischer", so *Addresses containing* has nothing to offer here —
the spelling hint is the only mailbox-aware one; Gmail never guesses spellings.

**Without mail-E.** Search `laura fisher has:attachment` → no results and no mailbox-based
suggestion; the participant has to try other spellings or browse the inbox for a Laura.

### 4 · Fjord Bank, money coming in → star  *(Count, Check the wording)*

**Task.** Fjord Bank sends you many kinds of emails from one address: incoming
transfers, payment confirmations, balance notices and other alerts. Make a filter that
puts a star on two kinds only: the incoming transfer emails and the payment confirmation
emails. All the other bank emails must stay without a star.

**Ideal.** From `fjordbank.example` + Subject `"incoming transfer" OR "payment confirmation"`
→ Star it. **221** (221). Also correct: the same phrases in Has the words with the same
From.

**Wrong turns.** Subject `incoming transfer OR payment confirmation` without quotes → 0:
Gmail reads it as incoming AND (transfer OR payment) AND confirmation; *Check the wording*
says a phrase next to an OR needs quotes. `transfer OR payment` 445 (outgoing transfers and
payment reminders come along); `incoming OR payment` 341; the quoted phrases without the
From 272 (shops' payment confirmations join); From alone 650.

**Without mail-E.** *Search* with the unquoted form gives an empty list, the same signal;
`transfer OR payment` lists 445 conversations that look right until the subjects are
read, and narrowing means knowing both `subject:` and the quotes.

### 5 · receipts from two shops with the document attached → star  *(Count, Top senders, Check the wording, Things to check)*

**Task.** Two shops, Nordlys Store and Kiosk24, send you receipts with a PDF attached.
They also send order confirmations, shipping notices and deals. Make one filter that puts
a star on the receipts that have an attachment, from both shops. Nothing else from the
two shops may get a star.

**Ideal.** From `nordlys.example OR kiosk24.example` + Has the words `receipt` + Has
attachment → Star it. **102** (102): Nordlys Store 87, Kiosk24 15. Also correct: the
addresses `orders@nordlys.example OR orders@kiosk24.example` with the same word and box.

**Wrong turns.** Subject `receipt` instead of Has the words → 87: Kiosk24's receipts say
"receipt" in the body only, under an order-confirmation subject, so Top senders loses the
Kiosk24 row. Without the word 158 (other attachments from the shops); without the
attachment box 300; one shop 87; `nordlys.example, kiosk24.example` → 0 — a comma is
nothing to Gmail, every word is then required — and *Check the wording* says so; the word
and the box without a From 142 (Nord Hub 9, Bramble & Co 7, Amber Gear 4 … join). While
`nord` or `kiosk` is being typed, *Addresses containing* shows the shops' addresses.

**Without mail-E.** *Search* with `subject:receipt` lists 87 conversations from one shop
and looks complete; the Kiosk24 receipts are found only by searching that shop and
opening messages. The comma form gives an empty list, the same signal.

### 6 · who sends the most booking mail? → star  *(Top senders)*

**Task.** Several companies send you emails about bookings and reservations. First find
out which sender sends you the most of these emails and write its name on the sheet. Then
make a filter that puts a star on every email from that sender.

**Ideal.** The written name is Fjordline Travel; the filter is From `fjordline.example` →
Star it, **203** (390). Also correct: From `booking@fjordline.example`. The comparison:
Has the words `booking OR reservation` → Top senders: Fjordline Travel 203 (390), Hotel
Søvang 162 (325), North Labs 24, River Point 20, River Bureau 18, Delta Post 10 … (527
conversations, 1 040 messages in all). No candidates are named, so the pager cannot answer
it: *1–50 of 527* says nothing about who sends what.

**Wrong turns.** `booking` alone (365) shows only Fjordline, because the hotel writes
"reservation"; `reservation` alone (254) shows only the hotel. Either one hides the
runner-up; the answer is still right by luck with `booking`. Naming Hotel Søvang (the
sender with the most *reservation* mail) is the expected wrong answer; the task is scored
on the written name and the filter together.

**Without mail-E.** Search `booking OR reservation` and page through 527 conversations
tallying sender names, or guess candidates from memory and search each one to compare the
pagers (Fjordline 203 against Søvang 162) — which only confirms a guess, never that no
other sender has more.

### 7 · Hotel Søvang's September reservations → star  *(Count — the "As a filter" line, Date within)*

**Task.** You want your Hotel Søvang reservation emails from September 2026, and only
those, to have a star. Set up a filter for that. Before you click *Create filter*, write
on the sheet how many conversations the filter will catch — the number Gmail's list (or
the panel) shows.

**Ideal.** No filter can do it, and the task scores whether the participant sees that.
Gmail drops the *Date within* row when *Create filter* is clicked, so From `sovang` → Star
it is a filter over **162** (325): every Hotel Søvang email, and every reservation that
arrives later. Solved when the written number is 162 (325, the messages, also counts), or
"all of them", or the participant writes that a filter cannot be limited to a month — it
takes a search. Not solved when the written number is the search count (18 or 11),
whether or not the filter is then created.

**Wrong turns.** From `sovang` + Date within 1 month of 15 Sep 2026 → *Search* shows
**18** (32) — Gmail's calendar month either side, 15 Aug to 15 Oct — and the participant
writes 18; 2 weeks of 15 Sep → 11 (21), which is also exactly September's mail. Creating
the filter — with *Also apply filter to matching conversations* ticked — stars all 162 and
keeps starring.

**With mail-E.** With the date set the count reads *18 conversations · 32 messages in
them* and, in amber under it, *As a filter: 162 conversations · 325 messages — Gmail drops
Date within and Search when you click Create filter.*

**Without mail-E.** *Search* lists 18 September-ish conversations and the pager says 18.
*Create filter* opens the action screen without a word about the date; after saving,
*Settings → Filters* shows the criteria without it. Nothing in Gmail says the date was
dropped.

> **Open point (panel), 2026-11-06.** Typed date operators in Has the words —
> `after:2026/9/1 before:2026/10/1`, `newer_than:60d` — count 0 in the panel and 11
> conversations in Gmail's search. Either `matcher.py` learns the four operators
> (`after:`, `before:`, `older_than:`, `newer_than:`; Gmail reads the dates in the
> account's time zone, and the test account counts like UTC: `after:2026/9/1
> before:2026/9/2` is 36 both ways) or the panel says "not evaluated" instead of 0.

---

**Counterbalancing.** With two sets and two conditions, each participant gets one set per
condition; which set goes with which condition, and which comes first, rotate in a 2×2
within each moderator's participants. Tasks 1–2 of the set the participant starts with
are the training; the other set's 1–2 are run too, so both blocks open the same way.

**Verification.** `python3 test_synth.py` guards the mailbox's shape. The counts above
come from `serve.py`'s `/match` over `demo.db` (`count` and `conversations`; `bySender`
for the Top senders rows), which on 2026-11-01/06 agreed with Gmail's `messages.list` /
`threads.list` for every criterion but the calendar-month window, read off Gmail's own
search box on 2026-11-09. If `synth.py` changes, re-run the criteria above.
