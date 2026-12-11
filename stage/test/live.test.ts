import { expect, test } from 'vitest'
import { holdUntilLoaded } from '../src/live'

const ev = (seq: number, type = 'agent_state') => ({ seq, type, ts: seq, t: seq }) as any

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => ((resolve = res), (reject = rej)))
  return { promise, resolve, reject }
}

const tick = () => new Promise((r) => setTimeout(r, 0))

test('events that arrive while the graph loads are held, then handled after it, in order', async () => {
  const log: string[] = []
  const g = deferred<string>()
  const on = holdUntilLoaded(() => g.promise, (graph) => log.push(`load ${graph}`), (e) => log.push(`ev ${e.seq}`))
  on(ev(0, 'call_started'))
  on(ev(1))
  on(ev(2))
  expect(log).toEqual([])
  g.resolve('g1')
  await tick()
  expect(log).toEqual(['load g1', 'ev 0', 'ev 1', 'ev 2'])
  on(ev(3))
  expect(log.at(-1)).toBe('ev 3')
})

test('a load that a newer call overtook is ignored', async () => {
  const log: string[] = []
  const first = deferred<string>()
  const second = deferred<string>()
  const loads = [first.promise, second.promise]
  const on = holdUntilLoaded(() => loads.shift()!, (graph) => log.push(`load ${graph}`), (e) => log.push(`ev ${e.seq}`))
  on(ev(0, 'call_started'))
  on(ev(10, 'call_started'))
  second.resolve('new')
  await tick()
  first.resolve('old')
  await tick()
  expect(log).toEqual(['load new', 'ev 10'])
})

test('a failed load still lets the events through', async () => {
  const log: string[] = []
  const g = deferred<string>()
  const on = holdUntilLoaded(() => g.promise, () => log.push('load'), (e) => log.push(`ev ${e.seq}`))
  on(ev(0, 'call_started'))
  on(ev(1))
  g.reject(new Error('503'))
  await tick()
  expect(log).toEqual(['ev 0', 'ev 1'])
})

test('without a call_started, events pass straight through', () => {
  const log: number[] = []
  const on = holdUntilLoaded(() => Promise.resolve('g'), () => {}, (e) => log.push(e.seq))
  on(ev(4))
  expect(log).toEqual([4])
})
