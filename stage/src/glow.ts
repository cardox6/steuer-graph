// How brightly a node shows, by when it was last lit. No DOM, so tests can import it.

export const DIM = 0.3
export const REMEMBERED = 0.75
export const ACTIVE_MS = 2500

/** Three levels: dim (never lit), fully lit (just lit), remembered (lit earlier). */
export function glowLevel(litAt: number | undefined, now: number): number {
  if (litAt === undefined) return DIM
  return now - litAt < ACTIVE_MS ? 1 : REMEMBERED
}
