import { expect, test } from 'vitest'
import { direct, initialState, keysOf } from '../src/director'
import type { StageEvent } from '../src/types'

const q = (o: Partial<StageEvent> = {}): StageEvent => ({
  call: 'c', seq: 3, t: 4.2, ts: 0, src: 'api', type: 'query',
  endpoint: 'status', query: 'STATUS', params: { mandant: 'Jonas Brückner' }, ms: 120, server_ms: 20,
  nodes: ['Mandant:M002', 'Fall:F002', 'Beleg:B004', 'Beleg:B005', 'Interaction:I003'],
  rels: [['Mandant:M002', 'HAT_FALL', 'Fall:F002'], ['Fall:F002', 'HAT_BELEG', 'Beleg:B004'],
         ['Fall:F002', 'HAT_BELEG', 'Beleg:B005'], ['Mandant:M002', 'CALLED', 'Interaction:I003']],
  states: { 'Beleg:B004': 'fehlt', 'Beleg:B005': 'fehlt' }, ...o,
} as StageEvent)
const fresh = () => initialState({ nodes: [{ key: 'Beleg:B004', label: 'Beleg', caption: '', status: 'fehlt' }], rels: [] })

test('first read of a client flies the camera to the nodes read', () =>
  expect(direct(fresh(), q())[0]).toEqual({ kind: 'camera', keys: q().nodes, durationMs: 1400 }))

test('a second read of the same client leaves the camera alone', () => {
  const s = fresh(); direct(s, q())
  expect(direct(s, q()).some((e) => e.kind === 'camera')).toBe(false)
})

test('packets run outward: deeper hops start later', () => {
  const p = direct(fresh(), q()).filter((e) => e.kind === 'packet') as any[]
  const d = (r: string) => p.find((e) => e.rel[1] === r).delayMs
  expect(d('HAT_FALL')).toBeLessThan(d('HAT_BELEG'))
})

test('missing receipts pulse', () =>
  expect(direct(fresh(), q()).filter((e) => e.kind === 'pulse').map((e: any) => e.key).sort())
    .toEqual(['Beleg:B004', 'Beleg:B005']))

test('a receipt read as vorhanden turns green; an unknown one is recorded silently', () => {
  const fx = direct(fresh(), q({ states: { 'Beleg:B004': 'vorhanden', 'Beleg:B005': 'fehlt' } }))
  expect(fx.filter((e) => e.kind === 'status')).toEqual([{ kind: 'status', key: 'Beleg:B004', status: 'vorhanden' }])
})

test('reading a past call makes it glow', () =>
  expect(direct(fresh(), q())).toContainEqual({ kind: 'glow', key: 'Interaction:I003' }))

test('why ripples along VERWEIST_AUF only', () => {
  const r = direct(fresh(), q({
    endpoint: 'why', params: { paragraph: '35a' }, nodes: ['Paragraph:35a', 'Paragraph:35', 'Fall:F002'],
    rels: [['Paragraph:35a', 'VERWEIST_AUF', 'Paragraph:35'], ['Fall:F002', 'GOVERNED_BY', 'Paragraph:35a']], states: {},
  })).find((e) => e.kind === 'ripple') as any
  expect(r.origin).toBe('Paragraph:35a')
  expect(r.rels).toEqual([['Paragraph:35a', 'VERWEIST_AUF', 'Paragraph:35']])
})

test('a written call drops in once; the same key again only flashes', () => {
  const s = fresh()
  const w = { type: 'node_written', node: { key: 'Interaction:u1', label: 'Interaction', caption: '09.12.2026' },
    rels: [['Mandant:M002', 'CALLED', 'Interaction:u1']] } as any
  expect(direct(s, w)[0].kind).toBe('addNode')
  expect(direct(s, w)).toEqual([{ kind: 'flash', key: 'Interaction:u1' }])
})

test('events without graph meaning make no effects', () =>
  expect(direct(fresh(), { type: 'agent_state', state: 'speaking' } as any)).toEqual([]))

test('no effect names a node the event did not name', () => {
  const ev = q(); const named = new Set(ev.nodes)
  for (const e of direct(fresh(), ev)) for (const k of keysOf(e)) expect(named.has(k)).toBe(true)
})
