// Overlay animations drawn on a canvas above NVL: comets along relationships,
// pulse rings, the § 35a shockwave, sparkles and the drop-in of a new call.
// NVL draws the graph; this layer only reads its node positions and camera.

import { safeArea } from './shots'
import type { Effect, Rel } from './types'

export interface Point { x: number; y: number }
export interface View { w: number; h: number }

/** Graph coordinates → CSS pixels on the stage. NVL's pan is the graph point at the viewport centre. */
export function toScreen(p: Point, pan: Point, zoom: number, view: View): Point {
  return { x: (p.x - pan.x) * zoom + view.w / 2, y: (p.y - pan.y) * zoom + view.h / 2 }
}

export const clamp01 = (t: number) => Math.max(0, Math.min(1, t))
export const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)

/** cubic-bezier(.34, 1.56, .64, 1): overshoots, then settles at 1. */
export function overshoot(t: number): number {
  const [x1, y1, x2, y2] = [0.34, 1.56, 0.64, 1]
  // Solve x(s) = t for s by Newton's method, then return y(s).
  const bx = (s: number, a: number, b: number) => 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3
  let s = t
  for (let i = 0; i < 8; i++) {
    const dx = 3 * x1 * (1 - s) ** 2 + 6 * (x2 - x1) * s * (1 - s) + 3 * (1 - x2) * s * s
    if (Math.abs(dx) < 1e-6) break
    s -= (bx(s, x1, x2) - t) / dx
    s = clamp01(s)
  }
  return bx(s, y1, y2)
}

export const COLORS: Record<string, string> = {
  Mandant: '#4f8cff', Fall: '#a46bff', Beleg: '#3ecf8e', Frist: '#8fa3bf',
  Paragraph: '#ffb547', Interaction: '#ff6bcb', fehlt: '#ff5d5d',
}

export interface GraphView {
  /** Node centre in graph coordinates, or undefined if not on stage. */
  position(key: string): Point | undefined
  /** Node radius in graph units. */
  radius(key: string): number
  pan(): Point
  zoom(): number
  colorOf(key: string): string
  /** Every node key on stage. */
  keys(): string[]
  /** Full caption: the name drawn in the tag. */
  caption(key: string): string
  /** Node label (Mandant, Paragraph, ...). */
  label(key: string): string
  /** Lit at any time this replay, remembered nodes included. */
  isLit(key: string): boolean
}

export const TAG_MIN_RADIUS = 18

/** Keys that exist on screen: pending (not yet revealed) nodes get no tag. */
export function taggableKeys(keys: Iterable<string>, pending: ReadonlySet<string>): string[] {
  return [...keys].filter((k) => !pending.has(k))
}

/** Tag text height in CSS pixels: 26 px at 1080p, scaled with the screen. */
export const tagSize = (h: number) => (26 * h) / 1080

/** A tag is drawn only between the latency bar and the subtitle band. */
export function tagInSafeArea(tagTop: number, view: View): boolean {
  const area = safeArea(view.w, view.h)
  return tagTop >= area.top && tagTop + tagSize(view.h) <= area.bottom
}

/** A tag's screen box: x is its centre, y its top. Rank compares entry by entry, higher first. */
export interface TagBox { key: string; x: number; y: number; w: number; h: number; rank: number[] }

const TAG_GAP = 4

function outranks(a: number[], b: number[]): number {
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const d = (b[i] ?? 0) - (a[i] ?? 0)
    if (d !== 0) return d
  }
  return 0
}

/** Places tags from the highest rank down; a tag that would touch one already placed is skipped. */
export function placeTags(boxes: TagBox[]): string[] {
  const placed: TagBox[] = []
  for (const b of [...boxes].sort((p, q) => outranks(p.rank, q.rank))) {
    const hits = placed.some((o) =>
      Math.abs(b.x - o.x) < (b.w + o.w) / 2 + TAG_GAP && b.y < o.y + o.h + TAG_GAP && o.y < b.y + b.h + TAG_GAP)
    if (!hits) placed.push(b)
  }
  return placed.map((b) => b.key)
}

/** Story nodes get a tag once they are big enough on screen; paragraphs only when lit as well. */
export function tagVisible(label: string, lit: boolean, screenRadius: number): boolean {
  if (screenRadius < TAG_MIN_RADIUS) return false
  return label === 'Paragraph' ? lit : true
}

interface Anim {
  start: number
  duration: number
  draw(ctx: CanvasRenderingContext2D, t: number, now: number): void
}

interface Particle { x: number; y: number; vx: number; vy: number; color: string; born: number; life: number }

export class Overlay {
  private ctx: CanvasRenderingContext2D
  private anims: Anim[] = []
  private particles: Particle[] = []
  private breathing = new Set<string>()
  private view: View = { w: 0, h: 0 }
  private tagSince = new Map<string, number>()

  constructor(private canvas: HTMLCanvasElement, private graph: GraphView, private onLand?: (key: string) => void) {
    this.ctx = canvas.getContext('2d')!
    const loop = (now: number) => { this.frame(now); requestAnimationFrame(loop) }
    requestAnimationFrame(loop)
  }

  /** Keys shown as missing breathe red until their status changes. */
  setBreathing(key: string, on: boolean) {
    if (on) this.breathing.add(key)
    else this.breathing.delete(key)
  }

  setGraph(graph: GraphView) {
    this.graph = graph
  }

  clear() {
    this.breathing.clear()
    this.anims = []
    this.particles = []
    this.tagSince.clear()
  }

  private screen(key: string): Point | undefined {
    const p = this.graph.position(key)
    return p && toScreen(p, this.graph.pan(), this.graph.zoom(), this.view)
  }

  private rad(key: string) {
    return this.graph.radius(key) * this.graph.zoom()
  }

  private add(delayMs: number, duration: number, draw: Anim['draw']) {
    this.anims.push({ start: performance.now() + delayMs, duration, draw })
  }

  private burst(at: Point, color: string, n: number, speed = 220) {
    const now = performance.now()
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + Math.random() * 0.4
      const v = speed * (0.6 + Math.random() * 0.6)
      this.particles.push({ x: at.x, y: at.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, color, born: now, life: 700 + Math.random() * 300 })
    }
  }

  play(e: Effect) {
    switch (e.kind) {
      case 'packet': return this.packet(e.rel, e.delayMs, 520)
      case 'pulse': return this.pulse(e.key)
      case 'status': return this.statusFlip(e.key, e.status)
      case 'glow': return this.halo(e.key, COLORS.Interaction, 2, 900)
      case 'flash': return this.rim(e.key)
      case 'ripple': return this.ripple(e.origin, e.rels)
      case 'addNode': return this.dropIn(e.node.key, e.rels)
      case 'camera': return // NVL moves the camera
    }
  }

  /** A glowing comet: 9 px head, 220 ms trail, colour of the target's label. */
  packet(rel: Rel, delayMs: number, ms: number, color?: string) {
    const [from, , to] = rel
    const c = color ?? this.graph.colorOf(to)
    const trail = 220 / ms
    this.add(delayMs, ms, (ctx, t) => {
      const a = this.screen(from), b = this.screen(to)
      if (!a || !b) return
      const head = easeInOut(t)
      const steps = 14
      for (let i = steps; i >= 0; i--) {
        const s = Math.max(0, head - (trail * i) / steps)
        const x = a.x + (b.x - a.x) * s, y = a.y + (b.y - a.y) * s
        const alpha = (1 - i / steps) ** 2
        ctx.beginPath()
        ctx.fillStyle = withAlpha(c, alpha * 0.9)
        ctx.shadowColor = c
        ctx.shadowBlur = 18 * alpha
        ctx.arc(x, y, 9 * (0.35 + 0.65 * (1 - i / steps)), 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.shadowBlur = 0
      if (t >= 1) this.onLand?.(to)
    })
  }

  /** 3 rings from the node radius to 3×, 1.2 s each; the node keeps breathing red. */
  pulse(key: string) {
    this.setBreathing(key, true)
    for (let i = 0; i < 3; i++) {
      this.add(i * 400, 1200, (ctx, t) => {
        const p = this.screen(key)
        if (!p) return
        const r = this.rad(key) * (1 + 2 * easeInOut(t))
        ring(ctx, p, r, COLORS.fehlt, 0.8 * (1 - t), 3)
      })
    }
  }

  statusFlip(key: string, status: string) {
    const green = status !== 'fehlt'
    this.setBreathing(key, !green)
    if (!green) return this.pulse(key)
    this.add(0, 600, (ctx, t) => {
      const p = this.screen(key)
      if (!p) return
      ring(ctx, p, this.rad(key) * (1 + 0.6 * t), COLORS.Beleg, 1 - t, 4)
    })
    const p = this.screen(key)
    if (p) this.burst(p, COLORS.Beleg, 10, 160)
  }

  halo(key: string, color: string, times: number, ms: number) {
    for (let i = 0; i < times; i++) {
      this.add(i * ms, ms, (ctx, t) => {
        const p = this.screen(key)
        if (!p) return
        const g = ctx.createRadialGradient(p.x, p.y, this.rad(key), p.x, p.y, this.rad(key) * 2.6)
        g.addColorStop(0, withAlpha(color, 0.55 * Math.sin(Math.PI * t)))
        g.addColorStop(1, withAlpha(color, 0))
        ctx.fillStyle = g
        ctx.beginPath(); ctx.arc(p.x, p.y, this.rad(key) * 2.6, 0, Math.PI * 2); ctx.fill()
      })
    }
  }

  rim(key: string) {
    this.add(0, 300, (ctx, t) => {
      const p = this.screen(key)
      if (p) ring(ctx, p, this.rad(key) + 3, '#ffffff', 1 - t, 4)
    })
  }

  /** Shockwave from the paragraph, then citations light one hop at a time, 140 ms apart. */
  ripple(origin: string, rels: Rel[]) {
    this.add(0, 700, (ctx, t) => {
      const p = this.screen(origin)
      if (!p) return
      ring(ctx, p, this.rad(origin) * (1 + 6 * easeInOut(t)), COLORS.Paragraph, 0.9 * (1 - t), 5)
    })
    // hop order: breadth-first from the origin over the citation rels
    const hop = new Map<string, number>([[origin, 0]])
    for (let changed = true; changed;) {
      changed = false
      for (const [a, , b] of rels) {
        if (hop.has(a) && !hop.has(b)) { hop.set(b, hop.get(a)! + 1); changed = true }
        if (hop.has(b) && !hop.has(a)) { hop.set(a, hop.get(b)! + 1); changed = true }
      }
    }
    for (const r of rels) {
      const near = (hop.get(r[0]) ?? 0) <= (hop.get(r[2]) ?? 0) ? r[0] : r[2]
      const far = near === r[0] ? r[2] : r[0]
      const delay = 300 + 140 * (hop.get(near) ?? 0)
      this.packet([near, r[1], far], delay, 520, COLORS.Paragraph)
      this.add(delay + 520, 700, (ctx, t) => {
        const p = this.screen(far)
        if (p) ring(ctx, p, this.rad(far) * (1 + 0.8 * t), COLORS.Paragraph, 1 - t, 4)
      })
    }
  }

  /** The new call falls in from above with an overshoot, bursts pink, then draws its edge. */
  dropIn(key: string, rels: Rel[]) {
    this.add(0, 700, (ctx, t) => {
      const p = this.screen(key)
      if (!p) return
      const y = -60 + (p.y + 60) * overshoot(t)
      ctx.beginPath()
      ctx.fillStyle = COLORS.Interaction
      ctx.shadowColor = COLORS.Interaction
      ctx.shadowBlur = 24
      ctx.arc(p.x, y, this.rad(key), 0, Math.PI * 2)
      ctx.fill()
      ctx.shadowBlur = 0
      if (t >= 1) {
        this.burst(p, COLORS.Interaction, 16)
        this.onLand?.(key)
      }
    })
    for (const r of rels) {
      const other = r[0] === key ? r[2] : r[0]
      this.add(700, 400, (ctx, t) => {
        const a = this.screen(other), b = this.screen(key)
        if (!a || !b) return
        ctx.strokeStyle = withAlpha(COLORS.Interaction, 0.9)
        ctx.lineWidth = 3
        ctx.beginPath(); ctx.moveTo(a.x, a.y)
        ctx.lineTo(a.x + (b.x - a.x) * easeInOut(t), a.y + (b.y - a.y) * easeInOut(t)); ctx.stroke()
      })
    }
  }

  /**
   * Name tags below visible nodes; each fades in over 300 ms from when it first showed.
   * Where tags would overlap, the one already showing wins, then a lit node, then the bigger node.
   */
  private drawTags(ctx: CanvasRenderingContext2D, now: number) {
    const g = this.graph
    const size = tagSize(this.view.h)
    ctx.font = `600 ${size}px sans-serif`
    ctx.textAlign = 'center'
    ctx.textBaseline = 'top'
    ctx.lineJoin = 'round'
    ctx.lineWidth = 4
    const boxes: TagBox[] = []
    for (const key of g.keys()) {
      const rad = this.rad(key)
      const lit = g.isLit(key)
      if (!tagVisible(g.label(key), lit, rad)) continue
      const p = this.screen(key)
      if (!p) continue
      const y = p.y + rad + 8
      if (!tagInSafeArea(y, this.view)) continue
      const w = ctx.measureText(g.caption(key)).width
      boxes.push({ key, x: p.x, y, w, h: size, rank: [this.tagSince.has(key) ? 1 : 0, lit ? 1 : 0, rad] })
    }
    const shown = new Set(placeTags(boxes))
    for (const b of boxes) {
      if (!shown.has(b.key)) continue
      if (!this.tagSince.has(b.key)) this.tagSince.set(b.key, now)
      ctx.globalAlpha = clamp01((now - this.tagSince.get(b.key)!) / 300)
      ctx.strokeStyle = '#0b0f1a'
      ctx.strokeText(g.caption(b.key), b.x, b.y)
      ctx.fillStyle = '#e6edf7'
      ctx.fillText(g.caption(b.key), b.x, b.y)
    }
    ctx.globalAlpha = 1
    for (const key of this.tagSince.keys()) if (!shown.has(key)) this.tagSince.delete(key)
  }

  private frame(now: number) {
    const dpr = window.devicePixelRatio || 1
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight
    if (this.canvas.width !== w * dpr || this.canvas.height !== h * dpr) {
      this.canvas.width = w * dpr
      this.canvas.height = h * dpr
    }
    this.view = { w, h }
    const ctx = this.ctx
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, w, h)

    // slow red breath on missing receipts, period 2 s
    for (const key of this.breathing) {
      const p = this.screen(key)
      if (!p) continue
      const b = 0.5 + 0.5 * Math.sin((now / 2000) * Math.PI * 2)
      ring(ctx, p, this.rad(key) + 4 + 4 * b, COLORS.fehlt, 0.25 + 0.35 * b, 3)
    }

    const live: Anim[] = []
    for (const a of this.anims) {
      if (now < a.start) { live.push(a); continue }
      const t = clamp01((now - a.start) / a.duration)
      a.draw(ctx, t, now)
      if (t < 1) live.push(a)
    }
    this.anims = live

    this.drawTags(ctx, now)

    this.particles = this.particles.filter((p) => now - p.born < p.life)
    for (const p of this.particles) {
      const age = (now - p.born) / 1000
      const x = p.x + p.vx * age, y = p.y + p.vy * age + 120 * age * age
      ctx.beginPath()
      ctx.fillStyle = withAlpha(p.color, 1 - (now - p.born) / p.life)
      ctx.arc(x, y, 3, 0, Math.PI * 2)
      ctx.fill()
    }
  }
}

function ring(ctx: CanvasRenderingContext2D, p: Point, r: number, color: string, alpha: number, width: number) {
  ctx.beginPath()
  ctx.strokeStyle = withAlpha(color, Math.max(0, alpha))
  ctx.lineWidth = width
  ctx.arc(p.x, p.y, Math.max(0, r), 0, Math.PI * 2)
  ctx.stroke()
}

export function withAlpha(hex: string, a: number): string {
  const n = parseInt(hex.slice(1), 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${clamp01(a).toFixed(3)})`
}
