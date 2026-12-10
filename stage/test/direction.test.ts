import { expect, test } from 'vitest'
import { applyDirection, carriedStatus } from '../src/direction'
import type { Effect } from '../src/types'

test('direction changes only the camera', () => {
  const fx = [{ kind: 'camera', keys: ['a'], durationMs: 1400 }, { kind: 'pulse', key: 'b' }] as Effect[]
  const out = applyDirection(fx, { seq: 7 } as any, { camera: [{ seq: 7, fit: ['c'], ms: 900 }] })
  expect(out).toEqual([{ kind: 'camera', keys: ['c'], durationMs: 900 }, { kind: 'pulse', key: 'b' }])
})

test('direction can add a camera move but nothing else', () =>
  expect(applyDirection([], { seq: 9 } as any, { camera: [{ seq: 9, fit: ['x'] }] })).toEqual([
    { kind: 'camera', keys: ['x'], durationMs: 1400 },
  ]))

test('events without direction pass through untouched', () => {
  const fx = [{ kind: 'pulse', key: 'b' }] as Effect[]
  expect(applyDirection(fx, { seq: 3 } as any, { camera: [{ seq: 9, fit: ['x'] }] })).toBe(fx)
})

test('status carries over from the earlier call', () =>
  expect(
    carriedStatus([
      { type: 'query', states: { 'Beleg:B004': 'fehlt' } },
      { type: 'query', states: { 'Beleg:B005': 'fehlt' } },
    ] as any),
  ).toEqual(
    new Map([
      ['Beleg:B004', 'fehlt'],
      ['Beleg:B005', 'fehlt'],
    ]),
  ))

test('the last status seen wins', () =>
  expect(
    carriedStatus([
      { type: 'query', states: { 'Beleg:B004': 'fehlt' } },
      { type: 'node_written', states: { 'Beleg:B004': 'ignored' } },
      { type: 'query', states: { 'Beleg:B004': 'vorhanden' } },
    ] as any).get('Beleg:B004'),
  ).toBe('vorhanden'))
