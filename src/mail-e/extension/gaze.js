/**
 * mail-E — where the eyes go: webcam gaze over the panel's blocks, exported for cursorcam
 * (the cursorcam tool, a sibling repository), which lays it as a heatmap over a screen recording of the
 * session — Gmail, the panel, all of it. For the study's RQ3: "is the testing stage looked
 * at when nobody makes you?"
 *
 * WebGazer.js (Brown HCI, GPLv3; vendor/webgazer.js, the repository's one dependency,
 * vendored 2026-10-01 from unpkg.com/webgazer/dist/webgazer.js, with one line changed —
 * its "https or localhost" alert now asks window.isSecureContext, because an extension
 * page is one and the name test said no) turns the laptop camera
 * into a gaze point in this page's viewport coordinates, learning from clicks: the
 * calibration below is nine dots, five clicks each, and every later click keeps teaching
 * it. The camera needs a secure context — the side panel (chrome-extension://) is one,
 * http://127.0.0.1 is one, file:// is not. Everything runs in this page — frames never
 * leave it, nothing is recorded here; the face-mesh weights download once from tfhub.dev.
 * Accuracy is the webcam's, ~100–200 px at laptop distance: enough to tell which block of
 * the panel is being read, or that the eyes are left of it, in Gmail — not which word.
 * Head movement after calibration costs accuracy; recalibrate when it drifts.
 *
 * Screen coordinates, for cursorcam: every click carries both clientX and screenX, so
 * their difference is where this viewport sits on the screen — measured again on every
 * click (the window may move), and the calibration's 45 clicks measure it first. Each
 * sample is stored with the screen point of that moment.
 */

const GAZE = {
  on: false,
  calibrating: false,
  dwell: {},        // region → ms looked at
  log: [],          // {t, x, y, sx, sy, region} per prediction, newest last; capped
  since: 0,         // epoch ms the session started
  t0: 0,            // performance.now() at the session start — row times count from it
  lastAt: 0,        // the previous prediction's time, for the dwell delta
  dx: null,         // viewport → screen, from the last click; null until one happened
  dy: null,
}
const LOG_CAP = 200000 // ~2 hours at 30 Hz; after that the oldest go
const GAZE_HZ = 30     // WebGazer predicts per camera frame; cursorcam weighs a sample as 1/fps

/** The region under a gaze point: a block's title, or where outside the panel it fell. */
function gazeRegion(x, y) {
  if (x < 0) return 'left of the panel (Gmail)'
  if (x > innerWidth) return 'right of the panel'
  if (y < 0 || y > innerHeight) return 'above or below the panel'
  const el = document.elementFromPoint(x, y)
  const block = el && el.closest('.block, .summary, .mirror, .head, .calib')
  if (!block) return 'between blocks'
  if (block.classList.contains('calib')) return 'calibration'
  if (block.classList.contains('head')) return 'header'
  if (block.classList.contains('mirror')) return 'filter line'
  if (block.classList.contains('summary')) return 'count'
  const title = block.querySelector('.block-title')
  return title ? title.firstChild.textContent.trim().replace(/\s*·.*$/, '') : 'block'
}

function onGaze(data) {
  if (!data || GAZE.calibrating) return
  const now = performance.now()
  const dt = GAZE.lastAt ? Math.min(now - GAZE.lastAt, 500) : 0 // a stall is not a stare
  GAZE.lastAt = now
  const region = gazeRegion(data.x, data.y)
  GAZE.dwell[region] = (GAZE.dwell[region] || 0) + dt
  const sample = { t: Math.round(now), x: Math.round(data.x), y: Math.round(data.y), region }
  if (GAZE.dx !== null) { sample.sx = Math.round(data.x + GAZE.dx); sample.sy = Math.round(data.y + GAZE.dy) }
  GAZE.log.push(sample)
  if (GAZE.log.length > LOG_CAP) GAZE.log.splice(0, LOG_CAP / 10)
}

// where the viewport is on the screen, in CSS px of the screen = macOS points, which is
// what cursorcam logs the cursor in
document.addEventListener('click', (e) => { GAZE.dx = e.screenX - e.clientX; GAZE.dy = e.screenY - e.clientY }, true)

/** vendor/webgazer.js once, on demand — 1.9 MB nobody should parse to count mail. */
function loadWebgazer() {
  if (globalThis.webgazer) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = 'vendor/webgazer.js'
    s.onload = resolve
    s.onerror = () => reject(new Error('vendor/webgazer.js did not load'))
    document.head.append(s)
  })
}

/**
 * Nine dots over the panel, five clicks each: WebGazer learns from every click on the
 * page, so clicking the dot where the eyes are is the whole calibration. Resolves when
 * the last dot is done; a click on "skip" resolves at once with whatever was learnt.
 */
function calibrate() {
  return new Promise((resolve) => {
    const overlay = document.createElement('div')
    overlay.className = 'calib'
    const note = document.createElement('p')
    note.className = 'calib-note'
    const skip = document.createElement('button')
    skip.type = 'button'
    skip.className = 'unlink'
    skip.textContent = 'skip'
    note.append('Look at the dot and click it 5 times, nine dots in all. ', skip)
    overlay.append(note)
    const points = [0.1, 0.5, 0.9].flatMap((y) => [0.1, 0.5, 0.9].map((x) => [x, y]))
    let i = 0
    let clicks = 0
    const dot = document.createElement('button')
    dot.type = 'button'
    dot.className = 'dot'
    const place = () => {
      const [x, y] = points[i]
      dot.style.left = x * 100 + '%'
      dot.style.top = y * 100 + '%'
      dot.textContent = String(5 - clicks)
      dot.setAttribute('aria-label', 'calibration dot ' + (i + 1) + ' of 9, ' + (5 - clicks) + ' clicks left')
    }
    const done = () => { overlay.remove(); resolve() }
    dot.addEventListener('click', () => {
      clicks++
      if (clicks < 5) return place()
      clicks = 0
      i++
      if (i >= points.length) return done()
      place()
    })
    skip.addEventListener('click', done)
    overlay.append(dot)
    place()
    document.body.append(overlay)
    dot.focus()
  })
}

async function gazeStart() {
  if (GAZE.on) return
  if (!navigator.mediaDevices) {
    throw new Error('no camera here — this page is not a secure context; use the side panel or http://127.0.0.1, not file://')
  }
  // Chrome shows no permission prompts in a side panel (nor in a popup): the grant has to
  // come from a tab of the extension's own origin, once — camera.html — and then holds here.
  const perm = await navigator.permissions?.query({ name: 'camera' }).catch(() => null)
  const ext = globalThis.chrome
  if (perm && perm.state !== 'granted' && location.protocol === 'chrome-extension:' && ext?.tabs?.create) {
    ext.tabs.create({ url: ext.runtime.getURL('camera.html') })
    throw new Error(perm.state === 'denied'
      ? 'the camera is blocked for mail-E — allow it in the tab that just opened (site settings), then press gaze again'
      : 'the side panel cannot ask for the camera — allow it in the tab that just opened, then press gaze again')
  }
  await loadWebgazer()
  const wg = globalThis.webgazer
  wg.showVideoPreview(false).showPredictionPoints(false).showFaceOverlay(false).showFaceFeedbackBox(false)
  wg.saveDataAcrossSessions(true) // the regression learnt from clicks survives a reopen
  wg.setGazeListener(onGaze)
  await wg.begin() // the camera prompt; throws when refused
  GAZE.on = true
  GAZE.calibrating = true
  GAZE.since = Date.now()
  GAZE.t0 = performance.now()
  await calibrate()
  GAZE.calibrating = false
  GAZE.lastAt = 0
}

function gazeStop() {
  if (!GAZE.on) return
  try { globalThis.webgazer.end() } catch { /* already gone */ }
  GAZE.on = false
  GAZE.lastAt = 0
}

function gazeReset() {
  GAZE.dwell = {}
  GAZE.log = []
  GAZE.since = Date.now()
  GAZE.t0 = performance.now()
  GAZE.lastAt = 0
}

function gazeState() {
  return GAZE
}

/** Save `text` as a file the browser downloads. */
function saveAs(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const stamp = () => new Date(GAZE.since || Date.now()).toISOString().slice(0, 19).replace(/[T:]/g, '-')

/** The log as JSON Lines, one prediction per line, for the study's analysis scripts. */
function gazeDownload() {
  saveAs('mail-e-gaze-' + stamp() + '.jsonl', GAZE.log.map((e) => JSON.stringify(e)).join('\n') + '\n', 'application/x-ndjson')
}

/**
 * The log in cursorcam's own CSV shape — a JSON header, `t,x,y,down`, a JSON footer —
 * with screen points instead of the cursor and the wall clock (`t0_epoch`) for cursorcam
 * to shift it onto the recording's clock: `./cursorcam.py heatmap NAME --log this.csv`.
 * Samples from before the first click have no screen point and are left out.
 */
function gazeExportCursorcam() {
  const rows = GAZE.log.filter((e) => e.sx !== undefined)
  const head = { cursorcam: 1, source: 'gaze', fps: GAZE_HZ, coords: 'global',
                 t0_epoch: GAZE.since / 1000, screen_points: [screen.width, screen.height],
                 panel: { w: innerWidth, h: innerHeight, dx: GAZE.dx, dy: GAZE.dy } }
  const lines = [JSON.stringify(head), 't,x,y,down',
    ...rows.map((e) => ((e.t - GAZE.t0) / 1000).toFixed(4) + ',' + e.sx + ',' + e.sy + ',0'),
    JSON.stringify({ t_end: Number(((performance.now() - GAZE.t0) / 1000).toFixed(4)), samples: rows.length })]
  saveAs('mail-e-' + stamp() + '.gaze.csv', lines.join('\n') + '\n', 'text/csv')
}
