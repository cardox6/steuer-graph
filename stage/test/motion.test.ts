import { expect, test } from 'vitest'
import { overshoot, toScreen } from '../src/motion'

test('overshoot ends at 1 and goes past it on the way', () => {
  expect(overshoot(1)).toBeCloseTo(1)
  expect(Math.max(...[...Array(50)].map((_, i) => overshoot(i / 49)))).toBeGreaterThan(1)
})

test('toScreen puts the pan point in the middle', () =>
  expect(toScreen({ x: 10, y: 20 }, { x: 10, y: 20 }, 2, { w: 1920, h: 1080 })).toEqual({ x: 960, y: 540 }))

test('toScreen scales distance by zoom', () =>
  expect(toScreen({ x: 11, y: 20 }, { x: 10, y: 20 }, 2, { w: 1920, h: 1080 }).x).toBe(962))
