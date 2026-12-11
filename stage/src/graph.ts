// The NVL graph: dark, Neo4j label colours, everything dimmed until a call reads it.

import { NVL } from '@neo4j-nvl/base'
import type { Node, Relationship } from '@neo4j-nvl/base'
import { ACTIVE_MS, glowLevel } from './glow'
import { labelOf, relId } from './keys'
import { COLORS, taggableKeys, type GraphView, type Point } from './motion'
import type { Rel, Snapshot, StageNode } from './types'

const BG = '#0b0f1a'
const SIZE: Record<string, number> = { Mandant: 34, Fall: 28, Beleg: 24, Frist: 22, Paragraph: 18, Interaction: 24 }

/** Mix a colour toward the background: 0 = background, 1 = full colour. */
function mix(hex: string, amount: number): string {
  const a = parseInt(hex.slice(1), 16), b = parseInt(BG.slice(1), 16)
  const ch = (s: number) => Math.round(((a >> s) & 255) * amount + ((b >> s) & 255) * (1 - amount))
  return `#${((ch(16) << 16) | (ch(8) << 8) | ch(0)).toString(16).padStart(6, '0')}`
}

export interface Graph {
  nvl: NVL
  view: GraphView
  light(keys: string[], instant?: boolean): void
  setStatus(key: string, status: string): void
  addNode(node: StageNode, rels: Rel[], revealAfterMs?: number): void
  fit(keys: string[]): void
  positions(): Record<string, Point>
  destroy(): void
}

export function createGraph(
  container: HTMLElement,
  snapshot: Snapshot,
  positions?: Record<string, Point>,
  onActive?: (key: string) => void,
): Graph {
  const status = new Map<string, string>()
  // When each node was last lit (-Infinity = lit during a seek, already remembered).
  // Lives until the graph is reloaded.
  const litAt = new Map<string, number>()
  const timers = new Set<ReturnType<typeof setTimeout>>()
  let destroyed = false
  const labels = new Map<string, string>()
  const captions = new Map<string, string>()
  // Added mid-call, not yet revealed: no name tag until the node appears.
  const pending = new Set<string>()

  const colorOf = (key: string): string => {
    const label = labels.get(key) ?? labelOf(key)
    if (label === 'Beleg') return status.get(key) === 'fehlt' ? COLORS.fehlt : COLORS.Beleg
    return COLORS[label] ?? '#cccccc'
  }
  const nodeStyle = (key: string): Partial<Node> => ({ color: mix(colorOf(key), glowLevel(litAt.get(key), performance.now())) })

  const toNode = (n: StageNode): Node => {
    labels.set(n.key, n.label)
    captions.set(n.key, n.caption)
    if (n.status) status.set(n.key, n.status)
    const p = positions?.[n.key]
    return {
      id: n.key,
      size: SIZE[n.label] ?? 22,
      // Story-node names are overlay tags (readable when zoomed out); only paragraphs keep NVL's caption.
      captions: n.label === 'Paragraph' ? [{ value: n.caption }] : [],
      ...nodeStyle(n.key),
      ...(p ? { x: p.x, y: p.y } : {}),
    } as Node
  }
  const toRel = (r: Rel): Relationship => ({ id: relId(r), from: r[0], to: r[2], color: mix('#8fa3bf', 0.35), width: 1 }) as Relationship

  const nvl = new NVL(container, snapshot.nodes.map(toNode), snapshot.rels.map(toRel), {
    renderer: 'canvas',
    disableTelemetry: true,
    // NVL's layout workers fail to load under Vite (dagre is CommonJS); the
    // synchronous fallback gives the same layout and ~170 nodes cost nothing.
    disableWebWorkers: true,
    layout: positions ? 'free' : 'forceDirected',
    minZoom: 0.05,
    maxZoom: 6,
  } as any)

  // Positions are read every animation frame by the overlay: cache them once per frame.
  let cache = new Map<string, Point>()
  let frame = 0
  const refresh = () => {
    cache = new Map(nvl.getNodePositions().filter((n) => n.x !== undefined).map((n) => [n.id, { x: n.x!, y: n.y! }]))
    frame = requestAnimationFrame(refresh)
  }
  frame = requestAnimationFrame(refresh)

  const restyle = (keys: string[]) =>
    nvl.updateElementsInGraph(keys.filter((k) => labels.has(k)).map((k) => ({ id: k, ...nodeStyle(k) })), [])

  // Full brightness fades to the remembered level once ACTIVE_MS has passed.
  const settle = (key: string) => {
    const t = setTimeout(() => {
      timers.delete(t)
      if (!destroyed) restyle([key])
    }, ACTIVE_MS + 20)
    timers.add(t)
  }

  return {
    nvl,
    view: {
      position: (key) => cache.get(key),
      radius: (key) => SIZE[labels.get(key) ?? labelOf(key)] ?? 22,
      pan: () => nvl.getPan(),
      zoom: () => nvl.getScale(),
      colorOf,
      keys: () => taggableKeys(labels.keys(), pending),
      caption: (key) => captions.get(key) ?? '',
      label: (key) => labels.get(key) ?? labelOf(key),
      isLit: (key) => litAt.has(key),
    },
    light(keys, instant = false) {
      const now = performance.now()
      const fresh: string[] = []
      for (const k of keys) {
        if (glowLevel(litAt.get(k), now) === 1) continue // already active: packet spam retriggers nothing
        litAt.set(k, instant ? -Infinity : now)
        fresh.push(k)
        if (!instant) {
          onActive?.(k)
          settle(k)
        }
      }
      if (fresh.length) restyle(fresh)
    },
    setStatus(key, s) {
      status.set(key, s)
      restyle([key])
    },
    addNode(node, rels, revealAfterMs = 700) {
      // Place the new node beside the client it belongs to; the overlay draws the fall.
      const anchor = rels.map((r) => (r[0] === node.key ? r[2] : r[0])).map((k) => cache.get(k) ?? positions?.[k]).find(Boolean)
      const at = anchor ? { x: anchor.x + 90, y: anchor.y - 40 } : { x: 0, y: 0 }
      labels.set(node.key, node.label)
      pending.add(node.key)
      nvl.addAndUpdateElementsInGraph(
        [{ ...toNode(node), color: BG, ...(positions?.[node.key] ?? at) } as Node],
        rels.map(toRel).map((r) => ({ ...r, color: BG })),
      )
      const reveal = setTimeout(() => {
        timers.delete(reveal)
        if (destroyed) return
        pending.delete(node.key)
        litAt.set(node.key, revealAfterMs === 0 ? -Infinity : performance.now())
        if (revealAfterMs !== 0) settle(node.key)
        nvl.updateElementsInGraph([{ id: node.key, ...nodeStyle(node.key) }], rels.map((r) => ({ id: relId(r), color: mix(COLORS.Interaction, 0.8) })))
      }, revealAfterMs + 400)
      timers.add(reveal)
    },
    fit(keys) {
      nvl.fit(keys, { animated: true } as any)
    },
    positions() {
      return Object.fromEntries(cache)
    },
    destroy() {
      destroyed = true
      timers.forEach(clearTimeout)
      cancelAnimationFrame(frame)
      nvl.destroy()
    },
  }
}
