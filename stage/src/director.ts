// Turns feed events into visual effects. Pure: no DOM, no NVL, no clock.
//
// Honesty rule: every effect is derived from one real event and names only
// nodes that event named. The camera, overlays and replay add timing and
// style, never new facts.

import type { Effect, Rel, Snapshot, StageEvent, StageNode } from './types'
import { spokenHits } from './words'

export interface DirectorState {
  /** Client nodes the camera has already flown to. */
  seen: Set<string>
  /** Status the view currently shows, per Beleg key. */
  shown: Map<string, string>
  /** Node keys currently on the stage. */
  present: Set<string>
  /** Every node on the stage, for naming. */
  nodes: Map<string, StageNode>
  /** Nodes of the most recent query: the only ones a spoken word may flash. */
  candidates: string[]
  /** Live mode flashes on agent_said; replay schedules flashes from the subtitles instead. */
  liveWords: boolean
}

export const CAMERA_MS = 1400
const HOP_DELAY_MS = 90

export function initialState(snapshot: Snapshot, carried?: Map<string, string>, opts: { liveWords?: boolean } = {}): DirectorState {
  const shown = new Map<string, string>()
  for (const n of snapshot.nodes) if (n.status) shown.set(n.key, n.status)
  if (carried) for (const [k, v] of carried) shown.set(k, v)
  return {
    seen: new Set(),
    shown,
    present: new Set(snapshot.nodes.map((n) => n.key)),
    nodes: new Map(snapshot.nodes.map((n) => [n.key, n])),
    candidates: [],
    liveWords: opts.liveWords ?? true,
  }
}

/** Depth of each rel from `root`, walking the rels as an undirected graph. */
function depths(rels: Rel[], root: string | undefined): Map<Rel, number> {
  const dist = new Map<string, number>()
  if (root) dist.set(root, 0)
  let changed = true
  while (changed) {
    changed = false
    for (const [a, , b] of rels) {
      const da = dist.get(a), db = dist.get(b)
      if (da !== undefined && (db === undefined || db > da + 1)) { dist.set(b, da + 1); changed = true }
      if (db !== undefined && (da === undefined || da > db + 1)) { dist.set(a, db + 1); changed = true }
    }
  }
  const out = new Map<Rel, number>()
  for (const r of rels) out.set(r, Math.min(dist.get(r[0]) ?? 99, dist.get(r[2]) ?? 99))
  return out
}

function queryEffects(state: DirectorState, ev: StageEvent): Effect[] {
  const nodes = ev.nodes ?? []
  const rels = ev.rels ?? []
  const fx: Effect[] = []
  state.candidates = nodes

  const client = nodes.find((k) => k.startsWith('Mandant:'))
  if (client && !state.seen.has(client)) {
    state.seen.add(client)
    fx.push({ kind: 'camera', keys: nodes, durationMs: CAMERA_MS })
  }

  const origin = ev.endpoint === 'why' && ev.params?.paragraph ? `Paragraph:${ev.params.paragraph}` : undefined
  const d = depths(rels, client ?? origin)
  for (const rel of rels) fx.push({ kind: 'packet', rel, delayMs: HOP_DELAY_MS * (d.get(rel) ?? 0) })

  for (const [key, status] of Object.entries(ev.states ?? {})) {
    if (status === 'fehlt') fx.push({ kind: 'pulse', key })
    const before = state.shown.get(key)
    if (before !== undefined && before !== status) fx.push({ kind: 'status', key, status })
    state.shown.set(key, status)
  }

  for (const key of nodes) if (key.startsWith('Interaction:')) fx.push({ kind: 'glow', key })

  if (origin && nodes.includes(origin)) {
    const cites = rels.filter((r) => r[1] === 'VERWEIST_AUF')
    if (cites.length) fx.push({ kind: 'ripple', origin, rels: cites })
  }
  return fx
}

export function direct(state: DirectorState, ev: StageEvent): Effect[] {
  if (ev.type === 'query') return queryEffects(state, ev)
  if (ev.type === 'agent_said' && ev.text && state.liveWords) {
    const candidates = state.candidates.map((k) => state.nodes.get(k)).filter((n): n is StageNode => !!n)
    return spokenHits(ev.text, candidates).map((h) => ({ kind: 'flash', key: h.key }))
  }
  if (ev.type === 'node_written' && ev.node) {
    if (state.present.has(ev.node.key)) return [{ kind: 'flash', key: ev.node.key }]
    state.present.add(ev.node.key)
    state.nodes.set(ev.node.key, ev.node)
    return [{ kind: 'addNode', node: ev.node, rels: ev.rels ?? [] }]
  }
  return []
}

/** Every node key an effect touches (for the honesty check). */
export function keysOf(e: Effect): string[] {
  switch (e.kind) {
    case 'camera': return e.keys
    case 'packet': return [e.rel[0], e.rel[2]]
    case 'ripple': return [e.origin, ...e.rels.flatMap((r) => [r[0], r[2]])]
    case 'addNode': return [e.node.key, ...e.rels.flatMap((r) => [r[0], r[2]])]
    default: return [e.key]
  }
}
