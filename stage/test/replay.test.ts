import { expect, test } from 'vitest'
import { ReplayClock, dueEvents } from '../src/replay'

test('the call clock follows the audio plus offset', () => {
  const a = { currentTime: 3, paused: false } as any
  expect(new ReplayClock(a, 1.5).time()).toBeCloseTo(4.5)
})

test('without audio the clock runs on wall time', () => {
  let ms = 0
  const c = new ReplayClock(null, 0, () => ms)
  c.play()
  ms = 2500
  expect(c.time()).toBeCloseTo(2.5)
})

test('without audio, pause holds the clock and seek moves it', () => {
  let ms = 0
  const c = new ReplayClock(null, 0, () => ms)
  c.play()
  ms = 1000
  c.pause()
  ms = 5000
  expect(c.time()).toBeCloseTo(1)
  c.seek(10)
  expect(c.time()).toBeCloseTo(10)
})

test('seeking with audio moves the audio by the call-clock offset', () => {
  const a = { currentTime: 0, paused: true } as any
  const c = new ReplayClock(a, 1.5)
  c.seek(4)
  expect(a.currentTime).toBeCloseTo(2.5)
  c.seek(0.5) // before the recording started: the audio stays at its start
  expect(a.currentTime).toBe(0)
})

test('due events are the ones inside the window, in order', () =>
  expect(dueEvents([{ seq: 2, t: 2 }, { seq: 1, t: 1 }, { seq: 3, t: 3 }] as any, 1, 3).map((e) => e.seq)).toEqual([2, 3]))

test('missing audio and missing subtitles are both announced', async () => {
  const { notices } = await import('../src/replay')
  expect(notices({ audio: false, subtitles: false })).toEqual([
    'no audio for this call — replaying on the wall clock',
    'no subtitles yet — run scripts/subtitles.py',
  ])
  expect(notices({ audio: true, subtitles: true })).toEqual([])
})
