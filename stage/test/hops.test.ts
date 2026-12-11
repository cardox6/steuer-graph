import { expect, test } from 'vitest'
import { hopsForTurn, providerLabel } from '../src/hops'

const evs = [
  { seq: 0, type: 'call_started', provider: 'azure (deployment gpt-realtime-mini)', ts: 0 },
  { seq: 5, type: 'tool_started', tool: 'status_abfragen', ts: 10.0 },
  { seq: 6, type: 'query', endpoint: 'status', ms: 140, server_ms: 22, ts: 10.02 },
  { seq: 7, type: 'tool_done', tool: 'status_abfragen', ms: 180, outcome: 'ok', ts: 10.18 },
  { seq: 8, type: 'model_metrics', ttft_ms: 610, ts: 11.0 },
] as any

test('four measured hops', () =>
  expect(hopsForTurn(evs, 7)).toEqual([
    { label: 'Azure OpenAI · gpt-realtime-mini', ms: 610 },
    { label: 'Tool status_abfragen', ms: 180 },
    { label: 'API + Cypher', ms: 140 },
    { label: 'Aura (server)', ms: 22 },
  ]))

test('a hop that was not measured has no number', () => expect(hopsForTurn(evs.slice(0, 4), 7)[0].ms).toBeNull())

test('provider labels', () => {
  expect(providerLabel('azure (deployment gpt-realtime-mini)')).toBe('Azure OpenAI · gpt-realtime-mini')
  expect(providerLabel('openai (gpt-realtime-2)')).toBe('OpenAI · gpt-realtime-2')
})

test('a query outside the tool window is not this turn', () => {
  const early = [evs[0], { seq: 3, type: 'query', ms: 99, server_ms: 9, ts: 5 }, evs[1], evs[3]] as any
  const hops = hopsForTurn(early, 7)
  expect(hops[2].ms).toBeNull()
  expect(hops[3].ms).toBeNull()
})

test('a timed-out tool has its ms but no API hop', () => {
  const timeout = [evs[0], evs[1], { seq: 7, type: 'tool_done', tool: 'status_abfragen', ms: 8000, outcome: 'timeout', ts: 18 }] as any
  expect(hopsForTurn(timeout, 7).map((h) => h.ms)).toEqual([null, 8000, null, null])
})

test('a write counts as the API hop', () => {
  const write = [
    evs[0],
    { seq: 10, type: 'tool_started', tool: 'anruf_protokollieren', ts: 20 },
    { seq: 11, type: 'node_written', ms: 210, server_ms: 31, ts: 20.2 },
    { seq: 12, type: 'tool_done', tool: 'anruf_protokollieren', ms: 260, outcome: 'ok', ts: 20.26 },
  ] as any
  expect(hopsForTurn(write, 12).slice(2)).toEqual([
    { label: 'API + Cypher', ms: 210 },
    { label: 'Aura (server)', ms: 31 },
  ])
})

test('with two tools in parallel, each turn shows its own query', () => {
  const parallel = [
    evs[0],
    { seq: 1, type: 'tool_started', tool: 'status_abfragen', ts: 1.0 },
    { seq: 2, type: 'tool_started', tool: 'paragraph_erklaeren', ts: 1.01 },
    { seq: 3, type: 'query', endpoint: 'why', ms: 90, server_ms: 8, ts: 1.1 },
    { seq: 4, type: 'query', endpoint: 'status', ms: 140, server_ms: 22, ts: 1.2 },
    { seq: 5, type: 'tool_done', tool: 'paragraph_erklaeren', ms: 300, outcome: 'ok', ts: 1.3 },
    { seq: 6, type: 'tool_done', tool: 'status_abfragen', ms: 420, outcome: 'ok', ts: 1.4 },
  ] as any
  expect(hopsForTurn(parallel, 5).slice(2).map((h) => h.ms)).toEqual([90, 8])
  expect(hopsForTurn(parallel, 6).slice(2).map((h) => h.ms)).toEqual([140, 22])
})
