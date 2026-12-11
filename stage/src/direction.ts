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

/** Complaints about cues that name nodes or events the call never had. Empty means valid. */
export function validateDirection(dir: Direction, known: Set<string>, seqs: Set<number>): string[] {
  const out: string[] = []
  const check = (seq: number, keys: string[]) => {
    if (!seqs.has(seq)) out.push(`no event with seq ${seq}`)
    for (const key of keys) if (!known.has(key)) out.push(`shot at seq ${seq} names ${key}, which this call never had`)
  }
  for (const cue of dir.shots ?? []) check(cue.seq, cue.list.flatMap((s) => s.keys ?? []))
  for (const cue of dir.camera ?? []) check(cue.seq, cue.fit)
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
