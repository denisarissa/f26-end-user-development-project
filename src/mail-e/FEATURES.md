# mail-E — what it does, and what the data would let it do

mail-E is a Chrome side panel for Gmail's own *search options / Create filter* dialog. While you type a filter there, it previews — against a local copy of a mailbox — what the filter would do. It never writes to Gmail. The matching engine is a port of the mail-e app's (the study replica), so both answer the same question the same way.

## What it does today

**Live preview, per keystroke**
- Count and share of the mailbox, the newest matches (linking into Gmail), the funnel (how much each criterion narrowed), top senders, category breakdown.
- Reads all nine rows of Gmail's dialog; says what the *filter* keeps when Gmail drops *Date within* / *Search in* at Create filter (search-vs-filter count).
- On the actions screen, **what will happen**: a row per ticked action with how many caught messages change state and how many already are there (*14 leave the inbox · 3 already out*, *9 get the label Finance · 2 already have it*), red for trash and forward, and a *→ Trash* / *→ Finance* / *no change* mark on every caught message; whether it applies to new mail only or to the existing messages too; Gmail's own "also apply to N" next to mail-E's count; action-aware warnings (*would trash 17 that look like receipts*, *would forward 3 from a contact*).
- A four-step strip, and a **?** on every block explaining how it is computed and why.

**Verification (the EUD testing-and-verification part)**
- **Test cases**: mark any listed message *must* / *must not* match; the verdict (*3 of 4 met — 1 missed, 0 unwanted*) re-runs on every edit and persists across edits.
- **Near misses**: messages failing exactly one criterion, each saying which — "+41 if you dropped *Has attachment*".
- **Experiment build** (what participants see): the count in conversations (Gmail's own number) with the messages under it, red-framed at 0 with the box where it drops to 0, amber when the date range reaches into the future, and the *As a filter* line when Date within or Search is set; *Check the wording*, amber-framed, for a lower-case `or`, an `and`, a comma between terms or an unquoted phrase next to an OR; *Addresses containing “…”* for what is being typed in From; *Things to check* for a typo; *Top senders*; and after *Create filter* a **Filter created** box with the criteria, the actions and today's count — Gmail itself only flashes a toast.
- **Hints from inbox analysis**: nothing matches and which criterion emptied it, with the nearest senders/words that do exist; a filter catching a quarter of the mailbox; a criterion that narrows nothing; hits only in the body; conversations that would be split; a filter whose last match is months old (filters act on new mail only); word forms the query misses (no stemming); semantic traps (several words in *Doesn't have*, a comma that means nothing to Gmail, a lower-case `or` or an `and` that Gmail ignores, a phrase of several words around an OR without quotes).
- **Risk flags** on the matched set: unread from a human, looks like a receipt / booking, from a contact, list, auto-generated.

**Clashes with your existing filters** (from Gmail's filter export)
- Which existing filters also act on the matched mail, how much they overlap, whether one contains the other (*everything this catches is already handled by "Receipts"*), and named contradictions (*one trashes what the other labels*, *categorises as X on one side, Y on the other*).
- The filter set's own health: dead filters (match nothing), contradicting pairs among them, approximated rules (Gmail operators the engine does not model, shown as such).

**Other**: paints itself in Gmail's theme (read off the page and a screenshot); a read-only IMAP dumper to build the local copy from any Gmail account, and a synthetic-mailbox generator so the tool can be shared without anyone's mail.

## The data it has (per message, from a read-only IMAP dump)

Message and thread ids · sender name and address · recipients (To, Cc) · subject · plain-text body · Gmail labels and tab (Primary/Promotions/…) · read, starred, important · arrival time · list mail (List-Unsubscribe) · auto-generated (Auto-Submitted, no-reply) · attachments · size. Derived: contacts (people you have written to), heuristic kinds (receipt, booking, bank, newsletter, work, personal), thread states (unanswered, I replied), per-filter match sets, and the user's existing filters (criteria + actions).

## What that data could still give us (EUD-relevant, not built)

1. **Expectation suites as first-class programs** — test cases kept per filter, re-run when the mailbox grows; coverage of *effects* (label / archive / trash / forward), not just matches — the study's verdict bar, in the real tool.
2. **Why-not and repair** — for a near miss, the one criterion it fails and the smallest edit that would include it; from must / must-not sets, candidate filters synthesised and ranked by precision/recall on the mailbox (example-based authoring: "pick three messages, get a filter").
3. **Backtesting over time** — "had this filter existed since March": matches per week, first/last, what else would have been affected; the retroactive-apply preview Gmail only shows as a number.
4. **Effect plan over time** — the per-action plan exists; what is missing is the clock: *had this filter existed since March*, and the thread view below.
5. **Thread semantics** — filters act on messages, Gmail shows conversations: which conversations get split, which of your own replies get caught, which unanswered threads get hidden.
6. **Filter-set lint** — shadowed and redundant filters, catch-alls, duplicate forwards, rules that have not fired in a year, the closest existing filter to the one being written ("edit that one instead").
7. **Rules from habits** — senders you always archive or label by hand, labels applied manually that a filter could apply: suggested filters with the evidence (the messages), accepted or declined by the user.
8. **Honest fidelity reporting** — per filter, where the engine and Gmail disagree (Cc, operators not modelled; word, diacritic and From-box semantics were probed on the test account on 2026-10-31 and aligned) measured on a test account, shown as a divergence note rather than hidden.
9. **Study instruments** — per-edit logs (iterations, time to first preview, test cases authored, verdict reads, near misses opened), confidence prompts at submit: the measures of the Verdict design, collected by the same tool participants use.
10. **Beyond mail** — the engine is a pure function from items to outcomes over a JSON schema; the same preview/test-case stage fits any trigger-action rule set with a finite corpus (smart-home logs, Slack/Zapier rules), which is the domain-parameterised claim of the project.
