# Stage Cinema Camera Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The replay gets a camera operator that moves between wide shots and close shots, frames every shot above the subtitles, shows readable name tags in close shots, and leaves an afterglow that maps the call.

**Architecture:**
- **Pure modules decide.** `shots.ts` decides what the camera looks at, and `direction.ts` decides when it looks there. Both are pure functions, tested with vitest in node.
- **One small class acts.** `cinema.ts` applies the shots frame by frame through a camera port, so it can be tested with a fake port.
- **Two visual changes:** `graph.ts` gets the three glow levels, and `motion.ts` gets the name tags.
- **Only the replay changes.** `main.ts` wires it up, and the live view keeps today's camera.

**Tech Stack:** TypeScript, Vite, `@neo4j-nvl/base` (canvas renderer), vitest.

**Spec:** `docs/superpowers/specs/2026-12-11-stage-cinema-camera-design.md`

## Global Constraints

- **Honesty:**
  - The camera and the name tags add no effects. Only real events light nodes.
  - A direction shot may only name nodes in the call's snapshot or written by its events.
- **Safe area at 1080p:** top 90 px, bottom band 380 px, side margins 60 px, all scaled by `h / 1080`.
- **Zoom cap:** 6.
- **Moves:** interpolate the logarithm of the zoom; ease-in-out cubic (`easeInOut` from `motion.ts`).
- **Rule values:**
  - wide crop 1.3;
  - query: close on the origin at 0 ms for 1300 ms (span 420), then fit all nodes at 1700 ms for 2600 ms (span 300);
  - `node_written`: close for 1600 ms (span 520);
  - quiet drift: after 9000 ms, wide over 5000 ms;
  - `call_ended`: wide at 2500 ms over 7000 ms.
- **Glow levels:** untouched 0.3, active 1.0 for 2500 ms after a light-up, remembered 0.75.
- **Name tags:**
  - shown for story nodes (every label but `Paragraph`) and for lit paragraphs;
  - only when the on-screen radius is at least 18 px;
  - 26 px font at 1080p, faded in over 300 ms.
- **Scope:** the live view keeps the director's `camera` effect and `graph.fit`.
- **Prose:** docs follow the user's writing rules: active voice, strong verbs, no clutter.

## Review Focus

1. **A shot whose nodes have no position yet** (a `node_written` node before NVL has placed it) must be skipped, not jump the camera to (0, 0). *Owned by:* Task 1 (`fitCamera` returns null) and Task 3 (`Cinema` skips a null target).
2. **Seeking backwards while a move runs** must cancel the move and snap. A late tween must not pull the camera somewhere else. *Owned by:* Task 3.
3. **A paused replay must not drift to wide.** *Owned by:* Task 3.
4. **A direction cue for a seq the call doesn't have** must be reported, not silently ignored. *Owned by:* Task 2.
5. **A fit around a single node** must not zoom to infinity. *Owned by:* Task 1.

---

### Task 1: Shot math and default rules

**Files:**
- Create: `stage/src/shots.ts`
- Test: `stage/test/shots.test.ts`

**Interfaces:**
- Consumes: `Point`, `View`, `toScreen` from `motion.ts`; `StageEvent` from `types.ts`.
- Produces:
  - `interface Cam { zoom: number; x: number; y: number }`
  - `interface Rect { top: number; bottom: number; left: number; right: number }`
  - `interface Shot { shot: 'wide' | 'close' | 'fit'; keys?: string[]; span?: number; at: number; ms: number }`
  - `safeArea(w: number, h: number): Rect`
  - `fitCamera(points: Point[], area: Rect, view: View, opts?: { minSpan?: number; pad?: number; crop?: number }): Cam | null`
  - `lerpCamera(a: Cam, b: Cam, t: number): Cam`
  - `originOf(ev: StageEvent): string | undefined`
  - `ruleShots(ev: StageEvent): Shot[]`
  - constants `WIDE_CROP = 1.3`, `CLOSE_SPAN = 420`, `FIT_SPAN = 300`, `QUIET_MS = 9000`, `DRIFT_MS = 5000`

- [ ] **Step 1: Write the failing tests**

```ts
const view = { w: 1920, h: 1080 }
test('safe area at 1080p', () => expect(safeArea(1920, 1080)).toEqual({ top: 90, bottom: 700, left: 60, right: 1860 }))
test('safe area scales with height', () => expect(safeArea(3840, 2160)).toEqual({ top: 180, bottom: 1400, left: 120, right: 3720 }))
test('fit puts the box centre at the safe-area centre', () => {
  const cam = fitCamera([{ x: 0, y: 0 }, { x: 1000, y: 500 }], safeArea(1920, 1080), view, { pad: 0 })!
  expect(cam.zoom).toBeCloseTo(610 / 500)
  const c = toScreen({ x: 500, y: 250 }, { x: cam.x, y: cam.y }, cam.zoom, view)
  expect(c.x).toBeCloseTo(960); expect(c.y).toBeCloseTo(395)
})
test('a single node keeps the minimum span in view', () =>
  expect(fitCamera([{ x: 5, y: 5 }], safeArea(1920, 1080), view, { minSpan: 420 })!.zoom).toBeCloseTo(610 / 252))
test('zoom never exceeds 6', () =>
  expect(fitCamera([{ x: 5, y: 5 }], safeArea(1920, 1080), view, { pad: 0 })!.zoom).toBe(6))
test('crop zooms in without moving the centre', () => {
  const area = safeArea(1920, 1080), pts = [{ x: 0, y: 0 }, { x: 1000, y: 500 }]
  const a = fitCamera(pts, area, view, { pad: 0 })!, b = fitCamera(pts, area, view, { pad: 0, crop: 1.3 })!
  expect(b.zoom).toBeCloseTo(a.zoom * 1.3)
  expect(toScreen({ x: 500, y: 250 }, { x: b.x, y: b.y }, b.zoom, view).y).toBeCloseTo(395)
})
test('no points, no camera', () => expect(fitCamera([], safeArea(1920, 1080), view)).toBeNull())
test('zoom interpolates geometrically', () =>
  expect(lerpCamera({ zoom: 1, x: 0, y: 0 }, { zoom: 4, x: 10, y: 20 }, 0.5)).toEqual({ zoom: 2, x: 5, y: 10 }))
test('a law lookup starts at its paragraph', () =>
  expect(originOf({ type: 'query', endpoint: 'why', params: { paragraph: '9' }, nodes: ['Mandant:M002', 'Paragraph:9'] } as any)).toBe('Paragraph:9'))
test('other lookups start at the client', () =>
  expect(originOf({ type: 'query', endpoint: 'status', nodes: ['Fall:F1', 'Mandant:M002'] } as any)).toBe('Mandant:M002'))
test('a query pushes in, then pulls out to everything it found', () =>
  expect(ruleShots({ type: 'query', endpoint: 'status', nodes: ['Mandant:M002', 'Fall:F1'] } as any)).toEqual([
    { shot: 'close', keys: ['Mandant:M002'], span: 420, at: 0, ms: 1300 },
    { shot: 'fit', keys: ['Mandant:M002', 'Fall:F1'], span: 300, at: 1700, ms: 2600 },
  ]))
test('a written node gets a close shot with its neighbours', () =>
  expect(ruleShots({ type: 'node_written', node: { key: 'Interaction:I9' }, rels: [['Mandant:M002', 'HATTE', 'Interaction:I9']] } as any)).toEqual([
    { shot: 'close', keys: ['Interaction:I9', 'Mandant:M002'], span: 520, at: 0, ms: 1600 },
  ]))
test('hanging up pulls back slowly to wide', () =>
  expect(ruleShots({ type: 'call_ended' } as any)).toEqual([{ shot: 'wide', at: 2500, ms: 7000 }]))
test('other events move nothing', () => expect(ruleShots({ type: 'agent_said', text: 'x' } as any)).toEqual([]))
```

- [ ] **Step 2: Run them to see them fail.** Run `npx vitest run test/shots.test.ts` from `stage/`. Expected: FAIL, because `../src/shots` doesn't exist.

- [ ] **Step 3: Implement `stage/src/shots.ts`.**
  - **`fitCamera`:** expand the points' bounding box by `pad` (default 60) on each side. Width = `max(bw, minSpan)`, height = `max(bh, minSpan * 0.6)`. Zoom = `min(6, min(areaW / width, areaH / height) * crop)`. Pan = box centre − (area centre − view / 2) / zoom.
  - **`ruleShots` for `node_written`:** keys are the node key followed by the other end of each rel, deduplicated, in that order.

- [ ] **Step 4: Run them to see them pass.** Run `npx vitest run test/shots.test.ts`. Expected: all pass.

- [ ] **Step 5: Commit.** `git add stage/src/shots.ts stage/test/shots.test.ts` and `git commit -m "feat(stage): shot math and default camera rules"`.

### Task 2: Direction overrides, validation and the settled shot

**Files:**
- Modify: `stage/src/direction.ts`. Remove `applyDirection`, extend `Direction`, and add three functions.
- Test: `stage/test/direction.test.ts`. Replace the three `applyDirection` tests and keep the `carriedStatus` tests.

**Interfaces:**
- Consumes: `Shot`, `ruleShots`, `QUIET_MS` from Task 1; `CAMERA_MS` from `director.ts`.
- Produces:
  - `interface ShotCue { seq: number; list: Shot[] }`
  - `Direction` gains `shots?: ShotCue[]`. `camera?: CameraCue[]` stays as the legacy format.
  - `shotsFor(ev: StageEvent, dir: Direction): Shot[]`
  - `validateDirection(dir: Direction, known: Set<string>, seqs: Set<number>): string[]`
  - `settledShot(events: StageEvent[], t: number, dir: Direction): Shot`

- [ ] **Step 1: Write the failing tests**

```ts
const q = { type: 'query', seq: 7, t: 10, endpoint: 'status', nodes: ['Mandant:M002'] } as any
test('without direction an event gets the rule shots', () => expect(shotsFor(q, {})).toEqual(ruleShots(q)))
test('a shot cue replaces that event’s rule shots', () => {
  const list = [{ shot: 'wide', at: 0, ms: 4000 }] as Shot[]
  expect(shotsFor(q, { shots: [{ seq: 7, list }] })).toEqual(list)
})
test('a cue for another event changes nothing', () =>
  expect(shotsFor(q, { shots: [{ seq: 8, list: [] }] })).toEqual(ruleShots(q)))
test('the old camera cue still works as one fit shot', () =>
  expect(shotsFor(q, { camera: [{ seq: 7, fit: ['Fall:F1'], ms: 900 }] })).toEqual([{ shot: 'fit', keys: ['Fall:F1'], at: 0, ms: 900 }]))
test('a shot naming an unknown node is refused', () =>
  expect(validateDirection({ shots: [{ seq: 7, list: [{ shot: 'fit', keys: ['Beleg:B999'], at: 0, ms: 1 }] }] }, new Set(['Mandant:M002']), new Set([7])))
    .toEqual(['shot at seq 7 names Beleg:B999, which this call never had']))
test('an old camera cue naming an unknown node is refused too', () =>
  expect(validateDirection({ camera: [{ seq: 7, fit: ['X:1'] }] }, new Set(), new Set([7]))).toHaveLength(1))
test('a cue for a seq the call does not have is reported', () =>
  expect(validateDirection({ shots: [{ seq: 99, list: [] }] }, new Set(), new Set([7]))).toEqual(['no event with seq 99']))
test('a valid direction has no complaints', () =>
  expect(validateDirection({ shots: [{ seq: 7, list: [{ shot: 'wide', at: 0, ms: 1 }] }] }, new Set(), new Set([7]))).toEqual([]))
test('before any shot the settled shot is wide', () => expect(settledShot([q], 5, {}).shot).toBe('wide'))
test('right after a query the settled shot is its last shot', () =>
  expect(settledShot([q], 12, {})).toEqual({ ...ruleShots(q).at(-1)!, at: 0, ms: 0 }))
test('after 9 quiet seconds the settled shot is wide', () => expect(settledShot([q], 10 + 4.3 + 9.1, {}).shot).toBe('wide'))
```

- [ ] **Step 2: Run them to see them fail.** Run `npx vitest run test/direction.test.ts`. Expected: FAIL, because `shotsFor` is not exported.

- [ ] **Step 3: Implement the three functions in `direction.ts` and delete `applyDirection`.**
  - **`shotsFor`:** a matching `shots` cue wins. Next comes a matching legacy `camera` cue, read as `{ shot: 'fit', keys: fit, at: 0, ms: ms ?? CAMERA_MS }`. Otherwise `ruleShots(ev)`.
  - **`settledShot`:** walk the events with `t <= time` in seq order. For each event with shots, its last shot ends at `ev.t + (at + ms) / 1000`. If there is none, or `time − end > QUIET_MS / 1000`, return `{ shot: 'wide', at: 0, ms: 0 }`. Otherwise return that last shot with `at: 0, ms: 0`.
  - **Messages:** use the exact strings in the tests.

- [ ] **Step 4: Run all stage tests.** Run `npm test` from `stage/`. Expected: all pass. `main.ts` still imports `applyDirection`, so `npx tsc --noEmit` fails until Task 3: that's expected.

- [ ] **Step 5: Commit.** Run `git commit -am "feat(stage): direction shot overrides, validation and the settled shot"`.

### Task 3: The camera operator, wired into the replay

**Files:**
- Create: `stage/src/cinema.ts`
- Modify: `stage/src/main.ts` (`replay()` only)
- Test: `stage/test/cinema.test.ts`

**Interfaces:**
- Consumes: Tasks 1 and 2; `easeInOut`, `Point`, `View` from `motion.ts`.
- Produces:

```ts
export interface CameraPort { get(): Cam; set(c: Cam): void; points(keys: string[]): Point[]; allKeys(): string[]; view(): View }
export class Cinema {
  constructor(port: CameraPort)
  play(shots: Shot[], now: number): void   // drops every pending and running move, schedules these at now + at
  snap(shot: Shot): void                   // sets the shot's camera at once, drops all moves, counts as a shot for quiet time
  update(now: number, playing: boolean): void  // call once per frame
}
```

**Behaviour:**
- **Before the first `update` with `playing` true,** every `update` re-frames the wide shot at once, because the layout is still settling.
- **A move computes its target when it starts,** from the positions at that moment. A null target means the shot is skipped.
- **Drift:** while playing, once `QUIET_MS` has passed since the last move ended (or the last snap), start a wide move over `DRIFT_MS`.
- **Wide** = `fitCamera(all points, safeArea, view, { pad: 20, crop: WIDE_CROP })`.
- **Close and fit** use `{ minSpan: shot.span ?? CLOSE_SPAN or FIT_SPAN }`.

- [ ] **Step 1: Write the failing tests** with a fake port. It records `set` calls and serves fixed points: `Mandant:M002` at (0, 0), `Paragraph:9` at (2000, 1000), view 1920×1080.

```ts
test('holds the wide shot until playback starts', () => { /* update(0,false) twice → 2 sets, both equal to the wide camera */ })
test('a close shot lands on its target when its time is up', () => { /* update(0,true); play([close M002 at 0 ms 1000], 0); update(1000,true) → last set ≈ fitCamera([(0,0)], …, {minSpan:420}) */ })
test('a shot waits for its start time', () => { /* play([fit at 1700 ms 100], 0); update(1000,true) → no set since play */ })
test('a move halfway is halfway in log-zoom', () => { /* update(500,true) of a 1000 ms move → zoom = lerpCamera(from, to, easeInOut(0.5)).zoom */ })
test('a shot with no positioned nodes is skipped', () => { /* play([close ['Interaction:new'] …]); update past end → no set, camera unchanged */ })
test('snap cancels a running move', () => { /* play long move; update halfway; snap(wide); update(later) → last set is the wide camera */ })
test('drifts back to wide after 9 quiet seconds while playing', () => { /* move ends at 1000; update(10001,true) starts wide move; update(15001,true) → wide camera */ })
test('a paused replay never drifts', () => { /* same as above with playing false → no set after the move */ })
```

Write each test body from the comment, with the exact numbers given.

- [ ] **Step 2: Run them to see them fail.** Run `npx vitest run test/cinema.test.ts`. Expected: FAIL, because `../src/cinema` doesn't exist.

- [ ] **Step 3: Implement `Cinema`.** It uses `easeInOut` and `lerpCamera`, with no timers and no `requestAnimationFrame`: time comes in only through `update` and `play`.

- [ ] **Step 4: Run them to see them pass.** Run `npx vitest run test/cinema.test.ts`. Expected: all pass.

- [ ] **Step 5: Wire it into `replay()` in `main.ts`.**
  - **Port:** `get`/`set` call `stage.graph.nvl.getScale()`, `getPan()` and `setZoomAndPan`. `points` maps keys through `stage.graph.view.position`. `allKeys` is `Object.keys(stage.graph.positions())`. `view` is the `#graph` element's client size. The port reads `stage.graph` on every call, because `rebuild` replaces the graph.
  - **Validation:** after loading, call `validateDirection(direction, known, seqs)`. `known` holds the snapshot's node keys plus every `node_written` key. `seqs` holds the event seqs. If it returns anything, `banner()` each message and replace `direction` with `{ carry_status_from, start_at }` only, so no override runs.
  - **Effects:** `adjust` becomes `(fx) => fx.filter((e) => e.kind !== 'camera')`.
  - **Playing events:** in the normal-speed branch of `frame()`, after `stage.handle(ev, false, adjust)`, call `cine.play(shots, performance.now())` when `shotsFor(ev, direction)` is non-empty.
  - **Seeking:** `rebuild(t)` ends with `cine.snap(settledShot(events, t, direction))` instead of `stage.graph.fit(camera)`.
  - **Every frame:** `frame()` calls `cine.update(performance.now(), clock.playing)` before `subs.render(t)`.
  - **Live view:** `live()` is untouched.

- [ ] **Step 6: Check it in the browser.**
  - Run `npx tsc --noEmit && npm test`. Expected: clean, all pass.
  - Start the stage (`npm run dev`) with the API on :8000. Open `http://localhost:5173/?call=20261211-124822-console-cab5db96` at 1920×1080, press Space, and seek with the arrow keys.
  - Expected:
    - a wide shot before playback;
    - at 24 s a push-in on Jonas, then a pull-out;
    - at 39 s a push-in on § 35a, not on Jonas;
    - nothing framed under the subtitles;
    - ArrowLeft during a move snaps without a late jump.

- [ ] **Step 7: Commit.** `git add stage/src/cinema.ts stage/src/main.ts stage/test/cinema.test.ts` and `git commit -m "feat(stage): the replay camera moves between wide and close shots"`.

### Task 4: Afterglow

**Files:**
- Modify: `stage/src/graph.ts`, `stage/src/stage.ts`
- Test: `stage/test/glow.test.ts`

**Interfaces:**
- Produces:
  - `glowLevel(litAt: number | undefined, now: number): number`, exported from `graph.ts`;
  - constants `DIM = 0.3`, `REMEMBERED = 0.75`, `ACTIVE_MS = 2500`;
  - `Graph.light(keys: string[], instant?: boolean): void`;
  - `createGraph(container, snapshot, positions?, onActive?: (key: string) => void)`.

`graph.ts` imports NVL, which may need a DOM. If importing it under node fails, move `glowLevel` and its constants into a new DOM-free `stage/src/glow.ts`, and have `graph.ts` import from there. Record that as a ruling.

- [ ] **Step 1: Write the failing tests**

```ts
test('an untouched node stays dim', () => expect(glowLevel(undefined, 1000)).toBe(0.3))
test('a node is fully lit for 2.5 s after a light-up', () => expect(glowLevel(1000, 3499)).toBe(1))
test('then it settles at the remembered level', () => expect(glowLevel(1000, 3500)).toBe(0.75))
test('a node lit while seeking is already remembered', () => expect(glowLevel(-Infinity, 0)).toBe(0.75))
```

- [ ] **Step 2: Run them to see them fail.** Run `npx vitest run test/glow.test.ts`. Expected: FAIL, because `glowLevel` is not exported.

- [ ] **Step 3: Implement.**
  - **State:** `lit` becomes `litAt: Map<string, number>`. `nodeStyle` mixes by `glowLevel(litAt.get(key), performance.now())`.
  - **`light(keys, instant)`:** stores `-Infinity` when instant, else `performance.now()`.
  - **Re-lighting:** lighting a node that isn't active right now makes it active again, calls `onActive(key)` and schedules a restyle after `ACTIVE_MS`. Lighting a node that is already active does nothing, so packet spam can't retrigger halos.
  - **`Stage`:** passes `instant` through every `g.light` call in `apply`. It passes `onActive = (key) => this.overlay?.halo(key, this.graph.view.colorOf(key), 1, ACTIVE_MS)`.

- [ ] **Step 4: Run all tests and the type check.** Run `npm test && npx tsc --noEmit`. Expected: all pass, and the type check is clean.

- [ ] **Step 5: Commit.** Run `git commit -am "feat(stage): lit nodes glow, then stay remembered"`.

### Task 5: Name tags

**Files:**
- Modify: `stage/src/motion.ts` (`GraphView`, `Overlay.frame`), `stage/src/graph.ts` (view additions, NVL captions)
- Test: `stage/test/motion.test.ts`

**Interfaces:**
- Produces:
  - `tagVisible(label: string, lit: boolean, screenRadius: number): boolean` in `motion.ts`;
  - `TAG_MIN_RADIUS = 18`;
  - `GraphView` gains `keys(): string[]`, `caption(key): string`, `label(key): string` and `isLit(key): boolean`.

- [ ] **Step 1: Write the failing tests**

```ts
test('story nodes get a tag once they are big enough', () => {
  expect(tagVisible('Mandant', false, 18)).toBe(true)
  expect(tagVisible('Mandant', false, 17.9)).toBe(false)
})
test('paragraphs get a tag only when lit', () => {
  expect(tagVisible('Paragraph', false, 40)).toBe(false)
  expect(tagVisible('Paragraph', true, 40)).toBe(true)
})
```

- [ ] **Step 2: Run them to see them fail.** Run `npx vitest run test/motion.test.ts`. Expected: FAIL, because `tagVisible` is not exported.

- [ ] **Step 3: Implement.**
  - **Drawing:** after the anims and before the particles, `Overlay.frame` draws a tag for every key where `tagVisible(label, isLit, rad(key))` holds.
  - **Style:** the full caption, centred, `rad + 8 px` below the node centre's lowest point. Font 600, `26 * h / 1080` px, fill `#e6edf7` over a 4 px `#0b0f1a` stroke.
  - **Fade:** each tag fades in over 300 ms from when it first became visible. A per-key timestamp resets once the tag is hidden.
  - **`graph.ts`:** implements the four view methods. In `toNode`, nodes other than paragraphs get `captions: []`, so NVL no longer draws their names; paragraphs keep `[{ value: n.caption }]`.

- [ ] **Step 4: Run all tests and the type check, then check in the browser.**
  - Run `npm test && npx tsc --noEmit`. Expected: all pass, and the type check is clean.
  - In the replay, expected:
    - at 24 s "Jonas Weber" and the document names are readable in full;
    - the wide shot shows no tags;
    - at 39 s the § 35a tag shows.

- [ ] **Step 5: Commit.** Run `git commit -am "feat(stage): readable name tags in close shots"`.

### Task 6: Runbook and call 1's hand-directed shots

**Files:**
- Modify: `docs/STAGE.md`, step 7 and the line on camera direction.
- Create: `stage/direction/20261211-124822-console-cab5db96.json`

- [ ] **Step 1: Update STAGE.md.**
  - Describe the camera in two sentences: it follows default rules, and a direction file overrides single events.
  - Show the `shots` format with one example, and say that the old `camera` cues still work.
  - Say that the stage refuses a direction file naming a node or seq the call doesn't have, and shows why in the banner.

- [ ] **Step 2: Write call 1's direction file with two overrides.**
  - **seq 47 (the § 9 lookup):** `close` on `Paragraph:9` at 0 ms for 1300 ms, then `wide` at 1800 ms over 4000 ms. The whole cloud lights up in frame.
  - **seq 72 (`call_ended`):** `wide` at 2500 ms over 9000 ms.

- [ ] **Step 3: Check it in the browser.** Expected:
  - no banner;
  - the § 9 lookup ends in a wide shot with the gold cloud;
  - the replay ends on a slow pull back that shows the remembered nodes.
  - Leave fine-tuning to the user by eye.

- [ ] **Step 4: Commit.** `git add docs/STAGE.md stage/direction` and `git commit -m "docs(stage): camera direction format; call 1's hand-directed shots"`.
