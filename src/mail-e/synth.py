#!/usr/bin/env python3
"""A synthetic Gmail mailbox in dump.py's schema, so mail-E can be shared without anyone's mail.

    ./synth.py                                  # demo.db, seed 7, 13 000 messages, English
    ./synth.py --seed 3 --messages 500 --out small.db

Every person, company and address is invented, and every address ends in .example (RFC
2606: reserved, never anyone's). The text is English — the experiment's participants are
international students — over the real mailbox's proportions. The proportions are the real mailbox's shape as
`./export.py --stats` printed it on 2026-10-02 — tabs, list / auto / attachment rates,
sender concentration, thread lengths, arrival hours and weekdays, body lengths, read and
important rates — so the panel's numbers behave as they would on a real inbox. The text
is templates over one shared vocabulary (Nordlys receipts, Ledgerly invoices, Fjord
Bank transfers, GitHub notifications, the Python list …) that the sample filters and the README use too.

Deterministic: the same seed gives the same rows. Self-check: python3 test_synth.py
"""
import argparse
import datetime as dt
import email.utils
import itertools
import json
import math
import pathlib
import random
import sqlite3
import unicodedata

from dump import INSERT_COLUMNS, SCHEMA

COLUMNS = INSERT_COLUMNS + ["category"]
ME = ("Me", "me@mailbox.example")
START = dt.datetime(2024, 10, 1, tzinfo=dt.UTC)
END = dt.datetime(2026, 10, 1, tzinfo=dt.UTC)
# share of the real mail per UTC hour and per weekday (Mon first), from --stats
HOURS = [1, .6, .4, .3, .3, .6, 1.5, 3, 5.5, 8, 7, 7, 6, 5.5, 5.5, 5.5, 6, 7, 5.5, 4.5, 4,
         3.5, 2.5, 1.5]
WEEKDAYS = [16, 18, 17, 14, 17, 9, 8]
# Thread lengths for the streams that converse. Only ~a quarter of the mail converses,
# so these are long-tailed enough that ~7 % of *all* threads end up longer than one.
THREAD_LEN, THREAD_W = [1, 2, 3, 4, 5, 6, 7, 8], [54, 26, 7, 4, 3, 2.5, 2, 1.5]
ZIPF = .7   # within a long-tail pool, sender i gets 1/(i+1)^ZIPF of its mail

PEOPLE = [("Anna Kowalska", "anna.kowalska@mailbox.example"), ("Jonas Berg", "jonas.berg@mailbox.example"),
          ("Maria Nowak", "maria.nowak@mailbox.example"), ("Lars Holm", "lars@holm.example"),
          ("Ola Wiśniewska", "ola.w@mailbox.example")]
# the long tail's invented people: an international student's address book
FIRST = ["Emma", "Noah", "Sofie", "Lucas", "Freja", "Oliver", "Ida", "William", "Clara", "Magnus", "Alma",
         "Oscar", "Maja", "Elias", "Laura", "Felix", "Nora", "Anton", "Zofia", "Piotr", "Anna", "Mateusz",
         "Priya", "Chen", "Amara", "Tomás", "Léa", "Yusuf"]
LAST = ["Nielsen", "Jensen", "Hansen", "Andersen", "Larsen", "Berg", "Lund", "Holm", "Kowalska", "Nowak",
        "Schmidt", "Müller", "Rossi", "García", "Silva", "Smith", "Brown", "Okafor", "Nguyen", "Kim",
        "Petersen", "Madsen", "Novák", "Fischer"]

# share %, tab, list, auto (probability), attachment (probability), template families,
# senders (a list, or a long-tail pool: how many, the address's local part), threads
# (0 never, 1 follow-ups from the same sender, 2 the sender and I take turns).
# Named senders come first; they are the "top 20" that carry ~57 % of the mail.
STREAMS = [
    (2.0, "updates", 0, 1, .6, ["receipt"], [("Nordlys Store", "orders@nordlys.example")], 0),
    (1.0, "updates", 0, 1, .1, ["receipt"], [("Bramble & Co", "no-reply@bramble.example")], 0),
    (1.0, "updates", 0, 1, .1, ["shipped"], [("Kiosk24", "orders@kiosk24.example")], 0),
    (1.5, "updates", 0, 1, 1, ["invoice"], [("Ledgerly Invoicing", "invoices@ledgerly.example")], 0),
    (3.0, "updates", 0, 1, .25, ["ferry"], [("Fjordline Travel", "booking@fjordline.example")], 1),
    (2.5, "updates", 0, 1, .25, ["hotel"], [("Hotel Søvang", "reservations@sovang.example")], 1),
    (5.0, "updates", 0, 1, .05, ["bank", "payment"], [("Fjord Bank", "alerts@fjordbank.example")], 0),
    (1.5, "promotions", 1, 1, 0, ["deal"], [("Kiosk24 Deals", "deals@kiosk24.example")], 0),
    (1.5, "promotions", 1, 1, 0, ["promo"], [("Bramble & Co", "news@bramble.example")], 0),
    (2.0, "updates", 1, 1, 0, ["newsletter"], [("Tech Weekly", "hello@techweekly.example")], 0),
    (10.5, "updates", 1, 1, 0, ["digest"], [("Daily Brief", "newsletter@dailybrief.example")], 0),
    (6.0, "forums", 1, 0, .02, ["forum"], [("Python List", "python-list@lists.example")], 1),
    (2.5, "forums", 1, 0, .02, ["forum"], [("SDU Students", "students@lists.campus.example")], 1),
    (2.5, "forums", 1, 0, .02, ["forum"], [("Hackerspace", "talk@hackerspace.example")], 1),
    (5.5, "social", 1, .8, 0, ["social_note"] * 2 + ["social_list"], [("Linkspace", "notify@linkspace.example")], 0),
    (4.0, "social", 1, .8, 0, ["social_note"] * 2 + ["social_list"], [("Picshare", "noreply@picshare.example")], 0),
    (0.8, "updates", 0, 0, .3, ["campus"], [("Campus Office", "office@campus.example")], 1),
    (0.6, "primary", 0, 0, .3, ["lecturer"], [("Thiago Lecturer", "thiago@campus.example")], 2),
    (0.6, "primary", 0, 0, .3, ["group"], [("Project Group", "group@campus.example")], 1),
    # one platform, three addresses: the shape of the real mailbox's biggest sender
    (4.5, "updates", 1, 1, 0, ["dependabot"], [("dependabot[bot]", "notifications@github.example")], 0),
    (2.0, "updates", 0, 1, 0, ["github"], [("GitHub", "noreply@github.example")], 0),
    (0.4, "updates", 1, 1, 0, ["github_edu"], [("GitHub Education", "education@github.example")], 0),
    (4.0, "primary", 0, 0, .15, ["personal"], PEOPLE, 2),
    # the long tail: ~400 invented senders with a few messages each
    (1.5, "updates", 0, 1, .2, ["receipt", "shipped"], (15, "orders"), 0),
    (2.5, "updates", 0, 1, .2, ["ferry", "hotel"], (15, "booking"), 1),
    (1.0, "updates", 0, 1, .05, ["bank", "payment"], (5, "alerts"), 0),
    (1.0, "promotions", 1, 1, 0, ["deal", "promo"], (20, "promo"), 0),
    (1.0, "promotions", 1, 1, 0, ["newsletter"], (15, "newsletter"), 0),
    (8.5, "promotions", 1, .3, 0, ["digest"], (110, "news"), 0),
    (2.3, "updates", 1, 1, 0, ["digest"], (30, "info"), 0),
    (0.8, "updates", 1, 1, 0, ["jobs_intern", "jobs_full"], (6, "jobs"), 0),
    (5.0, "updates", 0, 1, .05, ["notify"], (80, "no-reply"), 0),
    (1.0, "forums", 1, 0, 0, ["forum"], (10, "list"), 1),
    (1.5, "social", 1, 1, 0, ["social_list"], (8, "notify"), 0),
    (6.7, "updates", 0, 0, .35, ["human", "human_alt"], (170, None), 0),
    (1.8, "primary", 0, 0, .25, ["personal"], (60, None), 1),
]

# family → (subjects, body); filled from values(). Each body leads with the words that
# make export.classify see its kind — the padding after it is deliberately kind-free.
FAMILIES = {
    "receipt": (["Your order {order} — receipt", "Order confirmation {order}", "Receipt for order {order}"],
                "Thank you for your order {order}.\nTotal: {amount} EUR, of which VAT 25%: {vat} EUR.\n"
                "Tracking number: {track}\nExpected delivery: {date}."),
    "shipped": (["Your order {order} has shipped", "Order {order}: on its way", "Order confirmation {order}"],
                "Thanks for shopping with {org}. Order {order} has been handed to the courier.\nTotal paid: {amount} EUR.\n"
                "Tracking number: {track}\nYour receipt is attached; your order history is in your account."),
    "invoice": (["Invoice {n}/{yy}", "New invoice for order {order}", "Invoice {n}/{yy} — your invoices for {month}"],
                "Please find attached invoice no. {n}/{yy} for order {order}.\nNet: {net} EUR\n"
                "VAT 25%: {vat} EUR\nTotal: {amount} EUR\nDue date: {date}.\nInvoice attached as PDF."),
    "ferry": (["Booking confirmation {ref}: {route}", "Your ticket for {date}", "Booking confirmed: {route}"],
              "Booking reference: {ref}\nRoute: {route}, departure {date} at {time}.\nTotal paid: {amount} EUR.\n"
              "Check-in closes 45 minutes before departure. Your booking confirmation is attached."),
    "hotel": (["Reservation confirmed — {hotel}", "Your reservation: {hotel}, {date}", "Reservation no. {ref}"],
              "Reservation {ref}: {hotel}, {city}, arrival {date}, {nights} nights.\nPrice: {amount} EUR, "
              "payable at the hotel.\nCheck-in from 15:00. Reservation number {ref}."),
    "bank": (["Transfer confirmation", "Balance update: {bal} EUR", "Incoming transfer {amount} EUR"],
             "A transfer of {amount} EUR from account {iban} has been completed.\nAvailable balance: {bal} EUR.\n"
             "{org} online banking — this message was sent automatically."),
    "payment": (["Payment confirmation", "Incoming payment: {amount} DKK", "Balance after transaction"],
                "A payment of {amount} DKK from account {iban} has been completed.\nAvailable balance: {bal} DKK.\n"
                "{org} online banking — this message was sent automatically."),
    "deal": (["-{pct}% on everything until Sunday", "Deal of the week: {product}", "A discount code for you"],
             "Until Sunday only: {pct}% off {product}.\nCode: SAVE{pct}\n"
             "Don't want these emails? Unsubscribe: {unsub}"),
    "promo": (["Sale: {pct}% off {product}", "Last call: {pct}% off", "New in: {product}, now on sale"],
              "Our sale is on: {pct}% off {product} until Sunday.\nUse code SAVE{pct} at checkout.\n"
              "Unsubscribe: {unsub}"),
    "newsletter": (["{org} #{n}: {topic}", "Newsletter #{n}: {topic}"],
                   "In this issue of the newsletter: {topic}.\nAlso: a webinar on {topic2}, {date}.\n"
                   "Unsubscribe: {unsub}"),
    "digest": (["{topic}", "Today: {topic}", "Webinar: {topic2}, {date}"],
               "Good morning. Today: {topic}.\nAlso worth reading: {topic2}.\n"
               "To stop receiving these, unsubscribe here: {unsub}"),
    "forum": (["[{tag}] {ftopic}"],
              "Hi all,\n{ftopic} — {fq}\n\n--\n{tag} mailing list · unsubscribe: {unsub}"),
    "social_note": (["{name} wants to connect", "You have {k} new notifications", "New notification from {name}"],
                    "{name} and {n} others interacted with your posts. See the notification on {org}.\n"
                    "Turn these emails off: {unsub}"),
    "social_list": (["{name} posted a new photo", "{name} commented: \"{short}\"", "See what's new from {name}"],
                    "{name} shared something new: \"{short}\"\nManage email settings: {unsub}"),
    "notify": (["Security alert: {event}", "Verify your email address", "Reminder: {event}",
                "Your verification code: {code}", "Reminder: {event} on {date}"],
               "This is an automatic notification from {org}: {event}, {date}.\n"
               "Verification code: {code}. If this wasn't you, change your password."),
    "dependabot": (["[{repo}] Bump {pkg} from {v1} to {v2} (PR #{pr})",
                    "[{repo}] Bump {pkg} from {v1} to {v2} in /{dir} (PR #{pr})"],
                   "Bumps {pkg} from {v1} to {v2}.\nRelease notes and commits are on the pull request page.\n"
                   "Dependabot will resolve any conflicts with this PR as long as you don't alter it yourself.\n\n"
                   "Reply to this email directly, view it on GitHub, or unsubscribe: {unsub}"),
    "github": (["[GitHub] A new SSH key was added to your account", "[GitHub] New sign-in from {browser}",
                "[{repo}] Your Dependabot alerts: {k} new vulnerabilities", "[GitHub] Please verify your email address"],
               "Hey {me}!\nThis is an automatic notification from GitHub about your account: {event}, {date}.\n"
               "If this wasn't you, review your security settings.\n\nThanks,\nThe GitHub Team"),
    "github_edu": (["Your GitHub Student Developer Pack", "GitHub Education: {topic}", "Welcome to GitHub Campus Experts"],
                   "Hi there,\nyour student benefits on GitHub are active until {date}. This month from GitHub Education: "
                   "{topic}.\n\nUnsubscribe from GitHub Education emails: {unsub}"),
    "jobs_intern": (["Internship: {role} at {org2}", "Summer internship — {role}, {city}",
                     "New internship matching your profile: {role}"],
                    "{org2} is looking for an intern: {role}, {city}. Paid internship for students, apply by {date}.\n\n"
                    "Unsubscribe: {unsub}"),
    "jobs_full": (["Job offer: {role}, {city}", "Open position: {role} at {org2}", "New jobs matching your profile: {role}"],
                  "{org2} has an open position: {role} ({city}). Full-time job, apply by {date}.\n\n"
                  "Unsubscribe: {unsub}"),
    "campus": (["Exam schedule: {course}", "Deadline: exam registration closes {date2}",
                "Exam in {course}: room and time", "Room change: {course} lecture"],
               "Dear students,\nthe exam in {course} takes place on {date} at {time}, room U{n}. "
               "Written exam, 3 hours.\nRegistration deadline: {date2}.\n\nCampus Office, Faculty of Engineering"),
    "lecturer": (["Slides for lecture {k}: {course}", "Deadline for assignment {k}", "Meeting about your project?"],
                 "Hi,\nthe slides for lecture {k} in {course} are up. The deadline for assignment {k} is {date}.\n"
                 "Could you send me a short status before our meeting?\n\nThiago, Faculty of Engineering"),
    "group": (["Project meeting on {day}", "Meeting notes {date}", "Deadline: report draft {date}"],
              "Hi all,\nmeeting on {day} at {time}, room U{n} on campus.\nAgenda: {topic}. "
              "Deadline for the draft is {date}.\n\nProject Group"),
    "personal": (["Quick question", "Hey", "Saturday?", "Photos from the trip", "Got a minute?", "Weekend"],
                 "Hi!\n{qen}\nLet me know.\n{first}"),
    "human": (["Regarding {thing}", "Following up on {thing}", "Question about {thing}"],
              "Hello,\nI'm writing about {thing}. {qen}\n\nBest regards,\n{org}"),
    "human_alt": (["About {thing}", "Quick one: {thing}"],
                  "Hi,\njust a short note about {thing}. {qen}\n\nKind regards,\n{org}"),
}
SHORT = {"personal", "reply"}
SAME_SUBJECT = {"ferry", "hotel", "campus"}   # automated follow-ups keep the subject, no Re:

QEN = ["Are you free on Friday evening?", "Could you send me the photos from the trip?",
       "Do you still have my charger?", "Want to grab coffee this week?", "Is the meeting on Thursday still on?",
       "What time does your train arrive?", "Can I borrow your bike this weekend?", "Are you coming to the concert on Saturday?"]
AEN = ["sure, works for me.", "can't make it this time, next week?", "yes, I'll send them tonight."]
TOPICS = ["a new bridge opens in the harbour", "a new park in the city centre", "how to read a train map",
          "the best soup recipes of the autumn", "elections in the student council", "a quiet week in the city",
          "how to save electricity in winter", "cycling across Funen", "five books for long evenings",
          "small gardens on city balconies", "curiosities of Scandinavian railways", "why nobody reads the manual"]
FORUM = {"python-list@lists.example": ["Type hints for nested dicts", "asyncio vs threads for a small crawler",
                                       "Packaging a CLI with pyproject.toml", "Is functools.cache thread-safe"],
         "students@lists.campus.example": ["Selling a bike, almost new", "Room available from November",
                                           "Study group for the exam", "Board games night on Friday"],
         "talk@hackerspace.example": ["3D printer is back online", "Soldering workshop next Tuesday",
                                      "Open meeting on Thursday", "Who left the oscilloscope on"],
         None: ["Help with a config file", "Next get-together", "Introductions thread", "Spare parts to give away"]}
TAGS = {"python-list@lists.example": "Python", "students@lists.campus.example": "Students",
        "talk@hackerspace.example": "talk"}
FQ = ["has anyone run into this before?", "any pointers welcome.", "happy to share notes afterwards.",
      "who is in?"]
EVENTS = ["password change", "new sign-in from Firefox", "subscription renewal", "new device added",
          "two-factor code requested", "profile update"]
THINGS = ["the flat on Vestergade", "the bike repair", "the football practice schedule",
          "the parcel left at the reception", "the choir rehearsal", "your dentist appointment"]
REPOS = ["lookahead", "mail-e", "beer-factory", "studia-jarvis", "fret-trainer"]
PKGS = ["eslint", "vite", "typescript", "pytest", "@types/node", "requests", "esbuild", "ruff"]
BROWSERS = ["Firefox on macOS", "Chrome on Windows", "Safari on iPhone"]
ROLES = ["Frontend Developer", "Data Analyst", "QA Engineer", "Backend Developer", "UX Designer"]
COURSES = ["Software Architecture", "Research Methods", "End-User Development", "Agile Methods", "Data Mining"]
HOTELS = [("Hotel Søvang", "Aarhus"), ("Strandhotel Nord", "Bergen"), ("Lakeside Guesthouse", "Kraków"),
          ("Hotel Bryggen", "Odense"), ("Seaside Inn Mewa", "Gdańsk")]
ROUTES = ["Kiel – Oslo", "Gdynia – Karlskrona", "Hirtshals – Kristiansand", "Świnoujście – Ystad"]
PRODUCTS = ["winter jackets", "desk lamps", "headphones", "mugs and jugs", "backpacks", "running shoes"]
NAMES = ["Emil", "Sofie", "Kasia", "Mikkel", "Freja", "Bartek", "Ida", "Tomek"]
SHORTS = ["What a view!", "Congrats!", "See you there", "Great shot", "Happy birthday!"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
ORG_A = ["Nord", "Blue", "Green", "Oak", "River", "Stone", "Silver", "North", "Sun", "Pine", "Harbour",
         "Maple", "Iron", "Cloud", "Amber", "Birch", "Coral", "Delta", "Echo", "Frost"]
ORG_B = ["Market", "Labs", "Works", "Studio", "Supply", "Travel", "Media", "Club", "Shop", "Hub", "House",
         "Post", "Point", "Press", "Gear", "Bureau", "Garden"]
MAIL_DOMAINS = ["mailbox.example", "post.example", "inbox.example", "home.example"]
# Padding: neutral paragraphs that make the median body ~2.5 k characters. None of these
# may contain a word export.classify keys on, or every newsletter would become a receipt.
PAD = ["We have spent the last few weeks looking at how people actually use the service.",
       "Most of the feedback we received was about speed, so that is where we started.",
       "The new version is calmer and easier to read on a small screen.",
       "Thank you to everyone who took the time to write to us.",
       "Some of the older pages will be moved over the coming months.",
       "If something looks wrong after the change, reply and tell us what you see.",
       "A short summary is at the top, the details follow below.",
       "There is more to say about this, and we will come back to it next time."]
FOLD = str.maketrans("ąćęłńóśźżøáéüäö", "acelnoszzoaeuao")


def tail(r):
    """The long-tail pools, in STREAMS order: invented organisations and people."""
    orgs = r.sample([f"{a} {b}" for a in ORG_A for b in ORG_B], len(ORG_A) * len(ORG_B))
    people = r.sample([(f, l) for f in FIRST for l in LAST], len(FIRST) * len(LAST))
    taken, pools = {e for _, e in PEOPLE}, []
    for *_, who, _ in STREAMS:
        if isinstance(who, list):
            pools.append(who)
            continue
        size, local, pool = *who, []
        while len(pool) < size:
            if local:
                org = orgs.pop()
                who = (org, f"{local}@{org.lower().replace(' ', '')}.example")
            else:
                f, l = people.pop()
                addr = unicodedata.normalize("NFKD", f"{f}.{l}".lower().translate(FOLD)).encode("ascii", "ignore").decode()
                who = (f"{f} {l}", addr + "@" + r.choice(MAIL_DOMAINS))   # addresses are ASCII, names are not
            if who[1] not in taken:      # Anna Kowalska is a named contact already
                taken.add(who[1])
                pool.append(who)
        pools.append(pool)
    return pools


def values(r, when, sender):
    amount = r.randint(1500, 250000) / 100
    day = lambda k: (when + dt.timedelta(days=k)).strftime("%d.%m.%Y")
    hotel, city = r.choice(HOTELS)
    return {"amount": f"{amount:.2f}", "net": f"{amount / 1.23:.2f}", "vat": f"{amount - amount / 1.23:.2f}",
            "bal": f"{r.randint(20000, 3000000) / 100:.2f}", "order": f"{r.choice('NBK')}{r.randint(100000, 999999)}",
            "track": str(r.randint(10 ** 11, 10 ** 12 - 1)), "ref": f"FJ{r.randint(10000, 99999)}",
            "n": r.randint(2, 400), "k": r.randint(1, 9), "pct": r.choice([10, 15, 20, 25, 30, 40, 50]),
            "yy": when.year, "month": when.strftime("%m.%Y"), "date": day(r.randint(1, 21)),
            "date2": day(r.randint(-10, -1)), "time": f"{r.choice([8, 9, 10, 12, 14, 16])}:{r.choice(['00', '30'])}",
            "day": r.choice(DAYS), "nights": r.randint(1, 5), "code": str(r.randint(100000, 999999)),
            "iban": f"PL** **** **** **** **** **** {r.randint(1000, 9999)}", "hotel": hotel, "city": city,
            "route": r.choice(ROUTES), "product": r.choice(PRODUCTS), "course": r.choice(COURSES),
            "topic": r.choice(TOPICS), "topic2": r.choice(TOPICS), "event": r.choice(EVENTS),
            "thing": r.choice(THINGS), "qen": r.choice(QEN),
            "repo": r.choice(REPOS), "pkg": r.choice(PKGS), "pr": r.randint(100, 999),
            "v1": f"{r.randint(1, 8)}.{r.randint(0, 20)}.{r.randint(0, 9)}", "v2": f"{r.randint(9, 12)}.{r.randint(0, 20)}.0",
            "dir": r.choice(["frontend", "api", "docs"]), "browser": r.choice(BROWSERS), "role": r.choice(ROLES),
            "org2": f"{r.choice(ORG_A)} {r.choice(ORG_B)}", "me": ME[0],
            "name": r.choice(NAMES), "short": r.choice(SHORTS), "fq": r.choice(FQ),
            "ftopic": r.choice(FORUM.get(sender[1], FORUM[None])),
            "tag": TAGS.get(sender[1], sender[0].split()[0]), "org": sender[0], "first": sender[0].split()[0],
            "unsub": f"https://{sender[1].partition('@')[2]}/unsubscribe?u={r.randint(10 ** 5, 10 ** 6)}"}


def body_of(r, core, short):
    """The template's text, then neutral paragraphs up to a log-normal length (median ~2.5 k)."""
    target = r.lognormvariate(5.3, .5) if short else min(32_000, r.lognormvariate(7.95, 1.3))
    paras = [core]
    while sum(map(len, paras)) < target:
        paras.append(" ".join(r.sample(PAD, r.randint(2, 4))))
    return "\n\n".join(paras)


def build(path, seed=7, n=13000):
    """Write a fresh mailbox of `n` messages to `path`; returns a one-line summary dict."""
    r = random.Random(seed)
    pools = tail(r)
    days = (END - START).days
    # denser recently, and weighted by weekday; the hour is drawn separately
    cum_days = list(itertools.accumulate((.25 + (i / days) ** 1.5) * WEEKDAYS[(START + dt.timedelta(i)).weekday()]
                                         for i in range(days)))
    quotas = [round(s[0] * n / 100) for s in STREAMS]
    quotas[STREAMS.index(max(STREAMS, key=lambda s: s[0]))] += n - sum(quotas)

    msgs, thread = [], 0
    for (_, tab, is_list, auto, attach, fams, _, mode), pool, quota in zip(STREAMS, pools, quotas):
        weights = [1 / (i + 1) ** ZIPF for i in range(len(pool))]
        while quota > 0:
            k = min(quota, r.choices(THREAD_LEN, THREAD_W)[0] if mode else 1)
            quota -= k
            thread += 1
            sender, fam = r.choices(pool, weights)[0], r.choice(fams)
            t0 = START + dt.timedelta(days=r.choices(range(days), cum_weights=cum_days)[0],
                                      hours=r.choices(range(24), HOURS)[0], seconds=r.randrange(3600))
            times = [t0]
            for _ in range(k - 1):
                times.append(times[-1] + dt.timedelta(minutes=r.randint(20, 3 * 24 * 60)))
            shift = max(dt.timedelta(0), times[-1] - END + dt.timedelta(minutes=5))
            subjects, core = FAMILIES[fam]
            v = values(r, t0, sender)       # one draw per thread: the route, hotel, package, course,
            subject = r.choice(subjects).format_map(v)   # role… in the subject is the one in the body
            for i, when in enumerate(t - shift for t in times):
                mine = mode == 2 and i % 2 == 1
                if mine:
                    text = f"Hi {v['first']},\n{r.choice(AEN)}\n\nMe"
                    msgs.append(message(r, thread, when, ME, [sender], "Re: " + subject,
                                        body_of(r, text, True), "primary", 0, 0, 0, "reply"))
                    msgs[-2]["flags"] += ["\\Answered"] * ("\\Answered" not in msgs[-2]["flags"])
                    continue
                subj = subject if i == 0 or fam in SAME_SUBJECT else "Re: " + subject
                cc = [PEOPLE[1], PEOPLE[4]] if fam == "group" else []
                msgs.append(message(r, thread, when, sender, [ME], subj,
                                    body_of(r, core.format_map(v), fam in SHORT), tab, is_list,
                                    r.random() < auto, r.random() < attach, fam, cc))
    return write(r, path, msgs)


def message(r, thread, when, frm, to, subject, body, tab, is_list, auto, attach, fam, cc=()):
    mine = frm == ME
    seen = mine or r.random() < .2
    labels = ["\\Sent"] if mine else ["\\Inbox"] * (r.random() < .85)
    if r.random() < (.85 if tab == "primary" or fam in ("bank", "payment", "invoice", "ferry", "hotel") else .12):
        labels.append("\\Important")
    starred = not mine and r.random() < .003
    labels += ["\\Starred"] * starred
    if not mine:
        labels.append("CATEGORY_" + ("PERSONAL" if tab == "primary" else tab.upper()))
    labels += (["Invoices"] * (fam == "invoice" and r.random() < .6) + ["University"] * (fam in ("campus", "lecturer"))
               + ["Project"] * (fam == "group"))
    size = len(body.encode()) + r.randint(1500, 5000)
    if attach:   # a PDF or a photo: log-uniform between 100 kB and 8 MB
        size = int(math.exp(r.uniform(math.log(100_000), math.log(8_000_000))))
    addrs = lambda xs: json.dumps([{"name": a, "email": b} for a, b in xs], ensure_ascii=False)
    return {"thread": thread, "received_ms": int(when.timestamp() * 1000),
            "date_header": email.utils.format_datetime(when), "from_name": frm[0], "from_email": frm[1],
            "to_addrs": addrs(to), "cc_addrs": addrs(cc), "subject": subject, "body": body, "body_truncated": 0,
            "labels": labels, "flags": ["\\Seen"] * seen + ["\\Flagged"] * starred,
            "is_list": is_list, "list_id": f"{frm[0]} <{frm[1].replace('@', '.')}>" if is_list else None,
            "is_auto": int(auto), "has_attachment": int(attach), "size": size,
            "category": tab}


def write(r, path, msgs):
    """Gmail's ids are time-ordered 19-digit numbers and a thread's id is its first message's."""
    msgs.sort(key=lambda m: m["received_ms"])
    used, thrids = set(), {}
    for uid, m in enumerate(msgs, 1):
        while (mid := (m["received_ms"] << 20) | r.randrange(1 << 20)) in used:
            pass
        used.add(mid)
        m.update(gm_msgid=str(mid), gm_thrid=thrids.setdefault(m["thread"], str(mid)), uid=uid)
        if "\\Answered" in m["flags"] and "\\Seen" not in m["flags"]:
            m["flags"].insert(0, "\\Seen")    # I replied to it, so I read it
        m["labels"], m["flags"] = json.dumps(m["labels"]), json.dumps(m["flags"])
    pathlib.Path(path).unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.executemany(f"INSERT INTO messages ({','.join(COLUMNS)}) VALUES ({','.join('?' * len(COLUMNS))})",
                   [[m[c] for c in COLUMNS] for m in msgs])
    db.execute("INSERT INTO state VALUES ('dataset_type', 'synthetic-v1')")
    db.commit()
    db.close()
    day = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%d")
    return {"messages": len(msgs), "threads": len(thrids), "senders": len({m["from_email"] for m in msgs}),
            "from": day(msgs[0]["received_ms"]) if msgs else "", "to": day(msgs[-1]["received_ms"]) if msgs else ""}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="demo.db")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--messages", type=int, default=13000)
    args = ap.parse_args()
    s = build(args.out, args.seed, args.messages)
    print(f"{args.out}: {s['messages']} synthetic messages, {s['threads']} threads, {s['senders']} senders "
          f"(seed {args.seed})")
    print(f"{s['from']} → {s['to']}, every address ends in .example — ./serve.py --db {args.out}")


if __name__ == "__main__":
    main()
