// The hop strip: where the time of one tool turn went, from measured numbers only.

import type { StageEvent } from './types'

export interface Hop {
  label: string
  /** Measured milliseconds, or null when nothing measured this hop. Never a guess, never 0 for "unknown". */
  ms: number | null
}

/** "azure (deployment gpt-realtime-mini)" → "Azure OpenAI · gpt-realtime-mini". */
export function providerLabel(provider: string | undefined): string {
  const m = (provider ?? '').match(/^(\w+)\s*\((?:deployment\s+)?([^)]*)\)/)
  if (!m) return provider || 'Realtime model'
  return `${m[1] === 'azure' ? 'Azure OpenAI' : m[1] === 'openai' ? 'OpenAI' : m[1]} · ${m[2]}`
}

/** The API route each voice tool calls (app/voice_routes.py), so parallel tools don't swap queries. */
const TOOL_ENDPOINT: Record<string, string> = {
  status_abfragen: 'status',
  letzte_anrufe_abfragen: 'status',
  fehlende_belege: 'missing',
  paragraph_erklaeren: 'why',
  anruf_protokollieren: 'interaction',
}

/** The hops of the tool call that ended at `toolDoneSeq`: model, tool, API + Cypher, Aura. */
export function hopsForTurn(events: StageEvent[], toolDoneSeq: number): Hop[] {
  const sorted = [...events].sort((a, b) => a.seq - b.seq)
  const done = sorted.find((e) => e.seq === toolDoneSeq && e.type === 'tool_done')
  const provider = sorted.find((e) => e.type === 'call_started')?.provider
  if (!done) return []
  const started = sorted.filter((e) => e.type === 'tool_started' && e.tool === done.tool && e.seq < done.seq).at(-1)
  const endpoint = done.tool ? TOOL_ENDPOINT[done.tool] : undefined
  const api = started
    ? sorted
        .filter((e) => (e.type === 'query' || e.type === 'node_written') && e.seq < done.seq && e.ts >= started.ts && e.ts <= done.ts)
        .filter((e) => !e.endpoint || !endpoint || e.endpoint === endpoint)
        .at(-1)
    : undefined
  const model = sorted.find((e) => e.type === 'model_metrics' && e.seq > done.seq)
  const num = (v: number | null | undefined) => (typeof v === 'number' ? v : null)
  return [
    { label: providerLabel(provider), ms: num(model?.ttft_ms) },
    { label: `Tool ${done.tool}`, ms: num(done.ms) },
    { label: 'API + Cypher', ms: num(api?.ms) },
    { label: 'Aura (server)', ms: num(api?.server_ms) },
  ]
}

/** Feeds events (in order) to a strip: a tool_done shows its turn; the model's timing fills in when it arrives. */
export function hopTracker(strip: HopStrip) {
  let seen: StageEvent[] = []
  let turn: number | null = null
  let modelShown = false
  return {
    push(ev: StageEvent) {
      seen.push(ev)
      if (ev.type === 'tool_done') {
        turn = ev.seq
        modelShown = false
        strip.show(hopsForTurn(seen, turn))
      } else if (ev.type === 'model_metrics' && turn !== null && !modelShown) {
        const hops = hopsForTurn(seen, turn)
        if (hops[0]?.ms !== null) {
          modelShown = true
          strip.show(hops)
        }
      }
    },
    reset() {
      seen = []
      turn = null
      strip.clear()
    },
  }
}

/** Renders the hops as chips; each chip lights, left to right, once its number exists. */
export class HopStrip {
  constructor(private el: HTMLElement) {}

  clear() {
    this.el.replaceChildren()
  }

  show(hops: Hop[]) {
    const chips: HTMLElement[] = []
    this.el.replaceChildren(
      ...hops.flatMap((h, i) => {
        const chip = document.createElement('div')
        chip.className = 'hop'
        const label = document.createElement('span')
        label.className = 'label'
        label.textContent = h.label
        chip.append(label)
        if (h.ms !== null) {
          const ms = document.createElement('span')
          ms.className = 'ms'
          ms.textContent = `${Math.round(h.ms)} ms`
          chip.append(ms)
        }
        chips.push(chip)
        if (i === 0) return [chip]
        const arrow = document.createElement('span')
        arrow.className = 'hop-arrow'
        arrow.textContent = '→'
        return [arrow, chip]
      }),
    )
    hops.forEach((h, i) => {
      if (h.ms !== null) setTimeout(() => chips[i].classList.add('on'), 60 + i * 180)
    })
  }
}
