// Live mode: a new call reloads the graph, and nothing the call does may be drawn
// before that graph is in place, or the reload would wipe it.

import type { StageEvent } from './types'

/**
 * Wraps `handle` so that a `call_started` holds every event until `load()` resolves:
 * then `apply(graph)` runs and the held events follow in order. A load that a newer
 * call_started overtook is ignored. A failed load releases the events anyway.
 */
export function holdUntilLoaded<G>(
  load: () => Promise<G>,
  apply: (graph: G) => void,
  handle: (ev: StageEvent) => void,
): (ev: StageEvent) => void {
  let generation = 0
  let held: StageEvent[] | null = null

  const release = () => {
    const events = held ?? []
    held = null
    events.forEach(handle)
  }

  return (ev) => {
    if (ev.type === 'call_started') {
      const mine = ++generation
      held = [ev]
      load().then(
        (graph) => {
          if (mine !== generation) return
          apply(graph)
          release()
        },
        () => {
          if (mine === generation) release()
        },
      )
      return
    }
    if (held) held.push(ev)
    else handle(ev)
  }
}
