// Optional per-call direction (stage/direction/<call>.json): where the camera looks, and when.
//
// Direction is framing only. It may move or add a camera effect; it never adds,
// removes or changes any other effect, so everything that lights up still comes
// from a real event.

import { CAMERA_MS } from './director'
import type { Effect, StageEvent } from './types'

export interface CameraCue {
  seq: number
  fit: string[]
  ms?: number
}

export interface Direction {
  /** Call id whose last statuses this replay starts from (call 2 starts where call 1 left off). */
  carry_status_from?: string
  /** Call-clock second the replay starts at. */
  start_at?: number
  camera?: CameraCue[]
}

export function applyDirection(effects: Effect[], ev: StageEvent, dir: Direction): Effect[] {
  const cue = dir.camera?.find((c) => c.seq === ev.seq)
  if (!cue) return effects
  const camera: Effect = { kind: 'camera', keys: cue.fit, durationMs: cue.ms ?? CAMERA_MS }
  return [camera, ...effects.filter((e) => e.kind !== 'camera')]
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
