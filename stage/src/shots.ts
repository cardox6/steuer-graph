// Cinema camera maths: where the camera should sit to frame some nodes inside
// the safe area, and the default shots each event type triggers. No DOM here.

import { type Point, type View } from './motion'
import type { StageEvent } from './types'

export interface Cam { zoom: number; x: number; y: number }
export interface Rect { top: number; bottom: number; left: number; right: number }
export interface Shot { shot: 'wide' | 'close' | 'fit'; keys?: string[]; span?: number; at: number; ms: number }

export const WIDE_CROP = 1.3
export const CLOSE_SPAN = 420
export const FIT_SPAN = 300
export const QUIET_MS = 9000
export const DRIFT_MS = 5000

const MAX_ZOOM = 6

/** The part of the screen where the graph stays clear of the title, subtitles and the bottom band. */
export function safeArea(w: number, h: number): Rect {
  const s = h / 1080
  return { top: 90 * s, bottom: h - 380 * s, left: 60 * s, right: w - 60 * s }
}

/** Camera that centres the points' box in the safe area. NVL convention: pan is the graph point at the viewport centre. */
export function fitCamera(
  points: Point[], area: Rect, view: View,
  opts: { minSpan?: number; pad?: number; crop?: number } = {},
): Cam | null {
  if (points.length === 0) return null
  const { minSpan = 0, pad = 60, crop = 1 } = opts
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y)
  const x0 = Math.min(...xs) - pad, x1 = Math.max(...xs) + pad
  const y0 = Math.min(...ys) - pad, y1 = Math.max(...ys) + pad
  const width = Math.max(x1 - x0, minSpan), height = Math.max(y1 - y0, minSpan * 0.6)
  const zoom = Math.min(MAX_ZOOM, Math.min((area.right - area.left) / width, (area.bottom - area.top) / height) * crop)
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2
  const ax = (area.left + area.right) / 2, ay = (area.top + area.bottom) / 2
  return { zoom, x: cx - (ax - view.w / 2) / zoom, y: cy - (ay - view.h / 2) / zoom }
}

/** Zoom moves geometrically so a push-in feels even; pan moves linearly. */
export function lerpCamera(a: Cam, b: Cam, t: number): Cam {
  return { zoom: a.zoom * Math.pow(b.zoom / a.zoom, t), x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t }
}

/** Where a lookup starts: its paragraph for a law question, else the client. */
export function originOf(ev: StageEvent): string | undefined {
  const nodes = ev.nodes ?? []
  if (ev.endpoint === 'why' && ev.params?.paragraph) {
    const p = nodes.find((k) => k.startsWith('Paragraph:'))
    if (p) return p
  }
  return nodes.find((k) => k.startsWith('Mandant:')) ?? nodes[0]
}

/** Default shots for an event, timed from the moment it plays. */
export function ruleShots(ev: StageEvent): Shot[] {
  switch (ev.type) {
    case 'query': {
      const origin = originOf(ev)
      if (!origin) return []
      return [
        { shot: 'close', keys: [origin], span: CLOSE_SPAN, at: 0, ms: 1300 },
        { shot: 'fit', keys: ev.nodes ?? [origin], span: FIT_SPAN, at: 1700, ms: 2600 },
      ]
    }
    case 'node_written': {
      if (!ev.node) return []
      const key = ev.node.key
      const keys = [key]
      for (const [a, , b] of ev.rels ?? []) {
        const other = a === key ? b : a
        if (!keys.includes(other)) keys.push(other)
      }
      return [{ shot: 'close', keys, span: 520, at: 0, ms: 1600 }]
    }
    case 'call_ended':
      return [{ shot: 'wide', at: 2500, ms: 7000 }]
    default:
      return []
  }
}
