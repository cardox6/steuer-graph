import { expect, test } from 'vitest'
import { glowLevel } from '../src/glow'

test('an untouched node stays dim', () => expect(glowLevel(undefined, 1000)).toBe(0.3))
test('a node is fully lit for 2.5 s after a light-up', () => expect(glowLevel(1000, 3499)).toBe(1))
test('then it settles at the remembered level', () => expect(glowLevel(1000, 3500)).toBe(0.75))
test('a node lit while seeking is already remembered', () => expect(glowLevel(-Infinity, 0)).toBe(0.75))
