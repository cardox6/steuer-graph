// Shapes shared with the API's event feed (app/feed.py, app/graphkeys.py).

/** [fromKey, TYPE, toKey]; node keys are "<Label>:<id>". */
export type Rel = [string, string, string]

export interface StageNode {
  key: string
  label: string
  caption: string
  status?: string
  kurzname?: string
}

export interface Snapshot {
  nodes: StageNode[]
  rels: Rel[]
}

export interface StageEvent {
  call: string
  seq: number
  /** Seconds since call_started, on the API's call clock. */
  t: number
  /** Epoch seconds when it happened, set by the sender. */
  ts: number
  src: 'agent' | 'api'
  type:
    | 'call_started' | 'call_ended' | 'user_state' | 'agent_state' | 'user_said' | 'agent_said'
    | 'tool_started' | 'tool_done' | 'query' | 'node_written' | 'model_metrics'
  // payloads (present depending on type)
  provider?: string
  state?: string
  text?: string
  tool?: string
  args?: Record<string, unknown>
  outcome?: string
  endpoint?: string
  query?: string
  params?: Record<string, string>
  ms?: number
  server_ms?: number
  nodes?: string[]
  rels?: Rel[]
  states?: Record<string, string>
  node?: StageNode
  ttft_ms?: number | null
  duration_ms?: number
  cancelled?: boolean
}

export type Effect =
  | { kind: 'camera'; keys: string[]; durationMs: number }
  | { kind: 'packet'; rel: Rel; delayMs: number }
  | { kind: 'pulse'; key: string }
  | { kind: 'status'; key: string; status: string }
  | { kind: 'glow'; key: string }
  | { kind: 'ripple'; origin: string; rels: Rel[] }
  | { kind: 'addNode'; node: StageNode; rels: Rel[] }
  | { kind: 'flash'; key: string }

export interface SubtitleLine {
  who: 'jonas' | 'lena'
  start: number
  end: number
  de: string
  en: string
}
