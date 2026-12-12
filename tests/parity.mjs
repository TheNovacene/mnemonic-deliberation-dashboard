// Prints the browser engine's numbers for one transcript as JSON (used by tests/test_parity.py).
import { readFileSync } from 'node:fs'
import { analyse } from '../docs/js/engine.js'
const [path] = process.argv.slice(2)
const policies = JSON.parse(readFileSync(new URL('../policies.json', import.meta.url), 'utf8'))
const r = analyse(readFileSync(path, 'utf8'), path, policies)
console.log(JSON.stringify({ turns: r.turns.length, E: r.E, s: r.s, c2: r.c2, I: r.I, parts: r.parts,
  timeline: r.timeline, delta: r.delta }))
