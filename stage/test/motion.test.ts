import { expect, test } from 'vitest'
import { overshoot, placeTags, tagInSafeArea, tagVisible, taggableKeys, toScreen } from '../src/motion'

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

test('a tag that would reach into the subtitle band is hidden', () => {
  // 1080p: the band starts at 700 px and a tag is 26 px tall
  expect(tagInSafeArea(674, { w: 1920, h: 1080 })).toBe(true)
  expect(tagInSafeArea(675, { w: 1920, h: 1080 })).toBe(false)
  // both scale with the screen height
  expect(tagInSafeArea(1348, { w: 3840, h: 2160 })).toBe(true)
  expect(tagInSafeArea(1349, { w: 3840, h: 2160 })).toBe(false)
})

// x is the tag's centre, y its top; rank compares left to right, higher first
const box = (key: string, x: number, y: number, rank: number[], w = 100, h = 26) => ({ key, x, y, w, h, rank })

test('of two overlapping tags, only the higher-ranked one is placed', () => {
  expect(placeTags([box('low', 0, 0, [0, 0, 20]), box('high', 30, 10, [0, 1, 20])])).toEqual(['high'])
})

test('tags that do not touch are all placed', () => {
  expect(placeTags([box('a', 0, 0, [0]), box('b', 0, 40, [0]), box('c', 200, 0, [0])]).sort()).toEqual(['a', 'b', 'c'])
})

test('rank compares its first entry before the later ones', () => {
  expect(placeTags([box('big', 0, 0, [0, 1, 90]), box('shown', 10, 0, [1, 0, 20])])).toEqual(['shown'])
})

test('a tag skipped for an overlap does not block a third tag', () => {
  const tags = [box('a', 0, 0, [3]), box('b', 80, 0, [2]), box('c', 160, 0, [1])]
  expect(placeTags(tags).sort()).toEqual(['a', 'c'])
})

test('a tag that would start under the latency bar is hidden', () => {
  // 1080p: the bar's band ends at 90 px
  expect(tagInSafeArea(90, { w: 1920, h: 1080 })).toBe(true)
  expect(tagInSafeArea(89, { w: 1920, h: 1080 })).toBe(false)
  expect(tagInSafeArea(179, { w: 3840, h: 2160 })).toBe(false)
})
