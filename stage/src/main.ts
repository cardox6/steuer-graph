import './style.css'
import { Cinema } from './cinema'
import { carriedStatus, settledShot, shotsFor, validateDirection, type Direction } from './direction'
import { HopStrip, hopTracker } from './hops'
import type { Point } from './motion'
import { ReplayClock, dueEvents, notices } from './replay'
import { holdUntilLoaded } from './live'
import { liveSource } from './sources'
import { Stage } from './stage'
import { Subtitles } from './subtitles'
import { scheduleFlashes } from './words'
import type { Effect, Snapshot, StageEvent, SubtitleLine } from './types'

const $ = (id: string) => document.getElementById(id)!

async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`)
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r.json() as Promise<T>
}

/** JSON that may not exist: null on 404 (or on Vite's index.html fallback). */
async function maybeJson<T>(url: string): Promise<T | null> {
  const r = await fetch(url)
  if (!r.ok || !(r.headers.get('content-type') ?? '').includes('json')) return null
  return r.json() as Promise<T>
}

/** Messages that stay on screen (e.g. "no audio"); `flash` shows one more for a moment without replacing them. */
const persistent: string[] = []
function showBanner(extra?: string) {
  const lines = extra ? [...persistent, extra] : persistent
  $('banner').replaceChildren(...lines.map((l) => Object.assign(document.createElement('div'), { textContent: l })))
  $('banner').style.display = lines.length ? 'block' : 'none'
}
function banner(text: string) {
  persistent.push(text)
  showBanner()
}
function flash(text: string) {
  showBanner(text)
  setTimeout(() => showBanner(), 2500)
}

/** Rehearsal view: current graph, events as they happen, raw transcript in small grey text. */
async function live(stage: Stage) {
  stage.load(await getJson<Snapshot>('/graph'))
  $('hud').textContent = 'live · connecting'
  const hops = hopTracker(new HopStrip($('hops')))
  const handle = (ev: StageEvent) => {
    if (ev.type === 'call_started') hops.reset()
    stage.handle(ev)
    hops.push(ev)
    if ((ev.type === 'user_said' || ev.type === 'agent_said') && ev.text) {
      const line = document.createElement('div')
      line.textContent = `${ev.type === 'user_said' ? 'Anrufer' : 'Lena'}: ${ev.text}`
      $('raw').append(line)
      while ($('raw').childElementCount > 4) $('raw').firstElementChild!.remove()
    }
  }
  // A new call reloads the graph; its events wait for that graph, so the reload never wipes them.
  liveSource(
    holdUntilLoaded(() => getJson<Snapshot>('/graph'), (g) => stage.load(g), handle),
    (ok) => ($('hud').textContent = ok ? 'live' : 'live · reconnecting'),
  )
}

interface CallInfo {
  call: string
  started_ts: number
  audio_started_ts: number | null
}

/** The recorded call, in sync with its audio. Space plays; see the key table in docs/STAGE.md. */
async function replay(stage: Stage, call: string) {
  const enc = encodeURIComponent(call)
  const [info, snapshot, events, lines, saved, dir] = await Promise.all([
    getJson<CallInfo>(`/calls/${enc}`),
    getJson<Snapshot>(`/calls/${enc}/graph`),
    getJson<StageEvent[]>(`/calls/${enc}/events`),
    maybeJson<SubtitleLine[]>(`/api/calls/${enc}/subtitles`),
    maybeJson<Record<string, Point>>(`/api/calls/${enc}/positions`),
    maybeJson<Direction>(`/direction/${enc}.json`),
  ])
  let direction: Direction = dir ?? {}
  const known = new Set([...snapshot.nodes.map((n) => n.key), ...events.flatMap((e) => (e.type === 'node_written' && e.node ? [e.node.key] : []))])
  const complaints = (() => {
    try { return validateDirection(direction, known, new Set(events.map((e) => e.seq))) }
    catch (e) { return [`direction file unreadable: ${e instanceof Error ? e.message : String(e)}`] }
  })()
  if (complaints.length > 0) {
    for (const c of complaints) banner(c)
    // framing only: drop every cue so no override runs
    direction = { carry_status_from: direction.carry_status_from, start_at: direction.start_at }
  }
  const carried = direction.carry_status_from
    ? carriedStatus(await getJson<StageEvent[]>(`/calls/${encodeURIComponent(direction.carry_status_from)}/events`))
    : undefined

  let audio: HTMLAudioElement | null = null
  if (info.audio_started_ts != null) {
    audio = new Audio(`/api/calls/${enc}/audio`)
    audio.preload = 'auto'
  }
  const clock = new ReplayClock(audio, info.audio_started_ts != null ? info.audio_started_ts - info.started_ts : 0)
  const subs = new Subtitles($('subs'), lines ?? [])
  for (const n of notices({ audio: audio !== null, subtitles: lines !== null })) banner(n)
  $('raw').classList.add('hidden')

  // The camera operator owns all framing; the stage's own camera effects are dropped.
  const adjust = (fx: Effect[]) => fx.filter((e) => e.kind !== 'camera')
  const graphEl = $('graph')
  const cine = new Cinema({
    get: () => ({ zoom: stage.graph.nvl.getScale(), x: stage.graph.nvl.getPan().x, y: stage.graph.nvl.getPan().y }),
    set: (c) => stage.graph.nvl.setZoomAndPan(c.zoom, c.x, c.y),
    points: (keys) => keys.map((k) => stage.graph.view.position(k)).filter((p): p is Point => !!p),
    allKeys: () => Object.keys(stage.graph.positions()),
    view: () => ({ w: graphEl.clientWidth, h: graphEl.clientHeight }),
  })
  // Lena's words flash nodes at their estimated moment inside her subtitle line (see words.ts).
  const flashes = scheduleFlashes(events, lines ?? [], snapshot.nodes)
  let positions = saved ?? undefined
  let last = 0
  const hops = hopTracker(new HopStrip($('hops')))

  /** Rebuild the view at call time t: fresh state from the snapshot, every earlier event applied without animation. */
  const rebuild = (t: number) => {
    // merge: a graph that has not laid out yet reports no positions, and that must not erase the known ones
    if (stage.graph) positions = { ...positions, ...stage.graph.positions() }
    stage.load(snapshot, { positions, carried, liveWords: false })
    hops.reset()
    for (const ev of events.filter((e) => e.t <= t).sort((a, b) => a.seq - b.seq)) {
      stage.handle(ev, true, adjust)
      hops.push(ev)
    }
    cine.snap(settledShot(events, t, direction))
    last = t
  }

  const seek = (t: number) => {
    clock.seek(Math.max(0, t))
    rebuild(clock.time())
  }

  stage.load(snapshot, { positions, carried, liveWords: false })
  if (direction.start_at) seek(direction.start_at)

  const frame = () => {
    const t = clock.time()
    if (t < last) rebuild(t)
    else if (t - last > 1) {
      // a jump forward (arrow key, tab woke up): catch up without a burst of animation
      for (const ev of dueEvents(events, last, t)) {
        stage.handle(ev, true, adjust)
        hops.push(ev)
      }
      cine.snap(settledShot(events, t, direction))
      last = t
    } else {
      for (const ev of dueEvents(events, last, t)) {
        stage.handle(ev, false, adjust)
        const shots = shotsFor(ev, direction)
        if (shots.length > 0) cine.play(shots, performance.now())
        hops.push(ev)
      }
      for (const f of flashes) if (f.t > last && f.t <= t) stage.apply({ kind: 'flash', key: f.key })
      last = t
    }
    cine.update(performance.now(), clock.playing)
    subs.render(t)
    $('hud').textContent = `replay · ${call} · ${t.toFixed(1)} s · ${clock.playing ? 'playing' : 'paused — Space plays'}`
    requestAnimationFrame(frame)
  }
  requestAnimationFrame(frame)

  window.addEventListener('keydown', async (k) => {
    if (k.code === 'Space') {
      k.preventDefault()
      clock.playing ? clock.pause() : clock.play()
    } else if (k.key === 'r' || k.key === 'R') seek(direction.start_at ?? 0)
    else if (k.key === 'ArrowLeft') seek(clock.time() - 5)
    else if (k.key === 'ArrowRight') clock.seek(clock.time() + 5)
    else if (k.key === 'h' || k.key === 'H') $('hud').classList.toggle('hidden')
    else if (k.key === 'p' || k.key === 'P') {
      const r = await fetch(`/api/calls/${enc}/positions`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(stage.graph.positions()),
      })
      flash(r.ok ? 'layout saved — reload to check it comes back' : `saving layout failed: ${r.status}`)
    }
  })
}

const stage = new Stage($('graph'), $('overlay') as HTMLCanvasElement)
;(window as any).stage = stage // for inspection in devtools
const call = new URLSearchParams(location.search).get('call')
;(call ? replay(stage, call) : live(stage)).catch((e) => banner(String(e)))
