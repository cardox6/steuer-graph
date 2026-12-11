// The camera operator: plays shots as timed moves, holds the wide shot while the
// layout settles, and drifts back to wide when nothing happens. It owns no timers:
// time comes in through play() and update() only.

import { easeInOut, type Point, type View } from './motion'
import { CLOSE_SPAN, DRIFT_MS, FIT_SPAN, QUIET_MS, WIDE_CROP, fitCamera, lerpCamera, safeArea, type Cam, type Shot } from './shots'

export interface CameraPort {
  get(): Cam
  set(c: Cam): void
  points(keys: string[]): Point[]
  allKeys(): string[]
  view(): View
}

interface Move { from: Cam; to: Cam; start: number; ms: number }

export class Cinema {
  private pending: { shot: Shot; start: number }[] = []
  private move: Move | null = null
  /** A shot waiting to land: the camera is set to it each frame until it lands (and, while paused, for as long as the pause lasts). */
  private held: Shot | null = { shot: 'wide', at: 0, ms: 0 }
  /** When the camera last came to rest; null until the next update tells us the time. */
  private quietSince: number | null = null

  constructor(private port: CameraPort) {}

  /** Drops every pending and running move and any held shot, then schedules these shots at now + their `at`. */
  play(shots: Shot[], now: number): void {
    this.held = null
    this.move = null
    this.pending = shots.map((shot) => ({ shot, start: now + shot.at }))
  }

  /** Holds the shot and sets its camera at once if its nodes have positions; otherwise the next updates retry. */
  snap(shot: Shot): void {
    this.pending = []
    this.move = null
    this.held = shot
    this.quietSince = null
    const cam = this.target(shot)
    if (cam) this.port.set(cam)
  }

  /** Call once per frame. */
  update(now: number, playing: boolean): void {
    if (this.held) {
      // While paused the layout may still be settling, so keep re-applying; once playing, apply until it lands, then release.
      const cam = this.target(this.held)
      if (cam) {
        this.port.set(cam)
        if (playing) this.held = null
        this.quietSince = now
      }
    }
    if (!playing || this.quietSince === null) this.quietSince = now

    const due = this.pending.filter((p) => p.start <= now)
    if (due.length > 0) {
      this.pending = this.pending.filter((p) => p.start > now)
      for (const p of due) this.begin(p.shot, p.start)
    }

    const m = this.move
    if (m) {
      const k = Math.min(1, (now - m.start) / m.ms)
      this.port.set(lerpCamera(m.from, m.to, easeInOut(k)))
      if (k >= 1) {
        this.move = null
        this.quietSince = m.start + m.ms
      }
    } else if (playing && !this.held && this.pending.length === 0 && now - this.quietSince >= QUIET_MS) {
      this.begin({ shot: 'wide', at: 0, ms: DRIFT_MS }, now)
    }
  }

  /** A move works out its target when it starts, from the positions at that moment. A null target skips the shot. */
  private begin(shot: Shot, start: number): void {
    const to = this.target(shot)
    if (!to) return
    this.move = { from: this.port.get(), to, start, ms: Math.max(1, shot.ms) }
  }

  private target(shot: Shot): Cam | null {
    const view = this.port.view()
    const area = safeArea(view.w, view.h)
    if (shot.shot === 'wide') return fitCamera(this.port.points(this.port.allKeys()), area, view, { pad: 20, crop: WIDE_CROP })
    const minSpan = shot.span ?? (shot.shot === 'close' ? CLOSE_SPAN : FIT_SPAN)
    return fitCamera(this.port.points(shot.keys ?? []), area, view, { minSpan })
  }
}
