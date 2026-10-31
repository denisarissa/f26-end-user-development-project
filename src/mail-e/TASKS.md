# Experiment tasks

Twelve filter-writing tasks over the synthetic mailbox `demo.db` (`./synth.py`, seed 7,
13 000 messages, English, every address ends in `.example`), which is also what the test
Gmail account holds. Between participants `gmail_reset.py` puts the account back.

**Scoring.** Every task has one ideal set of messages. A task is solved when the saved
filter's criteria select exactly that set and the action is the one asked. Criteria that
select the same messages another way ("also correct" below) count as solved. Both groups
are scored the same way after the session, by running the participant's criteria through
the panel (`POST /match`) or Gmail search — not by the number the participant saw.

**Where the numbers come from.** Each count is the panel's count *and* Gmail's own search
count for the same criteria: 96 criteria (every ideal, alternative and wrong turn below)
were compared on 2026-10-31 through `messages.list(q=…)`, paged and counted, with zero
differences. The number in brackets is the conversations Gmail's list and pager show for
the same search (`threads.list`); Gmail groups messages into conversations, which is why
the mailbox looks like 11 209 rather than 13 000.

**Six tasks need two or three boxes at once** (4, 5, 6, 8, 9, 12: From plus Subject, Has
the words or Has attachment), so a filter can be wrong in more than one place and a
count that merely looks plausible is the trap.

**The three things the experiment build of the panel shows**, and which tasks test them:

- **Count** — how many messages the filter catches, on every keystroke, 0 the moment a
  form is wrong, and unchanged when a box narrows nothing: tasks 3, 5, 8, 9, 11, 12.
- **Things to check** — close matches when a box catches nothing (a typo, a misremembered
  name): tasks 6, 7, 12.
- **Top senders** — who is behind the match, to find addresses and compare senders:
  tasks 1, 2, 4, 7, 9, 10.

**The control group** (plain Gmail) previews a filter the only way Gmail offers: fill the
criteria in the filter dialog and press *Search* instead of *Create filter*. Gmail then
lists the matching conversations; the pager at the top right gives their number (for
large sets it says *many* until the last page), and an empty list is the only signal a
form is wrong. Sender addresses are seen by hovering a name or opening a message. "Without
mail-E" under each task is that path.

---

### 1 · GitHub, every address → Primary  *(Top senders)*

**Task.** GitHub writes to you from more than one address. Create a filter that catches
every email from GitHub, whatever the address, and categorises it as Primary.

**Ideal.** From `github.example` → Categorise as: Primary. **897** (897). Also correct:
From `github`.

**Wrong turns.** One address only: `noreply@github.example` 260, `notifications@github.example`
585, `education@github.example` 52. Top senders lists all three under `github`.

**Without mail-E.** Search `github`, read the three sender names in the list and hover them
for the addresses; how many each sends needs one search per address.

### 2 · Anna Kowalska, both addresses → label "Personal"  *(Top senders)*

**Task.** Your friend Anna Kowalska writes to you from two different addresses. Create a
filter that catches her emails from both addresses and applies the label "Personal".

**Ideal.** From `anna kowalska` → Apply the label: Personal. **114** (88). Also correct:
From `anna.kowalska@mailbox.example OR anna.kowalska@home.example`.

**Wrong turns.** `anna.kowalska@mailbox.example` alone 104 (the other address has 10);
`kowalska` 151 (Noah, Yusuf, Léa… Kowalska come along). Top senders shows the two Annas
as two rows with the same name and different addresses.

**Without mail-E.** Search `anna kowalska`; both addresses show the same display name, so
the second one is found only by hovering or opening messages. `kowalska` looks right in
the list unless the other first names are noticed.

### 3 · hello OR hi → star  *(Count — show the OR / AND card)*

**Task.** Create a filter that stars every email containing the word "hello" or the word
"hi".

**Ideal.** Has the words `hello OR hi` → Star it. **3 653** (2 423).

**Wrong turns.** `hello or hi` → 0 (lower-case `or` is a plain word, so this is hello AND
or AND hi); `hello hi` is an AND too. `hello` alone 706 (260 of them only because Tech
Weekly writes from hello@techweekly.example — Gmail searches the From header), `hi` alone
2 947.

**Without mail-E.** *Search* in the filter dialog: `hello or hi` returns an empty list,
the same signal with more clicks; the two partial counts need two more searches.

### 4 · Dependabot pull requests for one repository → label "Dependabot"  *(Top senders, Count)*

**Task.** Dependabot opens pull requests in five of your repositories. Create a filter
that catches only the Dependabot pull-request notifications for the `studia-jarvis`
repository and applies the label "Dependabot". The Dependabot *security alerts* for the
same repository, which GitHub sends from another address, must not be caught.

**Ideal.** From `notifications@github.example` + Subject `studia-jarvis` → Apply the
label: Dependabot. **112** (112). Also correct: From `dependabot` with the same Subject;
Subject `"[studia-jarvis]"`.

**Wrong turns.** Subject `studia-jarvis` alone, Has the words `studia-jarvis`, or From
`github` + Subject `studia-jarvis` → 126: the 14 security alerts from
noreply@github.example carry the same `[studia-jarvis]` tag, and Top senders shows them
as a second row, *GitHub 14*. From `dependabot` alone 585 (all five repositories).

**Without mail-E.** Search `studia-jarvis`, notice two sender names in the list
(dependabot[bot] and GitHub), open one of each to read the addresses, add `from:`.

### 5 · Fjord Bank's payment confirmations only → label "Payments"  *(Count)*

**Task.** Fjord Bank sends you payment confirmations, transfer confirmations, balance
notices and other alerts, all from one address. Create a filter that applies the label
"Payments" to the payment confirmations only.

**Ideal.** From `fjordbank.example` + Subject `payment confirmation` → Apply the label:
Payments. **103** (103). Also correct: Subject `"payment confirmation"`, or Has the words
`"payment confirmation"` with the same From.

**Wrong turns.** Subject `payment` 238 (other alerts have *payment* in the subject too);
Has the words `payment` 332 (and in the body); Subject `confirmation` 203 (transfer
confirmations come along); Subject `payment` without the From 277 (shops' mail joins);
From alone 650. Only the two-word subject reaches 103.

**Without mail-E.** Search `from:fjordbank payment`: the list mixes payment confirmations
with other alerts whose subject mentions a payment, which only reading the subjects
reveals; narrowing to the subject means knowing `subject:`.

### 6 · a misremembered name, attachments only → star  *(Things to check)*

**Task.** A friend whose name you remember as "Laura Fisher" sends you photos. Create a
filter that stars her emails that have an attachment.

**Ideal.** From `laura fischer` + Has attachment → Star it. **15** (15). Also correct:
From `laura.fischer@home.example` + Has attachment.

**Wrong turns.** `laura fisher` → 0 whatever else is ticked, and Things to check says
*laura fischer (31)*; `laura fischer` without the attachment box 31; `fischer` + Has
attachment 42 (Laura 15, Ida 10, Amara 4, Oscar 3 and more Fischers). Gmail keeps
diacritics and never guesses spellings, so the panel's hint is the only mailbox-aware one.

**Without mail-E.** Search `laura fisher has:attachment` → no results and no mailbox-based
suggestion; the participant has to try other spellings or browse the inbox for a Laura.

### 7 · two newsletters, one filter → label "Read later"  *(Top senders, Things to check)*

**Task.** Create one filter that applies the label "Read later" to the two newsletters
Tech Weekly and Daily Brief, and nothing else.

**Ideal.** From `techweekly.example OR dailybrief.example` → Apply the label: Read later.
**1 690** (1 690). Also correct: From `"tech weekly" OR "daily brief"`, or the two
addresses `hello@techweekly.example OR newsletter@dailybrief.example`.

**Wrong turns.** `tech weekly OR daily brief` without quotes → 0: Gmail reads it as tech
AND (weekly OR daily) AND brief; Things to check lists *tech weekly (260)* and *daily brief
(1 430)*. From `newsletter` 1 560 (Daily Brief's address plus three small newsletters, no
Tech Weekly); Has the words `newsletter` 1 820; `unsubscribe` 7 475.

**Without mail-E.** Search each name, hover to read the two addresses, join them with OR,
*Search* again to see the list is not empty.

### 8 · invoices and receipts with the document attached → star  *(Count)*

**Task.** Create a filter that stars the invoices and receipts that come with the document
attached. Invoices come from Ledgerly Invoicing; receipts come from the shops you order
from; the copies without an attachment must not be starred.

**Ideal.** Has the words `invoice OR receipt` + Has attachment → Star it. **366** (366).

**Wrong turns.** Without the attachment box 752; `invoice` + Has attachment 195 (Ledgerly
only); `receipt` + Has attachment 171 (the shops only); `invoice or receipt` → 0; Subject
`invoice OR receipt` + Has attachment 333 (some receipts say it only in the body).

**Without mail-E.** *Search* shows both kinds mixed, with paperclip icons; whether every
receipt is in means scrolling 366 conversations.

### 9 · Campus Office exam announcements only → label "Exams", archive  *(Top senders, Count)*

**Task.** Create a filter that labels the Campus Office's exam announcements (exam
schedules, exam rooms, registration deadlines) "Exams" and archives them. The Campus
Office's room changes for lectures, and the mail from Thiago (the lecturer), the Project
Group and the SDU Students list, must not be caught.

**Ideal.** From `office@campus.example` + Subject `exam` → Apply the label: Exams, Skip the
Inbox. **81** (52). Also correct: From `campus office` + Subject `exam`.

**Wrong turns.** Has the words `exam` with the From → 104: every Campus Office email
mentions exams in its body, room changes included, so the count equals the From alone —
that unchanged number is the tell. Doesn't have `room` → 0 (every one mentions a room
too). `exam` alone 243 (SDU Students 139 come along); Subject `exam` without the From
163; `campus` 558 (SDU Students 325, Campus Office 104, Project Group 78, Thiago 51).

**Without mail-E.** Search `from:office@campus.example exam`: all 104 are listed and it
looks right; only reading the subjects shows the room changes slipped in, and narrowing
means knowing `subject:`.

### 10 · who sends the most booking mail? → label "Travel"  *(Top senders)*

**Task.** Several companies send you emails about bookings (booking confirmations,
reservations). Find out which sender sends you the most of them, then create a filter
that applies the label "Travel" to every email from that sender.

**Ideal.** The answer is Fjordline Travel. Filter: From `fjordline.example` → Apply the
label: Travel. **390** (186). Also correct: From `booking@fjordline.example`. The
comparison: Has the words `booking OR reservation` → Top senders: Fjordline Travel 390,
Hotel Søvang 325, North Labs 63, River Bureau 49, Harbour Studio 28 … (1 040 in all, 514
conversations). No candidates are named, so the pager cannot answer it: *1–50 of 514*
says nothing about who sends what.

**Wrong turns.** `booking` alone (715) shows only Fjordline, because the hotel writes
"reservation"; `reservation` alone (491) shows only the hotel. Either one hides the
runner-up; the answer is still right by luck with `booking`. Naming Hotel Søvang (the
sender with the most *reservation* mail) is the expected wrong answer.

**Without mail-E.** Search `booking OR reservation` and page through 514 conversations
tallying sender names, or guess candidates from memory and search each one to compare the
pagers (Fjordline 186 against Søvang 154 conversations) — which only confirms a guess,
never that no other sender has more.

### 11 · exactly the 104 job offers → label "Jobs"  *(Count)*

**Task.** Job boards send you job and internship offers. There are exactly 104 such
emails. Create a filter that catches all 104 and nothing else, and applies the label
"Jobs".

**Ideal.** Has the words `internship OR job` → Apply the label: Jobs. **104** (104). Also
correct: From `jobs@` (all six boards write from jobs@…).

**Wrong turns.** `internship` 44; `job` 60. Only an OR, or the address, reaches 104.

**Without mail-E.** *Search*, then read the pager: offers are single-message conversations,
so *1–50 of 104* is the same number.

### 12 · two people, attachments only, one filter → label "Project"  *(Count, Things to check)*

**Task.** Create a single filter that catches the emails with attachments from Anna
Kowalska (both her addresses) and from Jonas Berg, and applies the label "Project".

**Ideal.** From `"anna kowalska" OR "jonas berg"` + Has attachment → Apply the label:
Project. **26** (25): Anna 12 + 3, Jonas 11. Also correct: the three addresses joined
with OR, + Has attachment.

**Wrong turns.** `anna kowalska OR jonas berg` without quotes → 0 (anna AND (kowalska OR
jonas) AND berg); `anna kowalska, jonas berg` → 0 (a comma is nothing to Gmail); without
the attachment box 193; one Anna address + Jonas + Has attachment 23 (her other address
has 3 with attachments); a typo in one name, `"jonas bergh"`, drops Jonas's 11 with no
hint — only a smaller count and a Top senders list without him.

**Without mail-E.** *Search* gives an empty list for the unquoted and the comma forms, the
same signal; the paperclip icons show attachments; with the typo the list merely lacks
Jonas, which takes scrolling to notice.

---

Labels "Personal", "Dependabot", "Payments", "Read later", "Exams", "Travel" and "Jobs"
are created by the participant in the action step; "Project" already exists (the Project
Group's 78 messages carry it). The reset deletes every label the import did not create.

`test_synth.py` guards the mailbox's shape; if a number drifts after a change to
`synth.py`, re-run the criteria above (the scratch scripts compared them through the
panel and the Gmail API) and update this file.
