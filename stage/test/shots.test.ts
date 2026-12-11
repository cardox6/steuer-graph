import { expect, test } from 'vitest'
import { fitCamera, lerpCamera, originOf, ruleShots, safeArea } from '../src/shots'
import { toScreen } from '../src/motion'

const view = { w: 1920, h: 1080 }
test('safe area at 1080p', () => expect(safeArea(1920, 1080)).toEqual({ top: 90, bottom: 700, left: 60, right: 1860 }))
test('safe area scales with height', () => expect(safeArea(3840, 2160)).toEqual({ top: 180, bottom: 1400, left: 120, right: 3720 }))
test('fit puts the box centre at the safe-area centre', () => {
  const cam = fitCamera([{ x: 0, y: 0 }, { x: 1000, y: 500 }], safeArea(1920, 1080), view, { pad: 0 })!
  expect(cam.zoom).toBeCloseTo(610 / 500)
  const c = toScreen({ x: 500, y: 250 }, { x: cam.x, y: cam.y }, cam.zoom, view)
  expect(c.x).toBeCloseTo(960); expect(c.y).toBeCloseTo(395)
})
test('a single node keeps the minimum span in view', () =>
  expect(fitCamera([{ x: 5, y: 5 }], safeArea(1920, 1080), view, { minSpan: 420 })!.zoom).toBeCloseTo(610 / 252))
test('zoom never exceeds 6', () =>
  expect(fitCamera([{ x: 5, y: 5 }], safeArea(1920, 1080), view, { pad: 0 })!.zoom).toBe(6))
test('crop zooms in without moving the centre', () => {
  const area = safeArea(1920, 1080), pts = [{ x: 0, y: 0 }, { x: 1000, y: 500 }]
  const a = fitCamera(pts, area, view, { pad: 0 })!, b = fitCamera(pts, area, view, { pad: 0, crop: 1.3 })!
  expect(b.zoom).toBeCloseTo(a.zoom * 1.3)
  expect(toScreen({ x: 500, y: 250 }, { x: b.x, y: b.y }, b.zoom, view).y).toBeCloseTo(395)
})
test('no points, no camera', () => expect(fitCamera([], safeArea(1920, 1080), view)).toBeNull())
test('zoom interpolates geometrically', () => {
  const c = lerpCamera({ zoom: 1, x: 0, y: 0 }, { zoom: 4, x: 10, y: 20 }, 0.5)
  expect(c.zoom).toBeCloseTo(2); expect(c.x).toBe(5); expect(c.y).toBe(10)
})
test('a law lookup starts at its paragraph', () =>
  expect(originOf({ type: 'query', endpoint: 'why', params: { paragraph: '9' }, nodes: ['Mandant:M002', 'Paragraph:9'] } as any)).toBe('Paragraph:9'))
test('a non-why lookup with a paragraph param still starts at the client', () =>
  expect(originOf({ type: 'query', endpoint: 'status', params: { paragraph: '9' }, nodes: ['Paragraph:9', 'Mandant:M002'] } as any)).toBe('Mandant:M002'))
test('other lookups start at the client', () =>
  expect(originOf({ type: 'query', endpoint: 'status', nodes: ['Fall:F1', 'Mandant:M002'] } as any)).toBe('Mandant:M002'))
test('a query pushes in, then pulls out to everything it found', () =>
  expect(ruleShots({ type: 'query', endpoint: 'status', nodes: ['Mandant:M002', 'Fall:F1'] } as any)).toEqual([
    { shot: 'close', keys: ['Mandant:M002'], span: 420, at: 0, ms: 1300 },
    { shot: 'fit', keys: ['Mandant:M002', 'Fall:F1'], span: 300, at: 1700, ms: 2600 },
  ]))
test('a written node gets a close shot with its neighbours', () =>
  expect(ruleShots({ type: 'node_written', node: { key: 'Interaction:I9' }, rels: [['Mandant:M002', 'HATTE', 'Interaction:I9']] } as any)).toEqual([
    { shot: 'close', keys: ['Interaction:I9', 'Mandant:M002'], span: 520, at: 0, ms: 1600 },
  ]))
test('hanging up pulls back slowly to wide', () =>
  expect(ruleShots({ type: 'call_ended' } as any)).toEqual([{ shot: 'wide', at: 2500, ms: 7000 }]))
test('other events move nothing', () => expect(ruleShots({ type: 'agent_said', text: 'x' } as any)).toEqual([]))
