// mail-E — what content.js's readTheme() would sample on this Gmail page. Paste into
// DevTools on mail.google.com; it prints colours and font names only, never mail. Send the
// output when the panel's theme comes out wrong: it shows the six points down the list, the
// opaque background found above each, the text colour at each, and the Compose button.
(() => {
  const main = document.querySelector('[role="main"]') || document.body;
  const r = main.getBoundingClientRect();
  const rows = [];
  for (const f of [0.1, 0.25, 0.4, 0.55, 0.7, 0.85]) {
    const y = r.top + Math.min(r.height, 600) * f;
    let el = document.elementFromPoint(r.left + r.width / 2, y);
    if (el && /^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(el.tagName)) el = el.parentElement;
    let paper = null, e = el;
    for (; e; e = e.parentElement) {
      const bg = getComputedStyle(e).backgroundColor;
      if (!/rgba\(.*,\s*0(\.[0-4]\d*)?\)$/.test(bg) && bg !== 'transparent') { paper = bg; break; }
    }
    rows.push({ y: Math.round(y), hit: el ? el.tagName + (el.className ? '.' + String(el.className).split(' ')[0] : '') : null,
                paperOn: e ? e.tagName + (e.className ? '.' + String(e.className).split(' ')[0] : '') : null,
                paper, ink: el ? getComputedStyle(el).color : null, font: el ? getComputedStyle(el).fontFamily.split(',')[0] : null });
  }
  const compose = document.querySelector('[gh="cm"]');
  console.table(rows);
  console.log('body', getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).color);
  console.log('compose', compose ? getComputedStyle(compose).backgroundColor + ' / ' + getComputedStyle(compose).color : 'not found');
  console.log('last snapshot theme', (() => { try { return JSON.parse(document.documentElement.dataset.mailELast).theme; } catch { return 'content.js not loaded'; } })());
})();
