// Wires director effects to the NVL graph and the overlay.

import { direct, initialState, type DirectorState } from './director'
import { createGraph, type Graph } from './graph'
import { ACTIVE_MS } from './glow'
import { Overlay, type Point } from './motion'
import type { Effect, Snapshot, StageEvent } from './types'

export class Stage {
  graph!: Graph
  overlay!: Overlay
  state!: DirectorState

  constructor(private graphEl: HTMLElement, private overlayEl: HTMLCanvasElement) {}

  load(snapshot: Snapshot, opts: { positions?: Record<string, Point>; carried?: Map<string, string>; liveWords?: boolean } = {}) {
    this.graph?.destroy()
    this.overlay?.clear()
    const snap = opts.carried
      ? { ...snapshot, nodes: snapshot.nodes.map((n) => (opts.carried!.has(n.key) ? { ...n, status: opts.carried!.get(n.key) } : n)) }
      : snapshot
    this.graph = createGraph(this.graphEl, snap, opts.positions, (key) =>
      this.overlay?.halo(key, this.graph.view.colorOf(key), 1, ACTIVE_MS),
    )
    this.state = initialState(snap, undefined, { liveWords: opts.liveWords })
    if (!this.overlay) this.overlay = new Overlay(this.overlayEl, this.graph.view, (key) => this.graph.light([key]))
    else this.overlay.setGraph(this.graph.view)
  }

  /** Feed one event; returns its effects (already applied). `instant` skips animation (for seeking). */
  handle(ev: StageEvent, instant = false, adjust?: (fx: Effect[], ev: StageEvent) => Effect[]): Effect[] {
    let fx = direct(this.state, ev)
    if (adjust) fx = adjust(fx, ev)
    for (const e of fx) this.apply(e, instant)
    return fx
  }

  apply(e: Effect, instant = false) {
    const g = this.graph
    switch (e.kind) {
      case 'camera': if (!instant) g.fit(e.keys); return
      case 'packet': g.light([e.rel[0]], instant); if (instant) g.light([e.rel[2]], true); break
      case 'pulse': g.light([e.key], instant); this.overlay.setBreathing(e.key, true); break
      case 'status': g.setStatus(e.key, e.status); g.light([e.key], instant); this.overlay.setBreathing(e.key, e.status === 'fehlt'); break
      case 'glow': g.light([e.key], instant); break
      case 'ripple': g.light([e.origin], instant); if (instant) g.light(e.rels.flatMap((r) => [r[0], r[2]]), true); break
      case 'addNode': g.addNode(e.node, e.rels, instant ? 0 : 700); break
      case 'flash': g.light([e.key], instant); break
    }
    if (!instant) this.overlay.play(e)
  }
}
