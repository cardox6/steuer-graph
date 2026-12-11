import { expect, test } from 'vitest'
import { Cinema, type CameraPort } from '../src/cinema'
import { fitCamera, lerpCamera, safeArea, WIDE_CROP, type Cam, type Shot } from '../src/shots'
import { easeInOut, type Point } from '../src/motion'

const view = { w: 1920, h: 1080 }
const where: Record<string, Point> = { 'Mandant:M002': { x: 0, y: 0 }, 'Paragraph:9': { x: 2000, y: 1000 } }

function setup() {
  let cam: Cam = { zoom: 1, x: 0, y: 0 }
  const sets: Cam[] = []
  const state = { ready: true }
  const port: CameraPort = {
    get: () => cam,
    set: (c) => { cam = c; sets.push(c) },
    points: (keys) => (state.ready ? keys.filter((k) => k in where).map((k) => where[k]) : []),
    allKeys: () => Object.keys(where),
    view: () => view,
  }
  const wide = fitCamera(Object.values(where), safeArea(view.w, view.h), view, { pad: 20, crop: WIDE_CROP })!
  return { cine: new Cinema(port), sets, port, wide, state }
}
const close = (keys: string[], at: number, ms: number): Shot => ({ shot: 'close', keys, at, ms })

test('holds the wide shot until playback starts', () => {
  const { cine, sets, wide } = setup()
  cine.update(0, false)
  cine.update(16, false)
  expect(sets).toEqual([wide, wide])
})

test('a close shot lands on its target when its time is up', () => {
  const { cine, sets } = setup()
  cine.update(0, true)
  cine.play([close(['Mandant:M002'], 0, 1000)], 0)
  cine.update(1000, true)
  const want = fitCamera([{ x: 0, y: 0 }], safeArea(view.w, view.h), view, { minSpan: 420 })!
  const got = sets[sets.length - 1]
  expect(got.zoom).toBeCloseTo(want.zoom)
  expect(got.x).toBeCloseTo(want.x)
  expect(got.y).toBeCloseTo(want.y)
})

test('a shot waits for its start time', () => {
  const { cine, sets } = setup()
  cine.update(0, true)
  cine.play([{ shot: 'fit', keys: ['Mandant:M002'], at: 1700, ms: 100 }], 0)
  const before = sets.length
  cine.update(1000, true)
  expect(sets.length).toBe(before)
})

test('a move halfway is halfway in log-zoom', () => {
  const { cine, sets, port } = setup()
  cine.update(0, true)
  const from = port.get()
  cine.play([close(['Mandant:M002'], 0, 1000)], 0)
  cine.update(500, true)
  const to = fitCamera([{ x: 0, y: 0 }], safeArea(view.w, view.h), view, { minSpan: 420 })!
  expect(sets[sets.length - 1].zoom).toBeCloseTo(lerpCamera(from, to, easeInOut(0.5)).zoom)
})

test('a shot with no positioned nodes is skipped', () => {
  const { cine, sets, port } = setup()
  cine.update(0, true)
  const before = sets.length, cam = port.get()
  cine.play([close(['Interaction:new'], 0, 1000)], 0)
  cine.update(1000, true)
  cine.update(2000, true)
  expect(sets.length).toBe(before)
  expect(port.get()).toEqual(cam)
})

test('snap cancels a running move', () => {
  const { cine, sets, wide } = setup()
  cine.update(0, true)
  cine.play([close(['Mandant:M002'], 0, 4000)], 0)
  cine.update(2000, true)
  cine.snap({ shot: 'wide', at: 0, ms: 0 })
  cine.update(6000, true)
  expect(sets[sets.length - 1]).toEqual(wide)
})

test('drifts back to wide after 9 quiet seconds while playing', () => {
  const { cine, sets, wide } = setup()
  cine.update(0, true)
  cine.play([close(['Mandant:M002'], 0, 1000)], 0)
  cine.update(1000, true)
  const afterMove = sets.length
  cine.update(10001, true)
  cine.update(15001, true)
  expect(sets.length).toBeGreaterThan(afterMove)
  expect(sets[sets.length - 1].zoom).toBeCloseTo(wide.zoom)
  expect(sets[sets.length - 1].x).toBeCloseTo(wide.x)
  expect(sets[sets.length - 1].y).toBeCloseTo(wide.y)
})

test('a paused replay never drifts', () => {
  const { cine, sets } = setup()
  cine.update(0, true)
  cine.play([close(['Mandant:M002'], 0, 1000)], 0)
  cine.update(1000, true)
  const afterMove = sets.length
  cine.update(10001, false)
  cine.update(15001, false)
  expect(sets.length).toBe(afterMove)
})

const closeCam = () => fitCamera([{ x: 0, y: 0 }], safeArea(view.w, view.h), view, { minSpan: 420 })!
const near = (a: Cam, b: Cam) => { expect(a.zoom).toBeCloseTo(b.zoom); expect(a.x).toBeCloseTo(b.x); expect(a.y).toBeCloseTo(b.y) }

test('a seek snap made before any node has a position lands as soon as positions exist', () => {
  const { cine, sets, state } = setup()
  state.ready = false
  cine.update(0, false)
  cine.snap(close(['Mandant:M002'], 0, 0))
  expect(sets.length).toBe(0)
  state.ready = true
  cine.update(16, true)
  near(sets[sets.length - 1], closeCam())
})

test('a snap while paused survives the first playing frame', () => {
  const { cine, sets } = setup()
  cine.update(0, false)
  cine.snap(close(['Mandant:M002'], 0, 0))
  cine.update(100, true)
  near(sets[sets.length - 1], closeCam())
})

test('a shot played in the same frame as the first playing update still runs to its target', () => {
  const { cine, sets } = setup()
  cine.update(0, false)
  cine.play([close(['Mandant:M002'], 0, 1000)], 500)
  cine.update(500, true)
  cine.update(1500, true)
  near(sets[sets.length - 1], closeCam())
})

test('a long pause does not count as quiet time', () => {
  const { cine, sets } = setup()
  cine.update(0, true)
  cine.play([close(['Mandant:M002'], 0, 1000)], 0)
  cine.update(1000, true)
  for (let t = 2000; t <= 20000; t += 2000) cine.update(t, false)
  const n = sets.length
  cine.update(20001, true)
  cine.update(28999, true)
  expect(sets.length).toBe(n)
  cine.update(29000, true) // the drift move starts here and sets its first frame on the next update
  cine.update(29016, true)
  expect(sets.length).toBeGreaterThan(n)
})

test('snap drops shots still pending, so an old event\u2019s shots never fire after a skip', () => {
  const { cine, sets, wide } = setup()
  cine.update(0, true)
  cine.play([close(['Paragraph:9'], 2000, 1000)], 0)
  cine.snap({ shot: 'wide', at: 0, ms: 0 })
  cine.update(1, true)
  cine.update(3500, true)
  expect(sets.every((c) => c.zoom === wide.zoom && c.x === wide.x && c.y === wide.y)).toBe(true)
})
