// Paste into Chrome DevTools (F12 → Console) on Gmail with the search-options /
// "Create filter" dialog OPEN. Dumps every visible form field and filter-related
// button with its attributes, label and ancestor chain, plus the URL hash — the
// facts the content script is built on. The output is copied to the clipboard.
(() => {
  const attrs = (el) => ({
    tag: el.tagName.toLowerCase(), type: el.type || null, name: el.name || null, id: el.id || null,
    role: el.getAttribute('role'), aria: el.getAttribute('aria-label'), checked: el.getAttribute('aria-checked'),
    ph: el.placeholder || null, value: String(el.value || '').slice(0, 40),
    cls: String(el.className || '').split(/\s+/).slice(0, 3).join(' '),
  });
  const labelOf = (el) => {
    const l = el.labels && el.labels[0]; if (l) return l.textContent.trim().slice(0, 40);
    const by = el.getAttribute('aria-labelledby'); if (by) return (document.getElementById(by)?.textContent || '').trim().slice(0, 40);
    const tr = el.closest('tr'); if (tr) return (tr.querySelector('td, th')?.textContent || '').trim().slice(0, 40);
    return null;
  };
  const chain = (el, max = 14) => {
    const c = []; let n = el.parentElement, i = 0;
    while (n && n !== document.body && i++ < max) {
      c.push([n.tagName.toLowerCase(), n.getAttribute('role'), n.id || null, n.getAttribute('aria-label'),
        String(n.className || '').split(/\s+/).slice(0, 2).join(' ')].filter(Boolean).join('|'));
      n = n.parentElement;
    }
    return c;
  };
  const visible = (el) => el.type !== 'hidden' && (el.offsetWidth || el.offsetHeight);
  const vis = (el) => !!el && (el.offsetParent !== null || el.getClientRects().length > 0);
  const out = {
    hash: location.hash, lang: document.documentElement.lang,
    // what mail-E's content script left behind, if it is injected at all
    mailE: { injected: document.documentElement.getAttribute('data-mail-e'),
             last: document.documentElement.getAttribute('data-mail-e-last') },
    // what content.js looks for when deciding the dialog is open
    dialog: { 'ZF-Av': [...document.querySelectorAll('.ZF-Av')].map(vis),
              'input.nr visible': [...document.querySelectorAll('input.nr')].filter(vis).length,
              'input.btj visible': [...document.querySelectorAll('input.btj')].filter(vis).length },
    fields: [], buttons: [],
  };
  document.querySelectorAll('input, textarea, select, [role="checkbox"], [role="combobox"], [role="listbox"]')
    .forEach((el) => { if (visible(el)) out.fields.push({ ...attrs(el), label: labelOf(el), chain: chain(el) }); });
  document.querySelectorAll('button, [role="button"], input[type="submit"]').forEach((el) => {
    if (!visible(el)) return;
    const t = (el.textContent || el.value || el.getAttribute('aria-label') || '').trim();
    if (/filter|filtr|search|szukaj|create|utw|options|opcje/i.test(t)) out.buttons.push({ text: t.slice(0, 40), ...attrs(el), chain: chain(el, 5) });
  });
  const s = JSON.stringify(out, null, 1);
  console.log(s);
  try { copy(s); } catch (e) {}
  return `${out.fields.length} fields, ${out.buttons.length} buttons — copied to clipboard`;
})();
