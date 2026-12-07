import type { Rel } from './types'

/** NVL relationship id; the same triple always gives the same id. */
export const relId = (rel: Rel): string => rel.join('|')

/** "Beleg:B004" → "Beleg" */
export const labelOf = (key: string): string => key.slice(0, key.indexOf(':'))
