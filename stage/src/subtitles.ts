// Bilingual subtitles on the call clock: German on top, English below.

import type { SubtitleLine } from './types'

/** Lines on screen at call time `t` (seconds), oldest first. */
export function activeLines(lines: SubtitleLine[], t: number): SubtitleLine[] {
  return lines.filter((l) => l.start <= t && t <= l.end).sort((a, b) => a.start - b.start)
}

/** Draws the active lines into `el`; only touches the DOM when the set changes. */
export class Subtitles {
  private shown = ''

  constructor(private el: HTMLElement, private lines: SubtitleLine[]) {}

  render(t: number) {
    const now = activeLines(this.lines, t)
    const key = now.map((l) => `${l.start}|${l.who}`).join(',')
    if (key === this.shown) return
    this.shown = key
    this.el.replaceChildren(
      ...now.map((l) => {
        // Colours live in style.css (.sub.jonas / .sub.lena: Jonas #4f8cff, Lena #2fd4e6).
        const block = document.createElement('div')
        block.className = `sub ${l.who}`
        const dot = document.createElement('span')
        dot.className = 'dot'
        const text = document.createElement('div')
        const de = document.createElement('div')
        de.className = 'de'
        de.textContent = l.de
        const en = document.createElement('div')
        en.className = 'en'
        en.textContent = l.en
        text.append(de, en)
        block.append(dot, text)
        return block
      }),
    )
    this.el.style.display = now.length ? 'block' : 'none'
  }
}
