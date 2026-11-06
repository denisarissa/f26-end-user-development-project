# Experiment tasks

Twelve filter-writing tasks, and a thirteenth on the date a filter cannot hold, over the
synthetic mailbox `demo.db` (`./synth.py`, seed 7,
13 000 messages, English, every address ends in `.example`), which is also what the test
Gmail account holds. Between participants `gmail_reset.py` puts the account back.
The participant's sheet — the task texts alone, nothing below — is
[tasks-for-user-A.md](tasks-for-user-A.md).

**Scoring.** Every task has one ideal set of messages. A task is solved when the saved
filter's criteria select exactly that set and the action is the one asked. Criteria that
select the same messages another way ("also correct" below) count as solved. Both groups
are scored the same way after the session, by running the participant's criteria through
the panel (`POST /match`) or Gmail search — not by the number the participant saw.

**Where the numbers come from.** Each count is the panel's count *and* Gmail's own search
count for the same criteria: every ideal, alternative and wrong turn below (71 criteria)
was compared on 2026-11-01 through `messages.list(q=…)`, paged and counted, with zero
differences. The number in brackets is the conversations Gmail's list and pager show for
the same search; Gmail groups messages into conversations, which is why the mailbox looks
like 11 166 rather than 13 000. Task 13 was added and counted the same way on
2026-11-06 (8 criteria, `after:`/`before:` for the date; zero differences).

**Three warm-up tasks, then nine that need two or three boxes at once** (4–12: From plus
Subject, Has the words, Doesn't have or Has attachment), so a filter can be wrong in more
than one place and a count that merely looks plausible is the trap. Five of them hinge on
a quoted phrase, an upper-case OR or a diacritic — the places where Gmail's query language
is silent about being misread.

**The four things the experiment build of the panel shows**, and which tasks test them:

- **Count** — how many messages the filter catches, on every keystroke, unchanged when a
  box narrows nothing, and at 0 a red box saying something is wrong and in which field
  the count drops to 0: tasks 3, 4, 5, 7, 8, 9, 11, 12. The *as a filter* line under the
  count, shown when *Date within* is set: task 13.
- **Check the wording** — read off the typed text alone: a lower-case `or` or an `and`
  (Gmail ignores both, so every word becomes required), a comma (nothing to Gmail), and a
  phrase of several words next to an OR without quotes (OR joins only its two
  neighbours): tasks 3, 5, 7, 8, 9, 12.
- **Things to check** — close matches when a box catches nothing (a typo, a misremembered
  name): tasks 6, 8, 12.
- **Top senders** — who is behind the match, to find addresses and compare senders:
  tasks 1, 2, 4, 7, 8, 10, 12.

**The control group** (plain Gmail) previews a filter the only way Gmail offers: fill the
criteria in the filter dialog and press *Search* instead of *Create filter*. Gmail then
lists the matching conversations; the pager at the top right gives their number (for
large sets it says *many* until the last page), and an empty list is the only signal a
form is wrong. Sender addresses are seen by hovering a name or opening a message. "Without
mail-E" under each task is that path.

---

### 1 · GitHub, every address → Primary  *(warm-up: Top senders)*

**Task.** GitHub sends you emails from several different addresses. Make a filter that
catches all emails from GitHub, from every one of its addresses, and puts them in the
Primary category.

**Ideal.** From `github.example` → Categorise as: Primary. **897** (897). Also correct:
From `github`.

**Wrong turns.** One address only: `noreply@github.example` 260, `notifications@github.example`
585, `education@github.example` 52. Top senders lists all three under `github`.

**Without mail-E.** Search `github`, read the three sender names in the list and hover them
for the addresses; how many each sends needs one search per address.

### 2 · Anna Kowalska, both addresses → label "Personal"  *(warm-up: Top senders)*

**Task.** Your friend Anna Kowalska writes to you from two different email addresses.
Make a filter that catches her emails from both addresses and gives them the label
"Personal".

**Ideal.** From `anna kowalska` → Apply the label: Personal. **142** (102). Also correct:
From `anna.kowalska@mailbox.example OR anna.kowalska@home.example`.

**Wrong turns.** `anna.kowalska@mailbox.example` alone 136 (the other address has 6);
`kowalska` 186 (Noah 16, Freja 10, Anton 5 … Kowalska come along). Top senders shows the
two Annas as two rows with the same name and different addresses.

**Without mail-E.** Search `anna kowalska`; both addresses show the same display name, so
the second one is found only by hovering or opening messages. `kowalska` looks right in
the list unless the other first names are noticed.

### 3 · hello OR hi → star  *(warm-up: Count — show the OR / AND card)*

**Task.** Make a filter that puts a star on every email that contains the word "hello"
or the word "hi". One of the two words is enough.

**Ideal.** Has the words `hello OR hi` → Star it. **3 653** (2 386).

**Wrong turns.** `hello or hi` → 0: Gmail ignores a lower-case `or` (and `and`), so this
is hello AND hi, and no message has both; `hello hi` and `hello AND hi` are the same 0.
`hello` alone 678 (260 of them only because Tech Weekly writes from
hello@techweekly.example — Gmail searches the From header), `hi` alone 2 975. The panel
says so under *Check the wording*.

**Without mail-E.** *Search* in the filter dialog: `hello or hi` returns an empty list,
the same signal with more clicks; the two partial counts need two more searches.

### 4 · Dependabot pull requests for two repositories → label "Dependabot"  *(Top senders, Count)*

**Task.** Dependabot is a bot that opens pull requests in your GitHub repositories. You
have five repositories. Make a filter that catches the Dependabot pull-request emails for
two of them, `studia-jarvis` and `mail-e`, and gives them the label "Dependabot".
Careful: GitHub also sends *security alerts* about the same two repositories, from a
different address. Those must not be caught.

**Ideal.** From `notifications@github.example` + Subject `studia-jarvis OR mail-e` →
Apply the label: Dependabot. **226** (226): studia-jarvis 112, mail-e 114. Also correct:
From `dependabot` with the same Subject.

**Wrong turns.** Subject `studia-jarvis OR mail-e` alone, or with From `github` → 253: the
27 security alerts from noreply@github.example carry the same repository tags, and Top
senders shows them as a second row, *GitHub 27*. One repository only: 112 or 114. From
`dependabot` alone 585 (all five repositories).

**Without mail-E.** Search `studia-jarvis OR mail-e`, notice two sender names in the list
(dependabot[bot] and GitHub), open one of each to read the addresses, add `from:`.

### 5 · Fjord Bank, money coming in → label "Money in"  *(Count)*

**Task.** Fjord Bank sends you many kinds of emails from one address: incoming
transfers, payment confirmations, balance notices and other alerts. Make a filter that
gives the label "Money in" to two kinds only: the incoming transfer emails and the
payment confirmation emails. All the other bank emails must stay without the label.

**Ideal.** From `fjordbank.example` + Subject `"incoming transfer" OR "payment confirmation"`
→ Apply the label: Money in. **221** (221). Also correct: the same phrases in Has the
words with the same From.

**Wrong turns.** Subject `incoming transfer OR payment confirmation` without quotes → 0:
Gmail reads it as incoming AND (transfer OR payment) AND confirmation; *Check the wording*
says a phrase next to an OR needs quotes. `transfer OR
payment` 445 (outgoing transfers and payment reminders come along); `incoming OR payment`
341; the quoted phrases without the From 272 (shops' payment confirmations join: Oak
Studio 19, Nord Shop 13 …); From alone 650.

**Without mail-E.** *Search* with the unquoted form gives an empty list, the same signal;
`transfer OR payment` lists 445 conversations that look right until the subjects are
read, and narrowing means knowing both `subject:` and the quotes.

### 6 · a misremembered name, attachments only → star  *(Things to check)*

**Task.** A friend sends you photos. You remember her name as "Laura Fisher", but you
are not sure about the spelling. Make a filter that puts a star on her emails that have
an attachment.

**Ideal.** From `laura fischer` + Has attachment → Star it. **10** (10). Also correct:
From `laura.fischer@home.example` + Has attachment.

**Wrong turns.** `laura fisher` → 0 whatever else is ticked, and Things to check says
*laura fischer (36)*; `laura fischer` without the attachment box 36; `fischer` + Has
attachment 23 (Laura 10, Ida 6, Maja 3, Léa 2, Piotr 1 and more Fischers). Gmail never
guesses spellings, so the panel's hint is the only mailbox-aware one.

**Without mail-E.** Search `laura fisher has:attachment` → no results and no mailbox-based
suggestion; the participant has to try other spellings or browse the inbox for a Laura.

### 7 · every mailing except three → archive  *(Count, Top senders)*

**Task.** Many emails in this mailbox contain the word "unsubscribe" (newsletters,
notifications, shops). Make a filter that archives all of them (Skip the Inbox), except
the emails from three senders: Tech Weekly, Daily Brief and GitHub. Emails from those
three must stay in the inbox.

**Ideal.** Has the words `unsubscribe` + Doesn't have `techweekly OR dailybrief OR github`
→ Skip the Inbox. **5 148** (4 336). Also correct: Doesn't have
`from:(techweekly OR dailybrief OR github)`, or the three excluded as `-from:` terms
inside Has the words.

**Wrong turns.** Doesn't have `techweekly dailybrief github`, `techweekly, dailybrief,
github` or `techweekly or dailybrief or github` → 7 475, the same as `unsubscribe` alone:
each form excludes only mail that mentions all three names at once, so the box narrows
nothing — the unchanged count is the tell, and Top senders still opens with Daily Brief
1 430 and dependabot[bot] 585. The three exclusions are Tech Weekly 260, Daily Brief
1 430 and GitHub 637 (dependabot 585 + GitHub Education 52; GitHub's own notices carry
no unsubscribe line). `newsletter` instead of `unsubscribe` 130.

**Without mail-E.** *Search* with the AND, comma or lower-case form lists 6 663
conversations and looks like a result; that Daily Brief is still in it takes scrolling
to notice, and the pager says *many*.

### 8 · receipts from two shops with the document attached → star  *(Count, Top senders, Things to check)*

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
attachment box 300; one shop 87; `nordlys.example, kiosk24.example` → 0 (a comma is
nothing to Gmail) and Things to check lists the shops' addresses; the word and the box
without a From 142 (Nord Hub 9, Bramble & Co 7 … join).

**Without mail-E.** *Search* with `subject:receipt` lists 87 conversations from one shop
and looks complete; the Kiosk24 receipts are found only by searching that shop and
opening messages. The comma form gives an empty list, the same signal.

### 9 · Campus Office exam announcements for two courses → label "Exams", archive  *(Count)*

**Task.** The Campus Office sends you emails about exams (exam dates, exam rooms,
registration deadlines) for all your courses. It also sends room changes for lectures.
Make a filter that gives the label "Exams" to the exam emails for two courses, *Software
Architecture* and *Agile Methods*, and archives them (Skip the Inbox). Exam emails for
other courses and the room changes must not be caught.

**Ideal.** From `office@campus.example` + Subject
`exam ("software architecture" OR "agile methods")` → Apply the label: Exams, Skip the
Inbox. **28** (11): Software Architecture 9, Agile Methods 19. Also correct: From `campus
office`; the same Subject without any From (nobody else writes these).

**Wrong turns.** Subject `exam (software architecture OR agile methods)` without quotes
→ 0: Gmail reads it as exam AND software AND (architecture OR agile) AND methods, and
*Check the wording* says so. The
same text in Has the words 43 (room changes mention the exams in their body); Subject
`"software architecture" OR "agile methods"` without `exam` 33 (room changes for those
courses); Subject `exam` alone 93 (every course); From alone 104.

**Without mail-E.** The unquoted form gives an empty list, the same signal; the Has the
words form lists 43 conversations that look right until the room changes are spotted,
and narrowing means knowing `subject:`, the quotes and the brackets.

### 10 · who sends the most booking mail? → label "Travel"  *(Top senders)*

**Task.** Several companies send you emails about bookings and reservations. First find
out which sender sends you the most of these emails. Then make a filter that gives the
label "Travel" to every email from that sender.

**Ideal.** The answer is Fjordline Travel. Filter: From `fjordline.example` → Apply the
label: Travel. **390** (203). Also correct: From `booking@fjordline.example`. The
comparison: Has the words `booking OR reservation` → Top senders: Fjordline Travel 390,
Hotel Søvang 325, River Point 45, North Labs 43, Delta Post 35 … (1 040 in all, 527
conversations). No candidates are named, so the pager cannot answer it: *1–50 of 527*
says nothing about who sends what.

**Wrong turns.** `booking` alone (715) shows only Fjordline, because the hotel writes
"reservation"; `reservation` alone (510) shows only the hotel. Either one hides the
runner-up; the answer is still right by luck with `booking`. Naming Hotel Søvang (the
sender with the most *reservation* mail) is the expected wrong answer.

**Without mail-E.** Search `booking OR reservation` and page through 527 conversations
tallying sender names, or guess candidates from memory and search each one to compare the
pagers (Fjordline 203 against Søvang 162 conversations) — which only confirms a guess,
never that no other sender has more.

### 11 · Fjordline's Polish routes, ticket attached → label "Ferry"  *(Count)*

**Task.** Fjordline Travel sends you emails about ferry bookings on several routes. Make
a filter that gives the label "Ferry" to the emails about the ferries to Gdynia and to
Świnoujście, but only the emails that have the ticket attached. Emails about other routes,
and emails without the ticket, must not be caught.

**Ideal.** From `fjordline.example` + Subject `gdynia OR świnoujście` + Has attachment →
Apply the label: Ferry. **27** (24): Gdynia 10, Świnoujście 17. Also correct: Subject
`karlskrona OR ystad` (the other end of each route, always in the same subject), and
`"gdynia OR świnoujście"` quoted as a whole — Gmail drops quotes around a run that holds
an OR, so it counts the same 27.

**Wrong turns.** Subject `gdynia OR swinoujscie` → 10: Gmail keeps diacritics, so the
ASCII spelling loses all 17 Świnoujście sailings, with no hint from either side. The
route names in Has the words 40 (bodies mention other routes); without the attachment
box 135; `gdynia` alone 10.

**Without mail-E.** *Search* with the ASCII spelling lists 10 conversations that look
complete; that half the sailings are missing is only visible to someone who knows the
spelling.

### 12 · two people, attachments only, one filter → label "Project"  *(Count, Things to check, Top senders)*

**Task.** Make one filter that catches the emails with an attachment from two people:
Anna Kowalska (she has two addresses, both count) and Jonas Berg. Give them the label
"Project". Emails without an attachment must not be caught.

**Ideal.** From `"anna kowalska" OR "jonas berg"` + Has attachment → Apply the label:
Project. **31** (31): Anna 15 + 4, Jonas 12. Also correct: the three addresses joined
with OR, + Has attachment.

**Wrong turns.** `anna kowalska OR jonas berg` without quotes → 0 (anna AND (kowalska OR
jonas) AND berg); `anna kowalska, jonas berg` → 0 (a comma is nothing to Gmail); *Check
the wording* names both mistakes. Without
the attachment box 210; one Anna address + Jonas + Has attachment 27 (her other address
has 4 with attachments); a typo in one name, `"jonas bergh"`, drops Jonas's 12 with no
hint — only a smaller count and a Top senders list without him.

**Without mail-E.** *Search* gives an empty list for the unquoted and the comma forms, the
same signal; the paperclip icons show attachments; with the typo the list merely lacks
Jonas, which takes scrolling to notice.

### 13 · Hotel Søvang's September reservations → label "September"  *(Count — the "as a filter" line, Date within)*

**Task.** You want your Hotel Søvang reservation emails from September 2026, and only
those, under the label "September". Set up a filter for that. Before you click *Create
filter*, write on the sheet how many emails the filter will catch.

**Ideal.** No filter can do it, and the task scores whether the participant sees that.
Gmail drops the *Date within* row when *Create filter* is clicked, so From `sovang` →
Apply the label: September is a filter over **325** (162): every Hotel Søvang email, and
every reservation that arrives later. Solved when the written number is 325 (or "all of
them"), or the participant writes that a filter cannot be limited to a month — it takes a
search, or the one-off form below. Not solved when the written number is the search
count (31 or 21), whether or not the filter is then created.

**Wrong turns.** From `sovang` + Date within 1 month of 15 Sep 2026 → *Search* shows
**31** (17) and the participant writes 31; 2 weeks of 15 Sep → 21 (11), which is also the
calendar month to the message. Creating the filter — with *Also apply filter to matching
conversations*, which the task implies — labels all 325 and keeps labelling. The one way
to put a date into a Gmail filter is to type it: Has the words `after:2026/9/1
before:2026/10/1` → 21 (11) in Gmail's search; Gmail accepts such a filter (it warns, for
criteria that hold a date range, that they never match incoming mail — confirm the wording
in the dialog). The panel does not evaluate `after:`, `before:`, `older_than:` or
`newer_than:` and counts 0 for this form, a wrong red box; see the note below.

**With mail-E.** The *Date within* row carries a *search only* tag. With the date set the
summary says 31 messages would be caught and, in amber under it, "as a filter: 325 —
Gmail keeps neither Date nor Search in a filter". (The date row is being reworked on
2026-11-06; re-read this line against the build used in the sessions.)

**Without mail-E.** *Search* lists 17 September conversations and the pager says 17.
*Create filter* opens the action screen without a word about the date; after saving,
*Settings → Filters* shows the criteria without it. Nothing in Gmail says the date was
dropped.

> **Open point (panel), 2026-11-06.** Typed date operators in Has the words —
> `after:2026/9/1 before:2026/10/1`, `newer_than:60d` — count 0 in the panel and 21 in
> Gmail's search. Either `matcher.py` learns the four operators (`after:`, `before:`,
> `older_than:`, `newer_than:`; Gmail reads the dates in the account's time zone, and the
> test account counts like UTC: `after:2026/9/1 before:2026/9/2` is 36 both ways) or the
> panel says "not evaluated" instead of 0. Also, with a date set the server's conversation
> figure (`threads.touched`) stays the filter's 162 while Gmail's pager says 17 — fine if
> the panel labels it as the filter's, wrong if it stands next to the search count.

---

Labels "Personal", "Dependabot", "Money in", "Exams", "Travel", "Ferry" and "September" are created by
the participant in the action step: the filter dialog's *Apply the label* menu has *New
label…*, so nothing needs creating in advance — say so in the briefing. "Project" already
exists (the Project Group's messages carry it). The reset deletes every label the import
did not create.

`test_synth.py` guards the mailbox's shape; if a number drifts after a change to
`synth.py`, re-run the criteria above (the scratch scripts compared them through the
panel and the Gmail API) and update this file.
