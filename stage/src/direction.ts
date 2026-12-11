// Optional per-call direction (stage/direction/<call>.json): where the camera looks, and when.
//
// Direction is framing only. It replaces the camera shots of an event; it never
// adds, removes or changes any other effect, so everything that lights up still
// comes from a real event.

import { CAMERA_MS } from './director'
import { QUIET_MS, ruleShots, type Shot } from './shots'
import type { StageEvent } from './types'

export interface CameraCue {
  seq: number
  fit: string[]
  ms?: number
}

export interface ShotCue {
  seq: number
  list: Shot[]
}

export interface Direction {
  /** Call id whose last statuses this replay starts from (call 2 starts where call 1 left off). */
  carry_status_from?: string
  /** Call-clock second the replay starts at. */
  start_at?: number
  /** Per-event shot lists that replace the rule shots. */
  shots?: ShotCue[]
  /** Legacy format: one fit shot per event. */
  camera?: CameraCue[]
}

/** What the camera does for one event: a shot cue, else a legacy camera cue, else the rule shots. */
export function shotsFor(ev: StageEvent, dir: Direction): Shot[] {
  const cue = dir.shots?.find((c) => c.seq === ev.seq)
  if (cue) return cue.list
  const old = dir.camera?.find((c) => c.seq === ev.seq)
  if (old) return [{ shot: 'fit', keys: old.fit, at: 0, ms: old.ms ?? CAMERA_MS }]
  return ruleShots(ev)
}

const SHOTS = ['wide', 'close', 'fit']
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)
const isStrings = (v: unknown): v is string[] => Array.isArray(v) && v.every((k) => typeof k === 'string')

/** Complaints about cues that are malformed or name nodes or events the call never had. Empty means valid. */
export function validateDirection(dir: Direction, known: Set<string>, seqs: Set<number>): string[] {
  const out: string[] = []
  const names = (seq: number, keys: string[]) => {
    for (const key of keys) if (!known.has(key)) out.push(`shot at seq ${seq} names ${key}, which this call never had`)
  }
  const cues = (value: unknown, what: string): Record<string, any>[] => {
    if (value === undefined) return []
    if (!Array.isArray(value)) { out.push(`${what} must be an array`); return [] }
    return value.filter((c) => (c && typeof c === 'object') || (out.push(`a ${what} cue must be an object`), false))
  }
  const seen = (list: Record<string, any>[], what: string) => {
    const done = new Set<number>()
    for (const c of list) {
      if (!isNum(c.seq)) { out.push(`a ${what} cue needs a numeric seq`); continue }
      if (done.has(c.seq)) out.push(`two ${what} cues for seq ${c.seq}`)
      done.add(c.seq)
      if (!seqs.has(c.seq)) out.push(`no event with seq ${c.seq}`)
    }
  }
  const shotCues = cues(dir.shots, 'shots')
  const cameraCues = cues(dir.camera, 'camera')
  seen(shotCues, 'shot')
  seen(cameraCues, 'camera')
  for (const cue of shotCues) {
    if (!isNum(cue.seq)) continue
    if (!Array.isArray(cue.list)) { out.push(`shot cue at seq ${cue.seq} needs a list array`); continue }
    cue.list.forEach((s: any, i: number) => {
      const at = `shot ${i + 1} at seq ${cue.seq}`
      if (!s || typeof s !== 'object') return void out.push(`${at} must be an object`)
      if (!SHOTS.includes(s.shot)) out.push(`${at} has shot ${JSON.stringify(s.shot)}; use wide, close or fit`)
      if (!isNum(s.at) || s.at < 0) out.push(`${at} needs at (ms), a number from 0`)
      if (!isNum(s.ms) || s.ms < 0) out.push(`${at} needs ms, a number from 0`)
      if (s.span !== undefined && (!isNum(s.span) || s.span <= 0)) out.push(`${at} has a span that is not a number above 0`)
      if (s.keys !== undefined && !isStrings(s.keys)) out.push(`${at} needs keys as an array of strings`)
      else if ((s.shot === 'close' || s.shot === 'fit') && !(s.keys?.length > 0)) out.push(`${at} is ${s.shot}, so it needs keys`)
      else names(cue.seq, s.keys ?? [])
    })
  }
  for (const cue of cameraCues) {
    if (!isNum(cue.seq)) continue
    if (!isStrings(cue.fit)) { out.push(`camera cue at seq ${cue.seq} needs fit as an array of strings`); continue }
    if (cue.ms !== undefined && (!isNum(cue.ms) || cue.ms < 0)) out.push(`camera cue at seq ${cue.seq} has ms that is not a number from 0`)
    names(cue.seq, cue.fit)
  }
  return out
}

/** The shot the camera rests in at call-clock second t: the last shot played, or wide after a quiet spell. */
export function settledShot(events: StageEvent[], t: number, dir: Direction): Shot {
  const wide: Shot = { shot: 'wide', at: 0, ms: 0 }
  const played = events.filter((e) => e.t <= t).sort((a, b) => a.seq - b.seq)
  for (let i = played.length - 1; i >= 0; i--) {
    const list = shotsFor(played[i], dir)
    const last = list[list.length - 1]
    if (!last) continue
    const end = played[i].t + (last.at + last.ms) / 1000
    return t - end > QUIET_MS / 1000 ? wide : { ...last, at: 0, ms: 0 }
  }
  return wide
}

/** The last status each node had in an earlier call's query events. */
export function carriedStatus(prevEvents: StageEvent[]): Map<string, string> {
  const out = new Map<string, string>()
  for (const ev of prevEvents) {
    if (ev.type !== 'query') continue
    for (const [key, status] of Object.entries(ev.states ?? {})) out.set(key, status)
  }
  return out
}
