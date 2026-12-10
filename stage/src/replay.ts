// Replay of a recorded call: one clock for audio, graph and subtitles.

import type { StageEvent } from './types'

/**
 * The call clock (seconds since call_started).
 * With audio it is `audio.currentTime + offsetS`, where offsetS = audio started_ts − call started_ts,
 * so the audio is the master and nothing can drift from it. Without audio it runs on `now()`.
 */
export class ReplayClock {
  private base = 0
  private since: number | null = null

  constructor(
    private audio: HTMLAudioElement | null,
    private offsetS: number,
    private now: () => number = () => performance.now(),
  ) {}

  time(): number {
    if (this.audio) return this.audio.currentTime + this.offsetS
    return this.base + (this.since === null ? 0 : (this.now() - this.since) / 1000)
  }

  get playing(): boolean {
    return this.audio ? !this.audio.paused : this.since !== null
  }

  play() {
    if (this.audio) void this.audio.play()
    else if (this.since === null) this.since = this.now()
  }

  pause() {
    if (this.audio) return this.audio.pause()
    if (this.since !== null) {
      this.base = this.time()
      this.since = null
    }
  }

  seek(t: number) {
    if (this.audio) {
      this.audio.currentTime = Math.max(0, t - this.offsetS)
      return
    }
    this.base = t
    if (this.since !== null) this.since = this.now()
  }
}

/** Events with from < t ≤ to, in seq order. */
export function dueEvents(events: StageEvent[], from: number, to: number): StageEvent[] {
  return events.filter((e) => e.t > from && e.t <= to).sort((a, b) => a.seq - b.seq)
}

/** What the replay must say on screen for its whole run: a missing recording or missing subtitles. */
export function notices(has: { audio: boolean; subtitles: boolean }): string[] {
  const out: string[] = []
  if (!has.audio) out.push('no audio for this call — replaying on the wall clock')
  if (!has.subtitles) out.push('no subtitles yet — run scripts/subtitles.py')
  return out
}
