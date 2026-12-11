import { expect, test } from 'vitest'
import { carriedStatus, settledShot, shotsFor, validateDirection } from '../src/direction'
import { ruleShots, type Shot } from '../src/shots'

const q = { type: 'query', seq: 7, t: 10, endpoint: 'status', nodes: ['Mandant:M002'] } as any
test('without direction an event gets the rule shots', () => expect(shotsFor(q, {})).toEqual(ruleShots(q)))
test('a shot cue replaces that event\u2019s rule shots', () => {
  const list = [{ shot: 'wide', at: 0, ms: 4000 }] as Shot[]
  expect(shotsFor(q, { shots: [{ seq: 7, list }] })).toEqual(list)
})
test('a cue for another event changes nothing', () =>
  expect(shotsFor(q, { shots: [{ seq: 8, list: [] }] })).toEqual(ruleShots(q)))
test('the old camera cue still works as one fit shot', () =>
  expect(shotsFor(q, { camera: [{ seq: 7, fit: ['Fall:F1'], ms: 900 }] })).toEqual([{ shot: 'fit', keys: ['Fall:F1'], at: 0, ms: 900 }]))
test('a shot naming an unknown node is refused', () =>
  expect(validateDirection({ shots: [{ seq: 7, list: [{ shot: 'fit', keys: ['Beleg:B999'], at: 0, ms: 1 }] }] }, new Set(['Mandant:M002']), new Set([7])))
    .toEqual(['shot at seq 7 names Beleg:B999, which this call never had']))
test('an old camera cue naming an unknown node is refused too', () =>
  expect(validateDirection({ camera: [{ seq: 7, fit: ['X:1'] }] }, new Set(), new Set([7]))).toHaveLength(1))
test('a cue for a seq the call does not have is reported', () =>
  expect(validateDirection({ shots: [{ seq: 99, list: [] }] }, new Set(), new Set([7]))).toEqual(['no event with seq 99']))
test('a valid direction has no complaints', () =>
  expect(validateDirection({ shots: [{ seq: 7, list: [{ shot: 'wide', at: 0, ms: 1 }] }] }, new Set(), new Set([7]))).toEqual([]))
test('before any shot the settled shot is wide', () => expect(settledShot([q], 5, {}).shot).toBe('wide'))
test('right after a query the settled shot is its last shot', () =>
  expect(settledShot([q], 12, {})).toEqual({ ...ruleShots(q).at(-1)!, at: 0, ms: 0 }))
test('after 9 quiet seconds the settled shot is wide', () => expect(settledShot([q], 10 + 4.3 + 9.1, {}).shot).toBe('wide'))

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

const dirOf = (list: unknown, extra: object = {}) => ({ shots: [{ seq: 7, list, ...extra }] }) as any
const bad = (d: any) => validateDirection(d, new Set(['Mandant:M002', 'Paragraph:9']), new Set([7]))
test('keys given as a string are refused', () =>
  expect(bad(dirOf([{ shot: 'close', keys: 'Paragraph:9', at: 0, ms: 1 }]))).toHaveLength(1))
test('a shot without at is refused', () =>
  expect(bad(dirOf([{ shot: 'wide', ms: 1 }]))).toHaveLength(1))
test('a shot without ms is refused', () =>
  expect(bad(dirOf([{ shot: 'wide', at: 0 }]))).toHaveLength(1))
test('an unknown shot name is refused', () =>
  expect(bad(dirOf([{ shot: 'zoom', at: 0, ms: 1 }]))).toHaveLength(1))
test('close and fit need at least one key', () =>
  expect(bad(dirOf([{ shot: 'close', at: 0, ms: 1 }, { shot: 'fit', keys: [], at: 0, ms: 1 }]))).toHaveLength(2))
test('a span that is not positive is refused', () =>
  expect(bad(dirOf([{ shot: 'wide', at: 0, ms: 1, span: 0 }]))).toHaveLength(1))
test('a cue whose list is not an array is refused', () =>
  expect(bad(dirOf('wide'))).toHaveLength(1))
test('a legacy camera cue with a string fit is refused', () =>
  expect(bad({ camera: [{ seq: 7, fit: 'Mandant:M002' }] })).toHaveLength(1))
test('two shot cues for one seq are reported', () =>
  expect(bad({ shots: [{ seq: 7, list: [] }, { seq: 7, list: [] }] })).toEqual(['two shot cues for seq 7']))
test('two camera cues for one seq are reported', () =>
  expect(bad({ camera: [{ seq: 7, fit: ['Mandant:M002'] }, { seq: 7, fit: ['Mandant:M002'] }] })).toEqual(['two camera cues for seq 7']))

const q2 = { type: 'query', seq: 8, t: 20, endpoint: 'status', nodes: ['Mandant:M002'] } as any
const q3 = { type: 'query', seq: 9, t: 30, endpoint: 'status', nodes: ['Mandant:M002'] } as any
test('a forward position past several events settles on the last event\u2019s last shot', () =>
  expect(settledShot([q, q2, q3], 32, {})).toEqual({ ...ruleShots(q3).at(-1)!, at: 0, ms: 0 }))
test('a forward position follows a direction override of the last event it passed', () => {
  const list = [{ shot: 'close', keys: ['Mandant:M002'], at: 0, ms: 500 }] as Shot[]
  expect(settledShot([q, q2, q3], 31, { shots: [{ seq: 9, list }] })).toEqual({ ...list[0], at: 0, ms: 0 })
})
