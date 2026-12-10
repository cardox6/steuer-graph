import { expect, test } from 'vitest'
import { activeLines } from '../src/subtitles'
import type { SubtitleLine } from '../src/types'

test('a line shows from its start to its end', () => {
  const l: SubtitleLine[] = [{ who: 'lena', start: 1, end: 4, de: 'a', en: 'b' }]
  expect(activeLines(l, 0.9)).toEqual([])
  expect(activeLines(l, 2)).toEqual(l)
  expect(activeLines(l, 4.01)).toEqual([])
})

test('overlapping lines both show, in start order', () => {
  const a: SubtitleLine = { who: 'jonas', start: 1, end: 3, de: 'a', en: 'a' }
  const b: SubtitleLine = { who: 'lena', start: 2.5, end: 5, de: 'b', en: 'b' }
  expect(activeLines([b, a], 2.7)).toEqual([a, b])
})
