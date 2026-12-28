// mail-E — mirrors Gmail's search-options / "Create filter" dialog into the side panel.
//
// Built from a probe of the real DOM (probe-gmail.js, Gmail pl-PL, 2026-09-24), not from
// memory. What Gmail renders:
//   criteria screen  div.ZF-Av > div.SK.ZF-zT > div.ZZ, rows div.w-Nw.boo each holding one
//                    input.ZH.nr whose third class names the field — aQa from, aQf to,
//                    aQd subject, aQb has the words, aP9 doesn't have — one
//                    input[type=checkbox].bs1 for "has attachment", and a size row of three
//                    controls (operator listbox, value input, unit listbox) named by their
//                    aria-labels, then two search-only rows: a date row — a listbox
//                    aria-label "Zakres dat" / "Date within" whose text is the span ("1 dzień",
//                    "1 week") and an input.nr aria-label "Data" / "Date" typed free-form —
//                    and a "search in" row — span.aQc "Wyszukaj w" / "Search" beside a
//                    listbox whose text is the mailbox ("Wszystkie", "Odebrane", a label name;
//                    its aria-label is that same text, so it cannot name the row). Gmail drops
//                    both when "Create filter" is clicked; they are read anyway so the panel
//                    can count the search and say what the filter loses.
//   theme            the colours the panel paints itself with are Gmail's own, read where the
//                    mail list is drawn: the first opaque background under the middle of
//                    [role="main"] (the list's paper — an image theme's list panel is
//                    translucent white or black, which counts), the list's text colour and
//                    font, and the Compose button ([gh="cm"], a stable attribute) for the
//                    accent's hue. Sent with every snapshot, so a theme change in Gmail's
//                    settings reaches the panel within the observer's beat.
//   "Create filter"  sets location.hash to #create-filter/from=…&to=…&subject=…&has=…&hasnot=…
//                    &hasAtt=true&size=5&sizeoperator=s_sl&sizeunit=s_smb and swaps the rows
//                    for the actions screen (s_sl larger / s_ss smaller; s_sb/s_skb/s_smb).
//   actions screen   input[type=checkbox].btj inside div.btl.lY — skip inbox, mark read,
//                    star, apply label (+ a role=listbox with the label), forward, delete,
//                    never spam, always/never important, categorise (+ listbox), and
//                    "also apply to N matching conversations" = mail-E's `retroactive`.
// Element ids (":1cv") are per session and never used. Labels are localised; classes are
// not, so a field is named by class first, by its <label> text (PL/EN) second, and by row
// order as the last resort. Nothing here writes to Gmail.

(() => {
  if (!globalThis.chrome || !chrome.runtime || !chrome.runtime.id) return; // not an extension

  // Diagnostics readable from any DevTools context (content scripts live in an isolated
  // world, so a page-side probe cannot see our globals — but it can see attributes):
  //   data-mail-e       → the script is injected at all
  //   data-mail-e-last  → the last snapshot it sent (open, screen, the fields as typed)
  const root = document.documentElement;
  root.setAttribute('data-mail-e', 'content.js loaded');

  const FIELD_BY_CLASS = { aQa: 'from', aQf: 'to', aQd: 'subject', aQb: 'hasWords', aP9: 'doesntHave' };
  const FIELD_BY_LABEL = [
    ['from', /^(from|od)\b/i],
    ['to', /^(to|do)\b/i],
    ['subject', /^(subject|temat)/i],
    ['hasWords', /^(has the words|zawiera s)/i],
    ['doesntHave', /^(doesn.t have|nie zawiera)/i],
    ['hasAttachment', /^(has attachment|zawiera za)/i],
  ];
  const TEXT_ORDER = ['from', 'to', 'subject', 'hasWords', 'doesntHave'];
  const ACTION_BY_LABEL = [
    ['archive', /skip the inbox|pomi/i],
    ['markRead', /mark as read|jako przeczytane/i],
    ['star', /star it|gwiazdk/i],
    ['label', /apply the label|zastosuj etykiet/i],
    ['forward', /forward it|przeka/i],
    ['trash', /delete it|^usu/i],
    ['neverSpam', /never send it to spam|nigdy nie wysy/i],
    ['important', /always mark it as important|zawsze oznaczaj/i],
    ['notImportant', /never mark it as important|nigdy nie oznaczaj/i],
    ['category', /categori[sz]e as|przypisz kategori/i],
    ['retroactive', /also apply filter|zastosuj filtr tak/i],
  ];
  // Keys as Gmail writes them into #create-filter/… (probed 2026-09-24: from, to, subject);
  // the rest follow Gmail's search operators, `subj` kept in case an older build used it.
  const HASH_KEYS = { from: 'from', to: 'to', subject: 'subject', subj: 'subject', has: 'hasWords',
                      haswords: 'hasWords', hasnot: 'doesntHave', hasatt: 'hasAttachment' };
  // Gmail's size codes. s_sl is the dialog's default and its default option is "większy niż",
  // so s_sl is *larger*; the units are binary (probe 2026-09-24).
  const SIZE_OPS = { s_sl: 'larger', s_ss: 'smaller' };
  const SIZE_UNITS = { s_sb: 1, s_skb: 1024, s_smb: 1048576 };
  // "Search in" listbox text → the server's searchIn code; anything else is a label name.
  // The "categorise as" listbox names the same tabs, so it maps through here too — its
  // code must be rules.actions_of's (`category:promotions`), or equal tabs read as a clash.
  const SEARCH_IN = {
    'wszystkie': 'all', 'odebrane': 'inbox', 'oznaczone gwiazdką': 'starred', 'wysłane': 'sent',
    'wersje robocze': 'drafts', 'czaty': 'chats', 'spam': 'spam', 'kosz': 'trash',
    'poczta, spam i kosz': 'anywhere', 'przeczytane': 'read', 'nieprzeczytane': 'unread',
    'społeczności': 'social', 'oferty': 'promotions', 'powiadomienia': 'updates', 'fora': 'forums',
    'all mail': 'all', 'inbox': 'inbox', 'starred': 'starred', 'sent mail': 'sent', 'drafts': 'drafts',
    'chats': 'chats', 'trash': 'trash', 'mail & spam & trash': 'anywhere', 'read mail': 'read',
    'unread mail': 'unread', 'social': 'social', 'promotions': 'promotions', 'updates': 'updates',
    'forums': 'forums', 'główne': 'primary', 'primary': 'primary',
  };

  const visible = (el) => !!el && (el.offsetParent !== null || el.getClientRects().length > 0);
  const text = (el) => (el ? el.textContent || '' : '').replace(/\s+/g, ' ').trim();

  function labelOf(el) {
    if (el.labels && el.labels[0]) return text(el.labels[0]);
    const by = el.getAttribute('aria-labelledby');
    if (by) return text(document.getElementById(by));
    const row = el.closest('.w-Nw, .lZ, tr');
    return text(row && row.querySelector('label'));
  }

  function fieldOf(input) {
    for (const cls of input.classList) if (FIELD_BY_CLASS[cls]) return FIELD_BY_CLASS[cls];
    const label = labelOf(input);
    for (const [field, rx] of FIELD_BY_LABEL) if (rx.test(label)) return field;
    return null;
  }

  /** The dialog's root when it is on screen, else null. */
  function findDialog() {
    const outer = [...document.querySelectorAll('.ZF-Av')].find(visible);
    if (outer) return outer;
    const any = [...document.querySelectorAll('input.nr, input.btj')].find(visible);
    return any ? any.closest('.ZZ') || any.parentElement : null;
  }

  /**
   * Gmail's size row as one criterion — {op, bytes} — or null when the box is empty.
   * The value input is named ("Wartość rozmiaru" / "Size value"); the two listboxes beside
   * it in the same row are the operator and the unit, the unit being the one whose label
   * says so and the operator the other one. A listbox's chosen option is its own text.
   */
  function readSize(root) {
    const named = (el, rx) => rx.test(el.getAttribute('aria-label') || '');
    const input = [...root.querySelectorAll('input')].filter(visible)
      .find((el) => named(el, /rozmiar|size/i) && named(el, /warto|value/i));
    if (!input) return null;
    const n = Number((input.value || '').replace(/\D/g, ''));
    if (!n) return null;
    const row = input.closest('.w-Nw') || input.parentElement.parentElement;
    const boxes = [...row.querySelectorAll('[role="listbox"], select')];
    const unitBox = boxes.find((el) => named(el, /jednostk|unit/i));
    const opBox = boxes.find((el) => el !== unitBox);
    const unit = /mb/i.test(text(unitBox)) ? 1048576 : /kb/i.test(text(unitBox)) ? 1024 : 1;
    return { op: /mniejszy|less|smaller/i.test(text(opBox)) ? 'smaller' : 'larger', bytes: n * unit };
  }

  /** "2 tygodnie" / "1 month" → {days: 14} / {months: 1}. Gmail counts days and weeks in
   *  days but months and years on the calendar ("1 month of 2026/09/15" is after:2026/8/15
   *  before:2026/10/16), so the two are kept apart. Week before day: "tydzień" ends in "dzień". */
  function spanOf(label) {
    const n = parseInt(label, 10);
    if (!(n > 0)) return null;
    if (/tydz|tygod|week/i.test(label)) return { days: n * 7 };
    if (/dzie|dni|day/i.test(label)) return { days: n };
    if (/miesi|month/i.test(label)) return { months: n };
    if (/rok|lat|year/i.test(label)) return { months: n * 12 };
    return null;
  }

  // English then Polish month names by their first three letters; index % 12 is the month.
  const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
    'sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];

  /** The date box as YYYY-MM-DD, or null unless it is a real calendar date. */
  function isoDate(raw) {
    let m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(raw);   // Gmail's own box: 2025/11/06
    let y, mo, d;
    if (m) [, y, mo, d] = m;
    else if ((m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(raw))) [, d, mo, y] = m;
    else if ((m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(raw))) {
      // ponytail: locale guess from <html lang> — day-first for pl and en-GB, US order
      // otherwise; read Gmail's own date format setting if a user's mismatches.
      const dayFirst = /^(pl|en-gb)/i.test(document.documentElement.lang || '');
      [, d, mo, y] = dayFirst ? m : [m[0], m[2], m[1], m[3]];
    } else if ((m = /^(?:(\d{1,2})\.?\s+)?(\p{L}+)\.?,?\s+(?:(\d{1,2}),?\s+)?(\d{4})$/u.exec(raw))) {
      // Gmail's calendar writes the month out: "October 31, 2026", "31 października 2026"
      const month = MONTHS.indexOf(m[2].slice(0, 3).toLowerCase());
      if (month < 0 || !(m[1] || m[3])) return null;
      [d, mo, y] = [m[1] || m[3], month % 12 + 1, m[4]];
    } else return null;
    const t = new Date(Date.UTC(+y, +mo - 1, +d));
    if (t.getUTCFullYear() !== +y || t.getUTCMonth() !== +mo - 1 || t.getUTCDate() !== +d) return null; // 31.02
    return t.toISOString().slice(0, 10);
  }

  /** Date within: {days, date} only when both the listbox and the date box read. */
  function readDate(root) {
    const named = (el, rx) => rx.test(el.getAttribute('aria-label') || '');
    const box = [...root.querySelectorAll('[role="listbox"], select')].find((el) => named(el, /zakres dat|date within/i));
    const input = [...root.querySelectorAll('input')].filter(visible).find((el) => named(el, /^data$|^date$/i));
    const span = box && spanOf(text(box));
    const date = input && isoDate((input.value || '').trim());
    return span && date ? { ...span, date } : null;
  }

  /** The "search in" row's code, or null for All Mail (not a criterion). */
  function readSearchIn(root) {
    const row = [...root.querySelectorAll('.w-Nw')].filter(visible)
      .find((r) => /^(wyszukaj w|search)\b/i.test(text(r.querySelector('.aQc, label'))));
    const box = row && row.querySelector('[role="listbox"], select');
    const label = text(box);
    if (!label) return null;
    const code = SEARCH_IN[label.toLowerCase()] || 'label:' + label;
    return code === 'all' ? null : code;
  }

  function readCriteria(root) {
    const match = {};
    const texts = [...root.querySelectorAll('input[type="text"]')].filter(visible);
    const unnamed = [];
    for (const input of texts) {
      const field = fieldOf(input);
      if (field && field !== 'hasAttachment') match[field] = input.value;
      else if (!input.getAttribute('aria-label')) unnamed.push(input); // size/date inputs carry aria-labels
    }
    // last resort: five anonymous text inputs in Gmail's own order
    if (Object.keys(match).length === 0 && unnamed.length === TEXT_ORDER.length) {
      unnamed.forEach((input, i) => { match[TEXT_ORDER[i]] = input.value; });
    }
    const size = readSize(root);
    if (size) match.size = size; // an empty size box is not a criterion, so there is no key
    const date = readDate(root);  // "1 dzień" with an empty box is Gmail's default, not a criterion
    if (date) match.dateWithin = date;
    const searchIn = readSearchIn(root);
    if (searchIn) match.searchIn = searchIn;
    const box = [...root.querySelectorAll('input[type="checkbox"]')].filter(visible)
      .find((cb) => cb.classList.contains('bs1') || fieldOf(cb) === 'hasAttachment');
    if (box) match.hasAttachment = box.checked;
    return match;
  }

  function readActions(root) {
    const actions = {};
    for (const cb of [...root.querySelectorAll('input[type="checkbox"]')].filter(visible)) {
      const label = labelOf(cb);
      const hit = ACTION_BY_LABEL.find(([, rx]) => rx.test(label));
      if (!hit) continue;
      const [name] = hit;
      if (name === 'retroactive') {
        const n = /(\d[\d\s ]*)/.exec(label);
        actions.retroactive = { checked: cb.checked, count: n ? Number(n[1].replace(/\D/g, '')) : null };
        continue;
      }
      if (!cb.checked) continue;
      if (name === 'label' || name === 'category' || name === 'forward') {
        const row = cb.closest('.lZ') || cb.parentElement;
        const t = text(row && row.querySelector('[role="listbox"], select'));
        actions[name] = (name === 'category' && SEARCH_IN[t.toLowerCase()]) || t || true;
      } else {
        actions[name] = true;
      }
    }
    return actions;
  }

  /** #create-filter/from=…&has=… — what Gmail itself committed when "Create filter" was clicked. */
  function parseHash() {
    const h = location.hash;
    if (!h.startsWith('#create-filter/')) return null;
    const match = {};
    const params = new URLSearchParams(h.slice('#create-filter/'.length));
    for (const [k, v] of params) {
      const field = HASH_KEYS[k.toLowerCase()];
      if (!field) continue;
      match[field] = field === 'hasAttachment' ? v === 'true' : v;
    }
    // sizeoperator/sizeunit are always in the hash, defaults and all — only a size means one.
    const n = Number(params.get('size'));   // '5.5' must not become 55
    if (n) {
      match.size = { op: SIZE_OPS[params.get('sizeoperator')] || 'larger',
                     bytes: n * (SIZE_UNITS[params.get('sizeunit')] || 1) };
    }
    return match;
  }

  // Gmail's actions screen hides the criteria rows, so they cannot be read there any more.
  let lastCriteria = null;

  /**
   * Gmail's surfaces — computed colours, not pixels (see the header). A grid of points over
   * the mail list ([role="main"], else the viewport); at each, the topmost element with an
   * opaque background among *everything* painted there (elementsFromPoint, so a theme layer
   * behind the list counts, ancestor or not). The most common such colour is the paper, as
   * a screenshot would show it, and that painter's corner radius is the card's. The same
   * grid over the viewport *outside* the list gives the page behind the cards. The ink is
   * the most common text colour on top of those points; Gmail colours its text on the
   * leaves, so a container can carry the light theme's ink under a dark paper — the panel
   * checks it reads and derives its own when it does not. Two more surfaces by their role:
   * the search box (the first opaque background above the search field) and the Compose
   * button ([gh="cm"]) — background, text and radius each.
   */
  function readTheme() {
    const colour = (s) => {
      const m = /rgba?\(([^)]+)\)/.exec(s || '');
      if (!m) return null;
      const p = m[1].split(/[\s,/]+/).map(Number);
      return p.length > 3 && p[3] < 0.5 ? null : `rgb(${p[0]}, ${p[1]}, ${p[2]})`; // transparent: no colour
    };
    const px = (v) => (/^\d+(\.\d+)?px$/.test(v || '') ? v : null);
    const main = document.querySelector('[role="main"]');
    const list = main ? main.getBoundingClientRect() : { left: 0, top: 0, right: innerWidth, bottom: innerHeight, width: innerWidth, height: innerHeight };
    const papers = {}, pages = {}, inks = {}, radii = {};
    let font = '';
    const probe = (x, y, tally) => {
      const stack = document.elementsFromPoint(x, y);
      if (!stack.length) return;                            // off screen
      const cs = getComputedStyle(stack[0]);
      const ink = colour(cs.color);
      if (ink) inks[ink] = (inks[ink] || 0) + 1;
      font = font || cs.fontFamily;
      for (const el of stack) {
        const bg = colour(getComputedStyle(el).backgroundColor);
        if (bg) {
          tally[bg] = (tally[bg] || 0) + 1;
          radii[bg] = radii[bg] || px(getComputedStyle(el).borderTopLeftRadius);
          break;
        }
      }
    };
    for (let i = 0; i < 5; i++) for (let j = 0; j < 6; j++) {
      probe(list.left + list.width * (i + 0.5) / 5, list.top + Math.min(list.height, 700) * (j + 0.5) / 6, papers);
    }
    if (main) for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) {
      const x = innerWidth * (i + 0.5) / 6, y = innerHeight * (j + 0.5) / 6;
      if (x < list.left || x > list.right || y < list.top || y > list.bottom) probe(x, y, pages);
    }
    const most = (tally) => Object.keys(tally).sort((x, y) => tally[y] - tally[x])[0] || '';
    if (!Object.keys(papers).length) return null;
    const paper = most(papers);
    const surface = (el) => {                               // an element's own colours, or the first painted above it
      for (; el; el = el.parentElement) {
        const cs = getComputedStyle(el), bg = colour(cs.backgroundColor);
        if (bg) return { bg, ink: colour(cs.color) || '', radius: px(cs.borderTopLeftRadius) };
      }
      return null;
    };
    const compose = surface(document.querySelector('[gh="cm"]'));
    // from the field's parent: a native <input> paints its own white, the pill is above it
    const field = document.querySelector('form[role="search"] input, [role="search"] input');
    const search = surface(field && field.parentElement);
    return { paper, ink: most(inks), font, radius: radii[paper] || null, page: most(pages) || null,
             accent: compose ? compose.bg : '', accentInk: compose ? compose.ink : '', accentRadius: compose ? compose.radius : null,
             search: search ? search.bg : null, searchRadius: search ? search.radius : null };
  }

  function snapshot() {
    const root = findDialog();
    if (!root) { lastCriteria = null; return { type: 'mailE:gmail', open: false, created: Date.now() - createClick < 3000, theme: readTheme() }; }
    const onActions = [...root.querySelectorAll('input.btj')].some(visible);
    const fromHash = parseHash();
    const read = onActions ? null : readCriteria(root);
    // Kept for the actions screen, which is a filter: Gmail drops Date and Search there.
    if (read && Object.keys(read).length) { const { dateWithin, searchIn, ...kept } = read; lastCriteria = kept; }
    // On the actions screen Gmail's own #create-filter hash is the truth. Without it — the
    // Settings → Filters route, or a changed hash format — carry the criteria screen we came
    // from, never the empty read: "no criteria" is a filter over the whole mailbox, and
    // mirroring that as the user's filter is the one lie this must not tell. An empty match
    // on the actions screen therefore means "lost", and the panel says so instead of counting.
    return {
      type: 'mailE:gmail',
      open: true,
      screen: onActions ? 'actions' : 'criteria',
      match: onActions ? fromHash || lastCriteria || {} : read,
      actions: onActions ? readActions(root) : null,
      source: onActions && fromHash ? 'hash' : 'dom',
      lang: document.documentElement.lang || '',
      theme: readTheme(),
    };
  }

  let last = '';
  let timer = 0;
  function emit(force) {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const snap = snapshot();
      const key = JSON.stringify(snap);
      if (!force && key === last) return;
      last = key;
      root.setAttribute('data-mail-e-last', key);
      try {
        chrome.runtime.sendMessage(snap).catch(() => {}); // no panel open → no receiver, fine
      } catch (e) { /* extension reloaded underneath us */ }
    }, 80);
  }

  // "Create filter" pressed on the actions screen: remembered, so the "dialog gone" snapshot
  // that follows can say the filter was created rather than cancelled. Gmail itself only
  // flashes a toast, which is easy to miss.
  let createClick = 0;
  document.addEventListener('click', (e) => {
    const btn = e.target && e.target.closest && e.target.closest('[role="button"], button');
    const root = btn && findDialog();
    if (root && [...root.querySelectorAll('input.btj')].some(visible) && /create filter|utwórz filtr/i.test(btn.textContent || '')) createClick = Date.now();
  }, true);
  document.addEventListener('input', emit, true);
  document.addEventListener('change', emit, true);
  document.addEventListener('click', emit, true);
  window.addEventListener('hashchange', emit);

  // Gmail mutates the DOM constantly; observe only to notice the dialog appearing or going
  // away, so the callback does nothing but schedule a (deduplicated) snapshot.
  let pending = false;
  new MutationObserver(() => {
    if (pending) return;
    pending = true;
    setTimeout(() => { pending = false; emit(); }, 250);
  }).observe(document.body, { childList: true, subtree: true });
  setInterval(emit, 1500); // safety net for visibility toggles the observer cannot see

  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (msg && msg.type === 'mailE:request') { reply(snapshot()); return false; }
    return false;
  });

  emit(true);
})();
