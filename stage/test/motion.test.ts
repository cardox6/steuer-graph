import { expect, test } from 'vitest'
import { overshoot, tagVisible, taggableKeys, toScreen } from '../src/motion'

test('overshoot ends at 1 and goes past it on the way', () => {
  expect(overshoot(1)).toBeCloseTo(1)
  expect(Math.max(...[...Array(50)].map((_, i) => overshoot(i / 49)))).toBeGreaterThan(1)
})

test('toScreen puts the pan point in the middle', () =>
  expect(toScreen({ x: 10, y: 20 }, { x: 10, y: 20 }, 2, { w: 1920, h: 1080 })).toEqual({ x: 960, y: 540 }))

test('toScreen scales distance by zoom', () =>
  expect(toScreen({ x: 11, y: 20 }, { x: 10, y: 20 }, 2, { w: 1920, h: 1080 }).x).toBe(962))

test('story nodes get a tag once they are big enough', () => {
  expect(tagVisible('Mandant', false, 18)).toBe(true)
  expect(tagVisible('Mandant', false, 17.9)).toBe(false)
})

test('paragraphs get a tag only when lit', () => {
  expect(tagVisible('Paragraph', false, 40)).toBe(false)
  expect(tagVisible('Paragraph', true, 40)).toBe(true)
})

test('a pending key gets no tag; a revealed key does', () => {
  const keys = ['a', 'b', 'c']
  expect(taggableKeys(keys, new Set(['b']))).toEqual(['a', 'c'])
  expect(taggableKeys(keys, new Set())).toEqual(['a', 'b', 'c'])
})
