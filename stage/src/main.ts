import './style.css'
import { liveSource } from './sources'
import { Stage } from './stage'
import type { Snapshot, StageEvent } from './types'

const $ = (id: string) => document.getElementById(id)!

async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`)
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r.json() as Promise<T>
}

/** Rehearsal view: current graph, events as they happen, raw transcript in small grey text. */
async function live(stage: Stage) {
  stage.load(await getJson<Snapshot>('/graph'))
  $('hud').textContent = 'live · connecting'
  liveSource(
    (ev: StageEvent) => {
      if (ev.type === 'call_started') getJson<Snapshot>('/graph').then((g) => stage.load(g))
      stage.handle(ev)
      if ((ev.type === 'user_said' || ev.type === 'agent_said') && ev.text) {
        const line = document.createElement('div')
        line.textContent = `${ev.type === 'user_said' ? 'Anrufer' : 'Lena'}: ${ev.text}`
        $('raw').append(line)
        while ($('raw').childElementCount > 4) $('raw').firstElementChild!.remove()
      }
    },
    (ok) => ($('hud').textContent = ok ? 'live' : 'live · reconnecting'),
  )
}

const stage = new Stage($('graph'), $('overlay') as HTMLCanvasElement)
;(window as any).stage = stage // for inspection in devtools
live(stage).catch((e) => {
  $('banner').textContent = String(e)
  $('banner').style.display = 'block'
})
