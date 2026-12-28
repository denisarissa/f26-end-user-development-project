#!/usr/bin/env python3
"""Score a participant's exported Gmail filters against the experiment tasks.

    ./score.py FiltersParticipant_21.xml [more.xml …]      # TSV on stdout, one row per task

For every task the best-matching filter in the export is taken (participants make filters
in any order, retry, or skip one) and compared with the task's ideal set over demo.db:

    precision = caught ∩ ideal / caught        how much of what it catches is right
    recall    = caught ∩ ideal / ideal         how much of what it should catch it catches
    F1        = 2·P·R / (P + R)                the task's correctness, 0–1

F1 is 1 only for an exact filter, 0 for a filter that catches nothing right (or no filter),
and in between it punishes extra and missing mail alike. Counts are messages — what a
filter acts on. The TSV columns paste straight into the Results sheet of the workbook.
Self-check: the ideal criteria themselves score 1.0 (`./score.py --selftest`).
"""
import sys

import matcher
import serve

#: TASKS.md / TASKS-B.md — the ideal filter of every task, as the matcher reads it
IDEAL = {
    "A1": {"hasWords": "hello OR hi"},
    "A2": {"from": "laura fischer", "hasAttachment": True},
    "A3": {"from": "fjordbank.example", "subject": '"incoming transfer" OR "payment confirmation"'},
    "A4": {"from": "nordlys.example OR kiosk24.example", "hasWords": "receipt", "hasAttachment": True},
    "A5": {"from": "fjordline.example"},
    "A6": {"from": "sovang"},
    "B1": {"hasWords": "deadline OR reminder"},
    "B2": {"from": "oscar petersen", "hasAttachment": True},
    "B3": {"from": "fjordbank.example", "subject": '"transfer confirmation" OR "incoming payment"'},
    "B4": {"from": "bramble.example OR nordhub.example", "hasWords": "receipt", "hasAttachment": True},
    "B5": {"from": "ledgerly.example"},
    "B6": {"from": "fjordline"},
}


MIN_F1 = 0.1


def ids(dump, match):
    live = {m.id for m in dump.live}
    return {m.id for m in matcher.matching_messages(match, [], dump.mailbox)} & live


def prf(caught, ideal):
    hit = len(caught & ideal)
    p = hit / len(caught) if caught else 0.0
    r = hit / len(ideal) if ideal else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def align(caught, ideals):
    """{task: filter index}. Tasks are done in order — one set's 1–6, then the other's — and
    an export lists filters in creation order, so the filters are aligned to the tasks
    keeping both orders (max total F1; a retry or a skipped task is simply left out). Both
    set orders are tried and the better one kept. A filter written for B3 can then never
    score A3, and the one Fjordline filter goes to whichever of A5/B6 it was made for."""
    best = (-1.0, {})
    for order in (("A", "B"), ("B", "A")):
        tasks = [t for s in order for t in ideals if t[0] == s]
        # below MIN_F1 a filter is not an attempt at that task, only an accidental overlap
        f1 = [[v if (v := prf(got, ideals[t])[2]) >= MIN_F1 else 0.0 for t in tasks] for _, got in caught]
        n, m = len(caught), len(tasks)
        dp = [[0.0] * (m + 1) for _ in range(n + 1)]       # best total for filters[:i], tasks[:j]
        for i in range(1, n + 1):
            for j in range(1, m + 1):
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1], dp[i - 1][j - 1] + f1[i - 1][j - 1])
        pick, i, j = {}, n, m
        while i and j:
            if f1[i - 1][j - 1] > 0 and dp[i][j] == dp[i - 1][j - 1] + f1[i - 1][j - 1]:
                pick[tasks[j - 1]] = i - 1
                i, j = i - 1, j - 1
            elif dp[i][j] == dp[i - 1][j]:
                i -= 1
            else:
                j -= 1
        best = max(best, (dp[n][m], pick), key=lambda b: b[0])
    return best[1]


def score(path, dump):
    import rules
    filters = rules.parse_filters(path)
    caught = [(f, ids(dump, f.match)) for f in filters if not f.scope_lost]
    ideals = {t: ids(dump, m) for t, m in IDEAL.items()}
    chosen = align(caught, ideals)
    for task, ideal in ideals.items():
        if task not in chosen:
            yield task, "", 0, len(ideal), 0.0, 0.0, 0.0, ""
            continue
        f, got = caught[chosen[task]]
        p, r, f1 = prf(got, ideal)
        yield task, f.n, len(got), len(ideal), p, r, f1, "yes" if "star" in f.actions else "no"


def main(argv):
    dump = serve.Dump("demo.db")
    if argv == ["--selftest"]:
        for task, match in IDEAL.items():
            assert prf(ids(dump, match), ids(dump, match))[2] == 1.0, task
        print("ok")
        return
    print("file\ttask\tfilter\tcaught\tideal\tprecision\trecall\tF1\tstar")
    for path in argv:
        name = path.rsplit("/", 1)[-1]
        for task, n, got, ideal, p, r, f1, star in score(path, dump):
            print(f"{name}\t{task}\t{n}\t{got}\t{ideal}\t{p:.3f}\t{r:.3f}\t{f1:.3f}\t{star}")


if __name__ == "__main__":
    main(sys.argv[1:])
