#!/usr/bin/env python3
"""A synthetic Gmail mailbox in dump.py's schema, so mail-E can be shared without anyone's mail.

    ./synth.py                                  # demo.db, seed 7, 3 900 messages
    ./synth.py --seed 3 --messages 500 --out small.db

Every person, company and address is invented, and every address ends in .example (RFC
2606: reserved, never anyone's). The proportions are the real mailbox's shape as
`./export.py --stats` printed it on 2026-10-02 — tabs, list / auto / attachment rates,
sender concentration, thread lengths, arrival hours and weekdays, body lengths, read and
important rates — so the panel's numbers behave as they would on a real inbox. The text
is templates over one shared vocabulary (Nordlys receipts, Fakturownia invoices, Fjord
Bank transfers, the Python list …) that the sample filters and the README use too.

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
import re
import sqlite3

from dump import INSERT_COLUMNS, SCHEMA
from export import FIRST, LAST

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

# share %, tab, list, auto (probability), attachment (probability), template families,
# senders (a list, or a long-tail pool: how many, the address's local part), threads
# (0 never, 1 follow-ups from the same sender, 2 the sender and I take turns).
# Named senders come first; they are the "top 20" that carry ~57 % of the mail.
STREAMS = [
    (2.0, "updates", 0, 1, .6, ["receipt_en"], [("Nordlys Store", "orders@nordlys.example")], 0),
    (1.0, "updates", 0, 1, .1, ["receipt_en"], [("Bramble & Co", "no-reply@bramble.example")], 0),
    (1.0, "updates", 0, 1, .1, ["receipt_pl"], [("Kiosk24", "sklep@kiosk24.example")], 0),
    (1.5, "updates", 0, 1, 1, ["invoice"], [("Fakturownia", "faktury@fakturownia.example")], 0),
    (3.0, "updates", 0, 1, .25, ["ferry"], [("Fjordline Travel", "booking@fjordline.example")], 1),
    (2.5, "updates", 0, 1, .25, ["hotel"], [("Hotel Søvang", "reservations@sovang.example")], 1),
    (5.0, "updates", 0, 1, .05, ["bank_pl", "bank_en"], [("Fjord Bank", "alerts@fjordbank.example")], 0),
    (1.5, "promotions", 1, 1, 0, ["promo_pl"], [("Kiosk24 Promocje", "promo@kiosk24.example")], 0),
    (1.5, "promotions", 1, 1, 0, ["promo_en"], [("Bramble & Co", "news@bramble.example")], 0),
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
    (4.0, "primary", 0, 0, .15, ["personal_pl", "personal_en"], PEOPLE, 2),
    # the long tail: ~400 invented senders with a few messages each
    (1.5, "updates", 0, 1, .2, ["receipt_en", "receipt_pl"], (15, "orders"), 0),
    (2.5, "updates", 0, 1, .2, ["ferry", "hotel"], (15, "booking"), 1),
    (1.0, "updates", 0, 1, .05, ["bank_pl", "bank_en"], (5, "alerts"), 0),
    (1.0, "promotions", 1, 1, 0, ["promo_pl", "promo_en"], (20, "promo"), 0),
    (1.0, "promotions", 1, 1, 0, ["newsletter"], (15, "newsletter"), 0),
    (8.5, "promotions", 1, .3, 0, ["digest"], (110, "news"), 0),
    (3.0, "updates", 1, 1, 0, ["digest"], (30, "info"), 0),
    (10.0, "updates", 0, 1, .05, ["notify"], (80, "no-reply"), 0),
    (1.0, "forums", 1, 0, 0, ["forum"], (10, "list"), 1),
    (1.5, "social", 1, 1, 0, ["social_list"], (8, "notify"), 0),
    (8.7, "updates", 0, 0, .35, ["human_en", "human_pl"], (170, None), 0),
    (1.8, "primary", 0, 0, .25, ["personal_pl", "personal_en"], (60, None), 1),
]

# family → (subjects, body); filled from values(). Each body leads with the words that
# make export.classify see its kind — the padding after it is deliberately kind-free.
FAMILIES = {
    "receipt_en": (["Your order {order} — receipt", "Order confirmation {order}", "Receipt for order {order}"],
                   "Thank you for your order {order}.\nTotal: {amount} EUR, of which VAT 25%: {vat} EUR.\n"
                   "Tracking number: {track}\nExpected delivery: {date}."),
    "receipt_pl": (["Potwierdzenie zamówienia {order}", "Paragon do zamówienia {order}",
                    "Twoje zamówienie {order} zostało wysłane"],
                   "Dziękujemy za zamówienie {order}.\nDo zapłaty: {amount} zł, w tym VAT 23%: {vat} zł.\n"
                   "Numer przesyłki: {track}\nParagon w załączniku, historia w zakładce Zamówienia."),
    "invoice": (["Faktura VAT nr FV/{n}/{yy}", "Nowa faktura do zamówienia {order}", "Invoice FV/{n}/{yy} — faktury za {month}"],
                "W załączniku przesyłamy fakturę nr FV/{n}/{yy} do zamówienia {order}.\nNetto: {net} zł\n"
                "VAT 23%: {vat} zł\nRazem: {amount} zł\nTermin płatności: {date}.\nInvoice attached as PDF."),
    "ferry": (["Booking confirmation {ref}: {route}", "Your ticket for {date}", "Rezerwacja potwierdzona: {route}"],
              "Booking reference: {ref}\nRoute: {route}, departure {date} at {time}.\nTotal paid: {amount} EUR.\n"
              "Check-in closes 45 minutes before departure. Potwierdzenie rezerwacji w załączniku."),
    "hotel": (["Potwierdzenie rezerwacji — {hotel}", "Booking confirmation: {hotel}, {date}", "Rezerwacja nr {ref}"],
              "Rezerwacja nr {ref}: {hotel}, {city}, przyjazd {date}, noce: {nights}.\nCena: {amount} zł, "
              "płatność na miejscu.\nCheck-in from 15:00. Booking confirmation number {ref}."),
    "bank_pl": (["Potwierdzenie przelewu", "Przelew przychodzący: {amount} zł", "Saldo po operacji"],
                "Przelew na kwotę {amount} zł z rachunku {iban} został zrealizowany.\nSaldo dostępne: {bal} zł.\n"
                "{org} — bankowość internetowa, wiadomość automatyczna."),
    "bank_en": (["Transfer confirmation", "Balance update: {bal} EUR", "Incoming transfer {amount} EUR"],
                "A transfer of {amount} EUR from account {iban} has been completed.\nAvailable balance: {bal} EUR.\n"
                "{org} online banking — this message was sent automatically."),
    "promo_pl": (["-{pct}% na wszystko do niedzieli", "Promocja tygodnia: {product}", "Kod rabatowy dla Ciebie"],
                 "Tylko do niedzieli rabat {pct}% na {product}.\nKod: SAVE{pct}\n"
                 "Nie chcesz takich wiadomości? Wypisz się: {unsub}"),
    "promo_en": (["Sale: {pct}% off {product}", "Last call: {pct}% off", "New in: {product}, now on sale"],
                 "Our sale is on: {pct}% off {product} until Sunday.\nUse code SAVE{pct} at checkout.\n"
                 "Unsubscribe: {unsub}"),
    "newsletter": (["{org} #{n}: {topic}", "Newsletter #{n}: {topic}"],
                   "In this issue of the newsletter: {topic}.\nAlso: a webinar on {topic2}, {date}.\n"
                   "Unsubscribe / wypisz się: {unsub}"),
    "digest": (["{topic}", "Today: {topic}", "Na dziś: {topic}", "Webinar: {topic2}, {date}"],
               "Good morning. Today: {topic}.\nAlso worth reading: {topic2}.\n"
               "To stop receiving these, unsubscribe here (wypisz się): {unsub}"),
    "forum": (["[{tag}] {ftopic}"],
              "Hi all,\n{ftopic} — {fq}\n\n--\n{tag} mailing list · unsubscribe: {unsub}"),
    "social_note": (["{name} wants to connect", "You have {k} new notifications", "Nowe powiadomienie od {name}"],
                    "{name} and {n} others interacted with your posts. See the notification on {org}.\n"
                    "Turn these emails off: {unsub}"),
    "social_list": (["{name} posted a new photo", "{name} commented: \"{short}\"", "Sprawdź, co nowego u {name}"],
                    "{name} shared something new: \"{short}\"\nManage email settings: {unsub}"),
    "notify": (["Security alert: {event}", "Verify your email address", "Przypomnienie: {event}",
                "Kod weryfikacyjny: {code}", "Reminder: {event} on {date}"],
               "This is an automatic notification from {org}: {event}, {date}.\n"
               "Verification code: {code}. If this wasn't you, change your password."),
    "campus": (["Exam schedule: {course}", "Deadline: exam registration closes {date2}",
                "Egzamin z {course}: sala i godzina", "Zmiana sali: wykład {course}"],
               "Dear students,\nthe exam in {course} takes place on {date} at {time}, room U{n}. "
               "Egzamin pisemny, 3 godziny.\nRegistration deadline: {date2}.\n\nCampus Office, Faculty of Engineering"),
    "lecturer": (["Slides for wykład {k}: {course}", "Deadline for assignment {k}", "Meeting about your project?"],
                 "Hi,\nthe slides for wykład {k} in {course} are up. The deadline for assignment {k} is {date}.\n"
                 "Could you send me a short status before our meeting?\n\nThiago, Faculty of Engineering"),
    "group": (["Spotkanie projektowe w {day}", "Meeting notes {date}", "Deadline: report draft {date}"],
              "Hej wszystkim,\nspotkanie w {day} o {time}, sala U{n} w budynku uczelni.\nAgenda: {topic}. "
              "Deadline for the draft is {date}.\n\nProject Group"),
    "personal_pl": (["Hej!", "Pytanko", "Masz chwilę?", "Weekend", "Zdjęcia z wyjazdu"],
                    "Cześć!\n{qpl}\nDaj znać :)\n{first}"),
    "personal_en": (["Quick question", "Hey", "Saturday?", "Photos from the trip"],
                    "Hi!\n{qen}\nLet me know.\n{first}"),
    "human_en": (["Regarding {thing}", "Following up on {thing}", "Question about {thing}"],
                 "Hello,\nI'm writing about {thing}. {qen}\n\nBest regards,\n{org}"),
    "human_pl": (["W sprawie: {rzecz}", "Pytanie: {rzecz}"],
                 "Dzień dobry,\npiszę w sprawie: {rzecz}. {qpl}\n\nPozdrawiam,\n{org}"),
}
SHORT = {"personal_pl", "personal_en", "reply"}
SAME_SUBJECT = {"ferry", "hotel", "campus"}   # automated follow-ups keep the subject, no Re:

QPL = ["Masz czas w piątek wieczorem?", "Pożyczysz mi rower na weekend?", "Idziesz w sobotę na koncert?",
       "Możesz podesłać zdjęcia z wyjazdu?", "Kiedy wracasz do Polski?", "Spotkanie w czwartek nadal aktualne?"]
QEN = ["Are you free on Friday evening?", "Could you send me the photos from the trip?",
       "Do you still have my charger?", "Want to grab coffee this week?", "Is the meeting on Thursday still on?",
       "What time does your train arrive?"]
APL = ["jasne, pasuje mi.", "niestety nie dam rady, może w przyszłym tygodniu?", "tak, podeślę wieczorem."]
AEN = ["sure, works for me.", "can't make it this time, next week?", "yes, I'll send them tonight."]
TOPICS = ["a new bridge opens in the harbour", "nowy park w centrum miasta", "how to read a train map",
          "the best soup recipes of the autumn", "elections in the student council", "a quiet week in the city",
          "jak oszczędzać prąd zimą", "rowerem przez Fionię", "five books for long evenings",
          "small gardens on city balconies", "ciekawostki o kolei w Skandynawii", "why nobody reads the manual"]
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
EVENTS = ["password change", "new sign-in from Firefox", "subscription renewal", "zmiana hasła",
          "nowe logowanie", "odnowienie subskrypcji"]
THINGS = ["the flat on Vestergade", "the bike repair", "the football practice schedule",
          "the parcel left at the reception", "the choir rehearsal", "your dentist appointment"]
RZECZY = ["mieszkanie przy Vestergade", "naprawa roweru", "treningi w klubie", "paczka w recepcji",
          "próba chóru", "wizyta u dentysty"]
COURSES = ["Software Architecture", "Research Methods", "End-User Development", "Agile Methods", "Data Mining"]
HOTELS = [("Hotel Søvang", "Aarhus"), ("Strandhotel Nord", "Bergen"), ("Pensjonat Pod Lipą", "Kraków"),
          ("Hotel Bryggen", "Odense"), ("Dom Gościnny Mewa", "Gdańsk")]
ROUTES = ["Kiel – Oslo", "Gdynia – Karlskrona", "Hirtshals – Kristiansand", "Świnoujście – Ystad"]
PRODUCTS = ["winter jackets", "desk lamps", "headphones", "kubki i dzbanki", "zimowe kurtki", "plecaki"]
NAMES = ["Emil", "Sofie", "Kasia", "Mikkel", "Freja", "Bartek", "Ida", "Tomek"]
SHORTS = ["What a view!", "Gratulacje!", "See you there", "Świetne zdjęcie", "Happy birthday!"]
DAYS_PL = ["poniedziałek", "wtorek", "środę", "czwartek", "piątek"]
ORG_A = ["Nord", "Blue", "Green", "Oak", "River", "Stone", "Silver", "North", "Sun", "Pine", "Harbour",
         "Maple", "Iron", "Cloud", "Amber", "Birch", "Coral", "Delta", "Echo", "Frost"]
ORG_B = ["Market", "Labs", "Works", "Studio", "Supply", "Travel", "Media", "Club", "Shop", "Hub", "House",
         "Post", "Point", "Press", "Gear", "Bureau", "Garden"]
MAIL_DOMAINS = ["mailbox.example", "post.example", "inbox.example", "home.example"]
# Padding: neutral paragraphs that make the median body ~2.5 k characters. None of these
# may contain a word export.classify keys on, or every newsletter would become a receipt.
PAD = {"en": ["We have spent the last few weeks looking at how people actually use the service.",
              "Most of the feedback we received was about speed, so that is where we started.",
              "The new version is calmer and easier to read on a small screen.",
              "Thank you to everyone who took the time to write to us.",
              "Some of the older pages will be moved over the coming months.",
              "If something looks wrong after the change, reply and tell us what you see.",
              "A short summary is at the top, the details follow below.",
              "There is more to say about this, and we will come back to it next time."],
       "pl": ["W ostatnich tygodniach sprawdzaliśmy, jak naprawdę korzystacie z serwisu.",
              "Najwięcej uwag dotyczyło szybkości, więc od tego zaczęliśmy.",
              "Nowa wersja jest spokojniejsza i łatwiej ją czytać na telefonie.",
              "Dziękujemy wszystkim, którzy poświęcili czas, żeby do nas napisać.",
              "Część starszych stron przeniesiemy w ciągu najbliższych miesięcy.",
              "Jeśli po zmianie coś wygląda źle, odpisz i opisz, co widzisz.",
              "Krótkie podsumowanie jest na górze, szczegóły poniżej.",
              "Wrócimy do tego tematu następnym razem."]}
FOLD = str.maketrans("ąćęłńóśźżø", "acelnoszzo")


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
                who = (f"{f} {l}", f"{f}.{l}".lower().translate(FOLD) + "@" + r.choice(MAIL_DOMAINS))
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
            "day": r.choice(DAYS_PL), "nights": r.randint(1, 5), "code": str(r.randint(100000, 999999)),
            "iban": f"PL** **** **** **** **** **** {r.randint(1000, 9999)}", "hotel": hotel, "city": city,
            "route": r.choice(ROUTES), "product": r.choice(PRODUCTS), "course": r.choice(COURSES),
            "topic": r.choice(TOPICS), "topic2": r.choice(TOPICS), "event": r.choice(EVENTS),
            "thing": r.choice(THINGS), "rzecz": r.choice(RZECZY), "qpl": r.choice(QPL), "qen": r.choice(QEN),
            "name": r.choice(NAMES), "short": r.choice(SHORTS), "fq": r.choice(FQ),
            "ftopic": r.choice(FORUM.get(sender[1], FORUM[None])),
            "tag": TAGS.get(sender[1], sender[0].split()[0]), "org": sender[0], "first": sender[0].split()[0],
            "unsub": f"https://{sender[1].partition('@')[2]}/unsubscribe?u={r.randint(10 ** 5, 10 ** 6)}"}


def body_of(r, core, short):
    """The template's text, then neutral paragraphs up to a log-normal length (median ~2.5 k)."""
    target = r.lognormvariate(5.3, .5) if short else min(32_000, r.lognormvariate(7.95, 1.3))
    pool = PAD["pl" if re.search("[ąćęłńśźż]", core) else "en"]
    paras = [core]
    while sum(map(len, paras)) < target:
        paras.append(" ".join(r.sample(pool, r.randint(2, 4))))
    return "\n\n".join(paras)


def build(path, seed=7, n=3900):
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
            subject = r.choice(subjects).format_map(values(r, t0, sender))
            for i, when in enumerate(t - shift for t in times):
                mine = mode == 2 and i % 2 == 1
                v = values(r, when, sender)
                if mine:
                    text = f"{'Cześć' if fam.endswith('_pl') else 'Hi'} {v['first']},\n" \
                           f"{r.choice(APL if fam.endswith('_pl') else AEN)}\n\nMe"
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
    if r.random() < (.85 if tab == "primary" or fam in ("bank_pl", "bank_en", "invoice", "ferry", "hotel") else .12):
        labels.append("\\Important")
    starred = not mine and r.random() < .003
    labels += ["\\Starred"] * starred
    if not mine:
        labels.append("CATEGORY_" + ("PERSONAL" if tab == "primary" else tab.upper()))
    labels += (["Faktury"] * (fam == "invoice" and r.random() < .6) + ["Uczelnia"] * (fam in ("campus", "lecturer"))
               + ["Projekt"] * (fam == "group"))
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
    db.commit()
    db.close()
    day = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%d")
    return {"messages": len(msgs), "threads": len(thrids), "senders": len({m["from_email"] for m in msgs}),
            "from": day(msgs[0]["received_ms"]) if msgs else "", "to": day(msgs[-1]["received_ms"]) if msgs else ""}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="demo.db")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--messages", type=int, default=3900)
    args = ap.parse_args()
    s = build(args.out, args.seed, args.messages)
    print(f"{args.out}: {s['messages']} synthetic messages, {s['threads']} threads, {s['senders']} senders "
          f"(seed {args.seed})")
    print(f"{s['from']} → {s['to']}, every address ends in .example — ./serve.py --db {args.out}")


if __name__ == "__main__":
    main()
