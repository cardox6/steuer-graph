// When Lena names a node the last query returned, that node flashes.
//
// Honesty: the node comes from a real query and the word from her real line.
// Realtime gives no word timestamps, so only the moment inside the line is
// estimated, from where the word sits in it.

import type { StageEvent, StageNode, SubtitleLine } from './types'

const MONTHS = ['januar', 'februar', 'marz', 'april', 'mai', 'juni', 'juli', 'august', 'september', 'oktober', 'november', 'dezember']

/** Like app/queries._fold (lowercase, umlauts, ß, ae/oe/ue), plus § and "Paragraf" read as "paragraph" and punctuation as spaces. */
export function fold(s: string): string {
  let t = s.toLowerCase().replace(/§/g, ' paragraph ')
  for (const [a, b] of [['ä', 'a'], ['ö', 'o'], ['ü', 'u'], ['ß', 'ss'], ['ae', 'a'], ['oe', 'o'], ['ue', 'u']]) t = t.split(a).join(b)
  t = t.replace(/paragraf\b/g, 'paragraph')
  return t.replace(/[^\p{L}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim()
}

const UNITS = ['', 'eins', 'zwei', 'drei', 'vier', 'fünf', 'sechs', 'sieben', 'acht', 'neun']
const TEENS = ['zehn', 'elf', 'zwölf', 'dreizehn', 'vierzehn', 'fünfzehn', 'sechzehn', 'siebzehn', 'achtzehn', 'neunzehn']
const TENS = ['', '', 'zwanzig', 'dreißig', 'vierzig', 'fünfzig', 'sechzig', 'siebzig', 'achtzig', 'neunzig']

/** 1–99 as a German word: 35 → "fünfunddreißig". */
export function germanNumber(n: number): string {
  if (n < 10) return UNITS[n]
  if (n < 20) return TEENS[n - 10]
  const unit = n % 10
  return unit ? `${unit === 1 ? 'ein' : UNITS[unit]}und${TENS[Math.floor(n / 10)]}` : TENS[Math.floor(n / 10)]
}

/** The folded words Lena would use for a node. Only Belege, Fristen and Paragraphen have any. */
export function aliases(node: StageNode, kurzname = node.kurzname): string[] {
  if (node.label === 'Beleg') return [fold(node.caption)]
  if (node.label === 'Frist') {
    const m = node.caption.match(/\b\d{2}\.(\d{2})\.\d{4}\b/)
    return m ? [MONTHS[Number(m[1]) - 1]] : []
  }
  if (node.label === 'Paragraph') {
    const m = node.key.slice('Paragraph:'.length).match(/^(\d+)([a-z]?)$/)
    if (!m) return kurzname ? [fold(kurzname)] : []
    const [, num, suffix] = m
    const out = [`paragraph ${germanNumber(Number(num))}${suffix ? ' ' + suffix : ''}`, `paragraph ${num}${suffix}`]
    if (suffix) out.push(`paragraph ${num} ${suffix}`)
    if (kurzname) out.push(kurzname)
    return out.map(fold)
  }
  return []
}

/** Whole-word hits of each candidate in the line, first hit per node, in line order. `index` is a position in `text`. */
export function spokenHits(text: string, candidates: StageNode[]): { key: string; index: number }[] {
  const folded = ` ${fold(text)} `
  const scale = text.length / Math.max(1, folded.length - 2)
  const hits: { key: string; index: number }[] = []
  for (const node of candidates) {
    const at = aliases(node)
      .filter(Boolean)
      .map((a) => folded.indexOf(` ${a} `))
      .filter((i) => i >= 0)
    if (at.length) hits.push({ key: node.key, index: Math.round(Math.min(...at) * scale) })
  }
  return hits.sort((a, b) => a.index - b.index)
}

/** When inside the line each hit is said, assuming an even pace. */
export function flashTimes(text: string, start: number, end: number, hits: { key: string; index: number }[]): { key: string; t: number }[] {
  return hits.map((h) => ({ key: h.key, t: start + (h.index / Math.max(1, text.length)) * (end - start) }))
}

/** For replay: every flash of the call, timed inside Lena's subtitle lines. Candidates are the nodes of the last query before each line. */
export function scheduleFlashes(events: StageEvent[], lines: SubtitleLine[], nodes: StageNode[]): { key: string; t: number }[] {
  const byKey = new Map(nodes.map((n) => [n.key, n]))
  const used = new Set<SubtitleLine>()
  let candidates: StageNode[] = []
  const out: { key: string; t: number }[] = []
  for (const ev of [...events].sort((a, b) => a.seq - b.seq)) {
    if (ev.type === 'query') candidates = (ev.nodes ?? []).map((k) => byKey.get(k)).filter((n): n is StageNode => !!n)
    if (ev.type === 'node_written' && ev.node) byKey.set(ev.node.key, ev.node)
    if (ev.type !== 'agent_said' || !ev.text) continue
    const line = lines.find((l) => l.who === 'lena' && !used.has(l) && l.de === ev.text)
    if (!line) continue
    used.add(line)
    out.push(...flashTimes(line.de, line.start, line.end, spokenHits(line.de, candidates)))
  }
  return out.sort((a, b) => a.t - b.t)
}
