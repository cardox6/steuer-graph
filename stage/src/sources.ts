import type { StageEvent } from './types'

/** Live events from the API's WebSocket (via the Vite proxy); reconnects every 2 s. Returns a stop function. */
export function liveSource(onEvent: (ev: StageEvent) => void, onStatus?: (connected: boolean) => void): () => void {
  let socket: WebSocket | undefined
  let stopped = false
  let timer: number | undefined

  const connect = () => {
    const url = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`
    socket = new WebSocket(url)
    socket.onopen = () => onStatus?.(true)
    socket.onmessage = (m) => onEvent(JSON.parse(m.data) as StageEvent)
    socket.onclose = () => {
      onStatus?.(false)
      if (!stopped) timer = window.setTimeout(connect, 2000)
    }
  }
  connect()
  return () => {
    stopped = true
    window.clearTimeout(timer)
    socket?.close()
  }
}
