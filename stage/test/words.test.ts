import { expect, test } from 'vitest'
import { direct, initialState } from '../src/director'
import { aliases, flashTimes, fold, germanNumber, scheduleFlashes, spokenHits } from '../src/words'
import type { StageEvent, StageNode, SubtitleLine } from '../src/types'

const B004: StageNode = { key: 'Beleg:B004', label: 'Beleg', caption: 'Handwerkerrechnung' }
const P9: StageNode = { key: 'Paragraph:9', label: 'Paragraph', caption: '§ 9' }
const P35a: StageNode = { key: 'Paragraph:35a', label: 'Paragraph', caption: '§ 35a', kurzname: 'Handwerker- und haushaltsnahe Leistungen' }
const FR06: StageNode = { key: 'Frist:FR06', label: 'Frist', caption: 'Belege an Kanzlei · 15.01.2027' }

test('umlaut spellings fold alike', () => expect(fold('Brückner')).toBe(fold('Brueckner')))

test('german numbers', () =>
  expect([9, 19, 35, 32].map(germanNumber)).toEqual(['neun', 'neunzehn', 'fünfunddreißig', 'zweiunddreißig']))

test('german numbers at the edges', () => expect([1, 21, 70, 99].map(germanNumber)).toEqual(['eins', 'einundzwanzig', 'siebzig', 'neunundneunzig']))

test('a receipt named in the line is hit', () =>
  expect(spokenHits('Es fehlt noch die Handwerkerrechnung.', [B004]).map((h) => h.key)).toEqual(['Beleg:B004']))

test('paragraph thirty-five a is hit', () =>
  expect(spokenHits('Nach Paragraph fünfunddreißig a EStG', [P9, P35a]).map((h) => h.key)).toEqual(['Paragraph:35a']))

test('a transcript with digits or the section sign hits too', () => {
  expect(spokenHits('Nach § 35a EStG', [P35a]).map((h) => h.key)).toEqual(['Paragraph:35a'])
  expect(spokenHits('Paragraf 9 gilt auch', [P9]).map((h) => h.key)).toEqual(['Paragraph:9'])
})

test('the short name of a paragraph is hit', () =>
  expect(spokenHits('Das sind haushaltsnahe Leistungen, genauer Handwerker- und haushaltsnahe Leistungen.', [P35a]).map((h) => h.key)).toEqual(['Paragraph:35a']))

test('nineteen does not light nine', () => expect(spokenHits('Paragraph neunzehn', [P9])).toEqual([]))

test('a deadline is hit by its month', () => {
  expect(aliases(FR06)).toContain('januar')
  expect(spokenHits('Bitte bis Mitte Januar.', [FR06]).map((h) => h.key)).toEqual(['Frist:FR06'])
})

test('flash time follows the word position', () =>
  expect(flashTimes('abcdefghij', 10, 20, [{ key: 'k', index: 5 }])).toEqual([{ key: 'k', t: 15 }]))

const snap = { nodes: [B004, P9, P35a, FR06, { key: 'Mandant:M002', label: 'Mandant', caption: 'Jonas Brückner' }], rels: [] }
const query = { type: 'query', seq: 1, t: 1, nodes: ['Mandant:M002', 'Beleg:B004'], rels: [], states: {} } as unknown as StageEvent
const said = { type: 'agent_said', seq: 2, t: 6, text: 'Die Handwerkerrechnung fehlt noch.' } as unknown as StageEvent

test('live: a word flashes a node the last query named', () => {
  const s = initialState(snap)
  direct(s, query)
  expect(direct(s, said)).toEqual([{ kind: 'flash', key: 'Beleg:B004' }])
})

test('a node no query named never flashes', () => {
  const s = initialState(snap)
  expect(direct(s, said)).toEqual([])
})

test('replay mode leaves words to the schedule', () => {
  const s = initialState(snap, undefined, { liveWords: false })
  direct(s, query)
  expect(direct(s, said)).toEqual([])
})

test('replay schedules flashes inside the subtitle line', () => {
  const lines: SubtitleLine[] = [{ who: 'lena', start: 2, end: 5.5, de: said.text!, en: '' }]
  const [f] = scheduleFlashes([query, said], lines, snap.nodes)
  expect(f.key).toBe('Beleg:B004')
  expect(f.t).toBeGreaterThan(2)
  expect(f.t).toBeLessThan(3)
})
