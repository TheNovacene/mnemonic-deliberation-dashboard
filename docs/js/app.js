// The page. Reads a file the reader chooses, scores it with engine.js, and
// shows the result. Nothing here sends anything anywhere: the only network
// requests are for this site's own files (samples and policies.json).
import { analyse, buildSignature, summariseMentimeter } from './engine.js'

const $ = id => document.getElementById(id)
const COLOURS = { E: '#2e5fc8', s: '#1f8a70', c2: '#9d3272', I: '#8a4fbe' }
const LABELS = { E: 'E · energy', s: 's · symbolic coherence', c2: 'c² · relational impedance', I: 'I · impact' }

let policies = null, policiesBytes = null
let current = null        // { bytes, text, name }
let menti = null

async function loadPolicies() {
  const res = await fetch('policies.json')
  policiesBytes = await res.arrayBuffer()
  policies = JSON.parse(new TextDecoder().decode(policiesBytes))
}

const fmt = x => x.toFixed(2)
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

function timelineSVG(tl) {
  if (!tl.length) return '<p class="muted">Too few turns for a timeline.</p>'
  const W = 760, H = 260, L = 40, R = 16, T = 14, B = 34
  const maxY = Math.max(1, ...tl.map(r => r.I))
  const xs = tl.map(r => r.block_start)
  const x = v => L + (xs.length > 1 ? (v - xs[0]) / (xs[xs.length - 1] - xs[0]) : 0.5) * (W - L - R)
  const y = v => T + (1 - v / maxY) * (H - T - B)
  let g = ''
  for (const t of [0, maxY / 2, maxY]) {
    g += `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="#e7e2d7"/>`
    g += `<text x="${L - 8}" y="${y(t) + 4}" text-anchor="end" class="tick">${t.toFixed(1)}</text>`
  }
  for (const v of xs) g += `<text x="${x(v)}" y="${H - 12}" text-anchor="middle" class="tick">${v}</text>`
  for (const k of ['E', 's', 'c2', 'I']) {
    const pts = tl.map(r => `${x(r.block_start).toFixed(1)},${y(r[k]).toFixed(1)}`).join(' ')
    g += `<polyline points="${pts}" fill="none" stroke="${COLOURS[k]}" stroke-width="2.2" stroke-linejoin="round"/>`
    g += tl.map(r => `<circle cx="${x(r.block_start)}" cy="${y(r[k])}" r="3" fill="${COLOURS[k]}"/>`).join('')
  }
  const legend = Object.keys(LABELS).map(k =>
    `<span><i style="background:${COLOURS[k]}"></i>${LABELS[k]}</span>`).join('')
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="E, s, c² and I over blocks of twelve turns">${g}</svg>
    <div class="chart-legend">${legend}</div><p class="muted small">Blocks of twelve turns, labelled by the turn each starts at.</p>`
}

function render(r) {
  const out = $('results')
  if (r.tooFew) {
    out.innerHTML = `<div class="note"><p>Fewer than three turns were found. Use <code>Name: words</code> lines, or a .vtt or .srt file.</p></div>`
    return
  }
  const p = r.parts
  const cards = [
    ['E', 'Energy', r.E, 'Talk time, and how evenly the floor was shared.'],
    ['s', 'Symbolic coherence', r.s, 'Shared theme between turns, readable language, little jargon.'],
    ['c²', 'Relational impedance', r.c2, 'The cost of meaning crossing between people. Lower is better.'],
    ['I', 'Impact', r.I, 'What is likely to remain: (E · s) / c². Not capped at 1.'],
  ].map(([sym, name, v, help], i) => `
    <div class="metric" style="--m:${Object.values(COLOURS)[i]}">
      <p class="metric-name">${name} · ${sym}</p><p class="metric-value">${fmt(v)}</p><p class="metric-help">${help}</p>
    </div>`).join('')

  const rows = Object.entries(r.delta).map(([cid, d]) =>
    `<tr><td>${esc(cid)}</td><td>${esc(d.duty.replace(/_/g, ' '))}</td><td>${esc(d.status)}</td><td>${d.score.toFixed(2)}</td></tr>`).join('')

  out.innerHTML = `
    <p class="session">${r.turns.length} turns · ${r.speakers} speakers (names are not shown) · read in this browser only</p>
    <div class="metrics">${cards}</div>
    <details class="workings"><summary>How c² was worked out</summary>
      <ul>
        <li><strong>Uptake:</strong> ${p.taken_up} of ${p.handovers} changes of speaker carry a word forward from the last two turns → ${fmt(p.uptake)}</li>
        <li><strong>Clarity:</strong> ${p.misread_markers} misread markers → ${fmt(p.clarity)}</li>
        <li><strong>Unanswered questions:</strong> ${p.unanswered} of ${p.questions} not taken up → ${fmt(p.unanswered_rate)}</li>
      </ul>
      <p>c² = 1 − (0.5 × ${fmt(p.uptake)} + 0.3 × ${fmt(p.clarity)} + 0.2 × ${fmt(1 - p.unanswered_rate)}) = <strong>${fmt(r.c2)}</strong></p>
      <p class="muted">Word overlap misses answers that don't repeat the question's words. The optional model reading,
        run from a terminal under a grant, judges uptake by meaning and checks every quote.</p>
    </details>
    <h3>Over the conversation</h3>
    <div class="chart">${timelineSVG(r.timeline)}</div>
    <h3>Policy → practice <span class="muted">(keyword baseline)</span></h3>
    <p class="muted small">A keyword match: "addressed" means the words appeared, not that anyone agreed to act.</p>
    <div class="table-scroll"><table class="reftable"><tr><th>Clause</th><th>Duty</th><th>Status</th><th>Score</th></tr>${rows}</table></div>
    <h3>Mnemonic signature</h3>
    <p class="muted small">Content-free: the measures, the parts of c², counts, versions and a hash of the input. No words and no names, checked by code before the download is offered.</p>
    <button class="btn" id="download">Download signature.json</button>`
  $('download').onclick = async () => {
    const sig = await buildSignature({ inputBytes: current.bytes, policiesBytes, turns: r.turns,
      metrics: { E: r.E, s: r.s, c2: r.c2, I: r.I }, parts: r.parts, delta: r.delta, mentimeter: menti })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([JSON.stringify(sig, null, 2)], { type: 'application/json' }))
    a.download = 'mdd-signature.json'
    a.click()
    URL.revokeObjectURL(a.href)
  }
}

function run() {
  if (!current || !policies) return
  render(analyse(current.text, current.name, policies, menti, $('blend').checked))
}

async function useBytes(bytes, name) {
  current = { bytes, text: new TextDecoder().decode(bytes), name }
  run()
}

$('file').addEventListener('change', async e => {
  const f = e.target.files[0]
  if (!f) return
  $('sample').value = ''
  await useBytes(await f.arrayBuffer(), f.name)
})

$('sample').addEventListener('change', async e => {
  const name = e.target.value
  if (!name) return
  $('file').value = ''
  await useBytes(await (await fetch(`samples/${name}`)).arrayBuffer(), name)
})

$('menti').addEventListener('change', async e => {
  const f = e.target.files[0]
  menti = f ? summariseMentimeter(await f.text()) : null
  $('blend').disabled = !menti
  if (!menti) $('blend').checked = false
  run()
})
$('blend').addEventListener('change', run)

loadPolicies()
