// Engine: proprietary, under LICENSE-PRIVATE, like /src. Served here so it can run in the reader's browser.
// The MDD engine, in the browser.
//
// A line-for-line port of src/preprocess.py, src/metrics.py, src/policy.py and
// src/signature.py, so the page and the Python reference give the same numbers
// (tests/test_parity.py checks this on every sample). It has no network code:
// a transcript is parsed and scored in memory, in the reader's own browser,
// and is gone when the tab closes.
//
//   I = (E · s) / c²     c² is relational impedance: lower is better.
//   Canonical source: DOI 10.5281/zenodo.15763633

import { STOP_WORDS } from './stopwords.js'

export const ENGINE_VERSION = 'mdd-0.3.0'
export const C2_FLOOR = 0.05

export const MISREAD_MARKERS = [
  "what do you mean", "i don't understand", "can you clarify", "not sure what you",
  "please explain", "that doesn't make sense", "could you rephrase", "lost me",
  "that's not what i said", "you've misunderstood", "misinterpret", "that's incorrect",
  "talking past each other",
]
const JARGON = ['operationalise', 'utilise', 'stakeholder', 'synergy', 'bandwidth', 'scalable', 'frameworking']
const ANNOTATION = /\[[^\]]*\]/g

// ── Parsing (src/preprocess.py) ───────────────────────────────────────────────

const TIMING = /^\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}/
const SPEAKER = /^\s*([A-Za-z][A-Za-z0-9_ '\-]{0,40}):\s*(.*)$/

const cleanText = t => t.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()

function splitSpeaker(text) {
  const m = text.match(SPEAKER)
  return m ? [m[1].trim(), m[2].trim()] : ['Unknown', text.trim()]
}

function toSeconds(stamp) {
  if (!stamp) return null
  const parts = stamp.replace(',', '.').split(':').map(Number)
  if (parts.some(Number.isNaN)) return null
  while (parts.length < 3) parts.unshift(0)
  const [h, m, s] = parts
  return h * 3600 + m * 60 + s
}

function parseCues(text) {
  const rows = []
  let start = null, end = null, buf = []
  const flush = () => {
    if (start !== null && buf.length) {
      const [spk, body] = splitSpeaker(buf.join(' '))
      rows.push({ ts_start: start, ts_end: end, speaker: spk, text: cleanText(body) })
    }
  }
  for (const line of text.split(/\r\n|\r|\n/)) {
    if (TIMING.test(line)) {
      flush()
      const [a, b] = line.split('-->').map(x => x.trim().split(' ')[0])
      start = a; end = b; buf = []
    } else if (!line.trim()) {
      flush()
      start = null; buf = []
    } else if (start !== null) {
      buf.push(line.trim())
    }
  }
  flush()
  return rows
}

/** Parse transcript text (.vtt, .srt or .txt) into turns with duration_s and tokens. */
export function parseTranscript(text, filename = '') {
  const suffix = (filename.match(/\.[^.]+$/) || [''])[0].toLowerCase()
  let rows
  if (suffix === '.vtt' || suffix === '.srt' || TIMING.test(text)) {
    rows = parseCues(text)
  } else {
    rows = text.split(/\r\n|\r|\n/).filter(l => l.trim()).map(l => {
      const [spk, body] = splitSpeaker(l)
      return { ts_start: null, ts_end: null, speaker: spk, text: cleanText(body) }
    })
  }
  return rows.filter(r => r.text.length > 0).map(r => {
    const a = toSeconds(r.ts_start), b = toSeconds(r.ts_end)
    const stripped = r.text.replace(ANNOTATION, ' ').trim()
    return {
      ...r,
      duration_s: a !== null && b !== null ? Math.max(0, b - a) : 0,
      tokens: stripped ? stripped.split(/\s+/).length : 0,
    }
  })
}

// ── Metrics (src/metrics.py) ──────────────────────────────────────────────────

const sum = xs => xs.reduce((a, b) => a + b, 0)
const clip = (x, lo, hi) => Math.min(hi, Math.max(lo, x))

export function contentWords(text) {
  const t = text.toLowerCase().replace(/’/g, "'").replace(ANNOTATION, ' ')
  return new Set((t.match(/[a-z][a-z'\-]{3,}/g) || []).filter(w => !STOP_WORDS.has(w)))
}

function syllables(word) {
  const groups = word.match(/[aeiouy]+/g) || []
  const silent = word.endsWith('e') && !word.endsWith('le') && groups.length > 1 ? 1 : 0
  return Math.max(1, groups.length - silent)
}

export function fleschReadingEase(text) {
  const sentences = Math.max(1, (text.match(/[.!?]+/g) || []).length)
  const words = text.toLowerCase().match(/[a-z]+/g) || []
  if (!words.length) return 0
  const syl = sum(words.map(syllables))
  return 206.835 - 1.015 * (words.length / sentences) - 84.6 * (syl / words.length)
}

export function energyE(turns) {
  const talkTime = sum(turns.map(t => t.duration_s)) || sum(turns.map(t => t.tokens)) / 2.5
  const share = new Map()
  for (const t of turns) share.set(t.speaker, (share.get(t.speaker) || 0) + t.tokens)
  const total = Math.max(1, sum([...share.values()]))
  const p = [...share.values()].map(v => v / total)
  const entropy = -sum(p.map(x => x * Math.log2(clip(x, 1e-12, 1))))
  const maxEntropy = Math.log2(Math.max(1, p.length))
  const equity = maxEntropy > 0 ? entropy / maxEntropy : 1
  return 0.5 * Math.min(1, talkTime / (90 * 60)) + 0.5 * equity
}

// TF-IDF as scikit-learn's TfidfVectorizer(stop_words="english") computes it:
// token pattern \b\w\w+\b, raw counts, smooth idf ln((1+n)/(1+df)) + 1, l2 rows.
function tfidfRows(texts) {
  const docs = texts.map(t => (t.toLowerCase().match(/[\p{L}\p{N}_]{2,}/gu) || []).filter(w => !STOP_WORDS.has(w)))
  const totals = new Map(), df = new Map()
  for (const d of docs) {
    for (const w of d) totals.set(w, (totals.get(w) || 0) + 1)
    for (const w of new Set(d)) df.set(w, (df.get(w) || 0) + 1)
  }
  if (!totals.size) return null
  let vocab = [...totals.keys()]
  if (vocab.length > 5000) vocab = vocab.sort((a, b) => totals.get(b) - totals.get(a) || (a < b ? -1 : 1)).slice(0, 5000)
  const keep = new Set(vocab), n = docs.length
  return docs.map(d => {
    const v = new Map()
    for (const w of d) if (keep.has(w)) v.set(w, (v.get(w) || 0) + 1)
    for (const [w, c] of v) v.set(w, c * (Math.log((1 + n) / (1 + df.get(w))) + 1))
    const norm = Math.sqrt(sum([...v.values()].map(x => x * x)))
    if (norm > 0) for (const [w, x] of v) v.set(w, x / norm)
    return v
  })
}

function median(xs) {
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

export function symbolicCoherenceS(turns) {
  const texts = turns.map(t => t.text.replace(ANNOTATION, ' '))
  if (texts.length < 3) return 0.3
  const rows = tfidfRows(texts)
  if (!rows) return 0
  const sims = []
  for (let i = 0; i < rows.length; i++) {
    for (let j = i + 1; j < rows.length; j++) {
      let dot = 0
      for (const [w, x] of rows[i]) { const y = rows[j].get(w); if (y) dot += x * y }
      sims.push(dot)
    }
  }
  const stability = median(sims)
  const joined = texts.join(' ')
  const readNorm = clip(fleschReadingEase(joined) / 100, 0, 1)
  const lower = joined.toLowerCase()
  const jPen = 1 - Math.min(0.4, JARGON.filter(w => lower.includes(w)).length * 0.05)
  return clip((0.6 * stability + 0.4 * readNorm) * jPen, 0, 1)
}

const countOf = (hay, needle) => hay.split(needle).length - 1
const intersects = (a, b) => { for (const w of a) if (b.has(w)) return true; return false }

/** The three parts of c², read for a conversation (mirrors ClimateMemory's connection_cost). */
export function impedanceParts(turns) {
  const sets = turns.map(t => contentWords(t.text))
  let handovers = 0, taken = 0
  for (let i = 1; i < turns.length; i++) {
    if (turns[i].speaker === turns[i - 1].speaker && turns[i].speaker !== 'Unknown') continue
    handovers++
    const prior = new Set([...sets[i - 1], ...(i > 1 ? sets[i - 2] : [])])
    if (intersects(sets[i], prior)) taken++
  }
  const uptake = handovers ? taken / handovers : 1

  const txt = turns.map(t => t.text).join(' ').toLowerCase().replace(/’/g, "'")
  const misreads = sum(MISREAD_MARKERS.map(m => countOf(txt, m)))
  const words = Math.max(1, sum(turns.map(t => t.tokens)))
  const clarity = Math.max(0, 1 - (misreads / words) * 1000 * 0.1)

  let questions = 0, unanswered = 0
  for (let i = 0; i < turns.length - 1; i++) {
    if (turns[i].text.trim().endsWith('?')) {
      questions++
      if (!intersects(sets[i + 1], sets[i])) unanswered++
    }
  }
  const unansweredRate = questions ? unanswered / questions : 0
  return {
    handovers, taken_up: taken, uptake, misread_markers: misreads, clarity,
    questions, unanswered, unanswered_rate: unansweredRate,
  }
}

export function impedanceFromParts(uptake, clarity, unansweredRate) {
  return Math.max(1 - (0.5 * uptake + 0.3 * clarity + 0.2 * (1 - unansweredRate)), C2_FLOOR)
}

export function connectionC2(turns) {
  const p = impedanceParts(turns)
  return impedanceFromParts(p.uptake, p.clarity, p.unanswered_rate)
}

/** I = (E · s) / c². Not capped. */
export const impactI = (E, s, c2) => (E * s) / Math.max(c2, C2_FLOOR)

export function perBlockTimeline(turns, block = 12) {
  const out = []
  for (let i = 0; i < turns.length; i += block) {
    const chunk = turns.slice(i, i + block)
    if (chunk.length < 3) continue
    const E = energyE(chunk), s = symbolicCoherenceS(chunk), c2 = connectionC2(chunk)
    out.push({ block_start: i + 1, E, s, c2, I: impactI(E, s, c2) })
  }
  return out
}

// ── Policy keyword baseline (src/policy.py) ──────────────────────────────────

export function ppDelta(turns, policies) {
  const text = turns.map(t => t.text).join(' ').toLowerCase()
  const out = {}
  for (const clauses of Object.values(policies)) {
    for (const [cid, meta] of Object.entries(clauses)) {
      let score = text.includes(meta.duty.replace(/_/g, ' ')) ? 0.35 : 0
      score += 0.2 * (meta.synonyms || []).filter(syn => text.includes(syn.toLowerCase())).length
      const status = score >= 0.7 ? 'addressed' : score >= 0.4 ? 'ambiguous' : 'not mentioned'
      out[cid] = { duty: meta.duty, status, score: Math.round(Math.min(0.99, score) * 100) / 100 }
    }
  }
  return out
}

// ── Mentimeter (optional) ────────────────────────────────────────────────────

function parseCSV(text) {
  const rows = []; let row = [], cell = '', q = false
  for (let i = 0; i < text.length; i++) {
    const ch = text[i]
    if (q) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++ }
      else if (ch === '"') q = false
      else cell += ch
    } else if (ch === '"') q = true
    else if (ch === ',') { row.push(cell); cell = '' }
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++
      row.push(cell); rows.push(row); row = []; cell = ''
    } else cell += ch
  }
  if (cell || row.length) { row.push(cell); rows.push(row) }
  return rows.filter(r => r.some(c => c.trim()))
}

/** Counts from a Mentimeter export. The audience size of 30 is an assumption. */
export function summariseMentimeter(csvText) {
  const rows = parseCSV(csvText)
  if (rows.length < 2) return null
  const head = rows[0].map(h => h.toLowerCase().trim())
  const col = k => head.indexOf(k)
  const body = rows.slice(1)
  const num = x => { const v = parseFloat(x); return Number.isFinite(v) ? v : null }
  const votes = sum(body.map(r => num(r[col('votes')]) || 0))
  const scale = body.filter(r => /scale/i.test(r[col('type')] || '')).map(r => num(r[col('top_result')])).filter(v => v !== null)
  const r3 = x => Math.round(x * 1000) / 1000
  return {
    questions: body.length,
    total_votes: Math.round(votes),
    participation_index: r3(Math.min(1, votes / 30)),
    confidence_mean: scale.length ? r3(sum(scale) / scale.length) : null,
  }
}

// ── Signature (src/signature.py) ─────────────────────────────────────────────

const FORBIDDEN_KEYS = new Set(['text', 'speaker', 'speakers_named', 'quote', 'quotes', 'transcript'])

export async function sha256Hex(bytes) {
  const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes)
  return 'sha256:' + [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, '0')).join('')
}

export function assertContentFree(obj, path = '') {
  if (Array.isArray(obj)) obj.forEach((v, i) => assertContentFree(v, `${path}[${i}]`))
  else if (obj && typeof obj === 'object') {
    for (const [k, v] of Object.entries(obj)) {
      if (FORBIDDEN_KEYS.has(k)) throw new Error(`signature would carry content at ${path}/${k}`)
      assertContentFree(v, `${path}/${k}`)
    }
  }
}

const r4 = x => Math.round(x * 10000) / 10000

export async function buildSignature({ inputBytes, policiesBytes, turns, metrics, parts, delta, mentimeter = null, now = new Date() }) {
  const sig = {
    generated_at: now.toISOString().replace(/\.\d{3}Z$/, 'Z'),
    engine_version: ENGINE_VERSION,
    model_version: null,
    policy_version: await sha256Hex(policiesBytes),
    input_hash: await sha256Hex(inputBytes),
    session: { turns: turns.length, speakers: new Set(turns.map(t => t.speaker)).size },
    metrics: Object.fromEntries(Object.entries(metrics).map(([k, v]) => [k, r4(v)])),
    impedance_parts: Object.fromEntries(Object.entries(parts).map(([k, v]) => [k, Number.isInteger(v) ? v : r4(v)])),
    pp_delta: Object.fromEntries(Object.entries(delta).map(([k, v]) => [k, { duty: v.duty, status: v.status }])),
    mentimeter,
  }
  assertContentFree(sig)
  return sig
}

/** Everything the page shows, from transcript text. */
export function analyse(text, filename, policies, mentimeter = null, blend = false) {
  const turns = parseTranscript(text, filename)
  if (turns.length < 3) return { turns, tooFew: true }
  let E = energyE(turns)
  const s = symbolicCoherenceS(turns)
  const parts = impedanceParts(turns)
  const c2 = impedanceFromParts(parts.uptake, parts.clarity, parts.unanswered_rate)
  if (blend && mentimeter) E = Math.min(1, 0.85 * E + 0.15 * mentimeter.participation_index)
  return {
    turns, parts, E, s, c2, I: impactI(E, s, c2),
    timeline: perBlockTimeline(turns),
    delta: ppDelta(turns, policies),
    speakers: new Set(turns.map(t => t.speaker)).size,
  }
}
