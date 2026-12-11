# Stage replay: a cinema camera

**Status:** approved approach, short design. The spike on the local branch `spike/cinema-camera` (throwaway) proved the rhythm. Keep its values as starting points, not its code.

## Why

The recorded demo is the centre of the talk, and the replay of call 1 looked flat: the camera moved once, the names were unreadable, and the law nodes ran under the subtitles. The user wants the video to feel like "a brain scan with a camera operator". The whole graph shows that it is big. Close-ups make it about Jonas. The camera moves in and out so every light-up and connection is on screen when it happens.

## Goals

- **Rhythm:** a wide shot for scale and a close shot for each beat, with the camera moving between them smoothly.
- **Readable names:** in a close shot, the audience can read every story node's full name.
- **Brain scan:** what the call touches stays visible. The final pull back shows a map of everything Lena used.
- **Clear of the subtitles:** every shot frames its nodes between the hop strip and the subtitle band.

## Non-goals

- Zooming or cutting in a video editor. Editing only scales pixels; names would stay unreadable.
- The live rehearsal view. It keeps today's camera (my call: rehearsal needs a stable view, not motion).
- New effects that light up anything. Only real events light nodes, as before.

## Anti-goals

The design fails, even if it works, if:
- the camera points at a node no event touched;
- the camera is restless, moving so often that the audience can't follow the graph;
- a shot puts its nodes under the subtitles.

## Approaches

1. **Automatic shot rules.** Each event type gets a fixed camera move. *For:* nothing to write by hand, and it works for both calls. *Against:* every lookup gets the same move.
2. **A hand-written shot list per call.** *For:* full control. *Against:* every moment needs authoring and tuning by eye.
3. **Rules as the default, plus a few hand-directed shots per call (chosen).** The rules give a good first cut. The direction file overrides only the shots that matter, such as the § 9 pull-out and the final pull back.

Zooming in a video editor afterwards was ruled out: it scales pixels, so the names would stay unreadable.

## Design

### Camera

- **A new module `stage/src/cinema.ts`** owns the replay camera and replaces the director's `camera` effect in replay mode.
- **Easing.** A move tweens zoom and pan with `nvl.setZoomAndPan` every frame, ease-in-out cubic. It interpolates the logarithm of the zoom, so push-ins feel steady. A new move cancels the running one.
- **The safe area.** A shot frames its nodes inside the rectangle below the hop strip (90 px at 1080p) and above the subtitle band (380 px at 1080p), with 60 px side margins. All values scale with the window height. The math is a pure function: with NVL's `screen = (p − pan) · zoom + view / 2`, it puts the nodes' bounding box at the centre of the safe area.

### Default shot rules

The rules are pure functions from an event to a list of timed shots, so they can be tested without a browser. The spike's values:

| Event | Shots |
|---|---|
| Replay loaded | **Wide**: all nodes, cropped 1.3×. Held until playback starts, because the layout settles over the first frames. |
| `query` | At 0 s: **close** on the origin for 1.3 s, with at least 420 graph units in view. The origin is the paragraph for `why`, otherwise the client. At 1.7 s: **fit** all returned nodes for 2.6 s, with at least 300 units in view. |
| `node_written` | **Close** on the new node and its neighbours for 1.6 s, with at least 520 units in view. |
| 9 s with no shot, while playing | **Wide** over 5 s. |
| `call_ended` | At +2.5 s: **wide** over 7 s, the slow pull back. |

### Hand-directed shots

- **The direction file overrides the rules per event.** `stage/direction/<call>.json` gets `shots: [{ "seq": 47, "list": [{ "shot": "fit", "keys": [...], "at": 0, "ms": 4000 }, { "shot": "wide", "at": 4500, "ms": 6000 }] }]`.
- **`shot` takes three values:** `wide`, `close` (keys, with the close minimum span) or `fit` (keys).
- **An override replaces that event's rule shots.** Other events keep their rules.
- **The existing cue format still works.** `camera: [{ seq, fit, ms }]` reads as one `fit` shot at 0 ms. STAGE.md already documents it.
- **Validation.** A shot may only name nodes in the call's snapshot or written by its events. The stage refuses a direction file that names any other node and shows the refusal in the banner. This keeps the camera from pointing at something that didn't happen.

### Seeking

After a seek, the camera snaps without animation to the last shot the rules and overrides would have reached by that time. After 9 quiet seconds, that shot is wide.

### Name tags

- **The overlay canvas draws the names**, not NVL. It draws them below the node in a fixed screen size (26 px at 1080p), in full, without truncation.
- **Which nodes get a tag:** story nodes (all but paragraphs) and lit paragraphs.
- **When a tag shows:** only when the node is drawn at least 18 px in radius on screen, so wide shots stay clean. It fades in over 300 ms as the camera pushes in.
- **NVL keeps the short `§` captions** inside the paragraph nodes.

### Afterglow

Nodes get three brightness levels instead of two:
- **untouched:** 0.3, as today;
- **active:** full colour plus a halo, from the moment an event lights the node until 2.5 s later;
- **remembered:** 0.75 afterwards.

The final wide shot then shows the call's footprint as a map of remembered nodes.

### Honesty

The camera and the name tags add no effects; they only frame and label nodes that exist. The afterglow levels come only from the existing light-up events. The existing honesty test in `director.test.ts` keeps covering the effects. A new test covers the direction validation.

## Tests

- Safe-area fit: the bounding box centre lands on the safe-area centre, and the zoom respects the minimum span and the 6× cap.
- Origin choice: `why` gives the paragraph, other lookups the client.
- Rule schedule per event type, including the quiet-drift and `call_ended` timings.
- An override replaces only its own event's shots; the old `{ seq, fit, ms }` cue still works.
- Direction validation rejects a shot naming an unknown node.
- Seek snap: the camera state at time *t* equals the final shot of the last event before *t*, or wide after 9 s of quiet.
- Tag visibility follows the on-screen radius threshold.
- Afterglow: active for 2.5 s after a light-up event, remembered after that.

## Left to the builder

- Exact easing curves, tag font and colour, halo style.
- Tuning thresholds by eye: crop, minimum spans, durations.
- How to structure the move queue.

## Then

Write the hand-directed shots for call 1, `stage/direction/20261211-124822-console-cab5db96.json`, by eye on the finished camera: § 9 and the final pull back at least. Update the direction section in `docs/STAGE.md`.
