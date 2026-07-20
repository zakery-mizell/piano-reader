# Piano Reader security, performance, and UI audit

Date: 2026-07-17

Scope: the local FastAPI service, upload/transcription/inference pipeline, static
browser UI, persistence model, launch scripts, and existing automated tests.
This was a read-only product audit: no application behavior was changed.

## Executive summary

The app is functional and its existing tests are green, but it currently treats
"bound to localhost" as more of a security boundary than it really is. The top
security work is to reject non-local Host/Origin values and to bound request,
queue, storage, and model-work consumption. The top speed work is the symbolic
chorus-grid search: on the pinned 195-second fixture it took 30.4 seconds and
made about 133 million calls, before transcription time is counted. The top UI
work is protecting unsaved edits and making the piano-roll editor operable by
keyboard and assistive technology.

Priority counts:

- P0: 2 findings
- P1: 11 findings
- P2: 5 findings

No obvious path traversal, shell injection, or stored/DOM XSS was found in the
reviewed surfaces. Analysis IDs are tightly validated, uploaded filenames are
reduced to basenames, ffmpeg is invoked without a shell, and dynamic user text is
normally inserted with `textContent`.

## Findings

### P0 — Security

#### SEC-01: A hostile website can reach an unauthenticated localhost API

Affected code: `backend/app.py:59-62`, `backend/app.py:416-644`, `run.sh:50-52`.

The server binds only to `127.0.0.1`, which prevents direct access from another
machine, but it does not authenticate local browser requests, validate the Host
header, or validate Origin/Referer on state-changing requests. A cross-origin
`multipart/form-data` POST is a browser "simple request" and can be sent even
when the response cannot be read because of CORS. DNS rebinding is more serious:
without Host validation, an attacker-controlled hostname can be rebound to
127.0.0.1 and become same-origin with the API, exposing saved analyses/audio and
the save/delete endpoints.

Fresh evidence:

- `GET /` returned `200` with `Host: attacker.example`.
- A multipart POST with `Origin: https://attacker.example` reached the upload
  handler and returned the handler's `400 {"error":"empty upload"}` response.
- There is no authentication, TrustedHost middleware, or origin/CSRF check.

Impact: unauthorized reading or mutation of local analyses under DNS-rebinding
conditions; model/disk denial of service from an ordinary hostile page.

Recommendation: allow only `127.0.0.1`, `localhost`, and explicit IPv6 loopback
Host values; reject non-local Origin/Referer values on mutations; require a
per-launch random session token; and add negative integration tests for hostile
Host, Origin, and rebinding-style requests.

#### SEC-02: Uploads, request bodies, the work queue, and retained jobs are unbounded

Affected code: `backend/app.py:188-204`, `backend/app.py:449-512`,
`backend/app.py:537-607`, `backend/app.py:60-62`.

The upload loop streams until EOF without a byte cap. The service also has no
decoded-duration limit, JSON body limit, bounded executor queue, per-session job
limit, total storage quota, or automatic retention policy. The single default
worker makes the queue especially easy to saturate, while a valid job can invoke
an 11 GB model. Timeline arrays other than notes also have no item-count limit.
Failed analysis jobs retain their uploaded audio but are not shown in the saved
library, so the user cannot remove them there.

Impact: disk exhaustion, memory pressure, a long unusable queue, and invisible
storage growth. These can be triggered locally and compound SEC-01.

Recommendation: reject oversized bodies while streaming with `413`; cap decoded
duration and timeline counts; use a bounded queue with `429`; expose cancel and
delete for failed/queued jobs; enforce a configurable storage quota/retention
policy; and clean up failed jobs unless the user explicitly keeps them.

### P1 — Security and operational integrity

#### SEC-03: The browser surface can be framed and lacks basic response hardening

Affected code: `backend/app.py:652-679`.

Responses do not set a Content Security Policy, `frame-ancestors`/X-Frame-Options,
`X-Content-Type-Options`, or a Referrer Policy. The server also advertises
`server: uvicorn`. No exploitable script-injection sink was found, but the app can
be embedded for clickjacking and has no defense-in-depth if a future UI change
introduces a sink.

Recommendation: add a restrictive local-only CSP (including
`frame-ancestors 'none'`), `nosniff`, a no-referrer policy, and suppress the
server banner where practical. Keep WaveSurfer compatible by testing the exact
script/style policy rather than falling back to a permissive CSP.

#### SEC-04: Dependency resolution is not reproducible

Affected code: `pyproject.toml:1-25`, `run.sh:28-30`.

Nearly every direct dependency is unpinned, there is no checked-in lockfile, and
the launcher resolves/install dependencies on every start. A fresh install can
therefore produce different code and transitive dependencies without a source
change. This is a supply-chain and reliability risk; it is not a claim that a
specific installed package is currently vulnerable.

Recommendation: generate and commit a Python 3.11 lock with hashes, install from
that lock in frozen mode, separate runtime and test dependencies, and add routine
dependency advisory scanning plus an explicit update process.

#### SEC-05: Raw exception text is returned to the browser

Affected code: `backend/app.py:232-236`, `backend/app.py:489-491`,
`backend/app.py:605-606`.

Unexpected decoder, model, and filesystem exceptions are returned verbatim.
They can disclose local paths, dependency details, or device information.

Recommendation: return stable public error codes/messages and log the detailed
exception locally with a correlation ID.

### P1 — Performance

#### PERF-01: Chorus-grid detection repeats full chord analysis thousands of times

Affected code: `backend/inference/chorus.py:121-130`,
`backend/inference/chorus.py:293-343`, `backend/inference/chords.py:113-140`,
`backend/inference/events.py:54-71`.

On `tests/fixtures/note_events/long_form_3min.json` (195.0 seconds, 499 notes),
`analyze_notes` took 30.4 seconds under cProfile and made 133,062,891 calls.
The dominant work was:

- 8,725 `identify_chord` calls: 28.8 seconds cumulative;
- chorus detection: 26.6 seconds;
- 27 full `_bar_chords` passes: 25.9 seconds;
- 27,099 repeated `normalize_notes` calls: 10.4 seconds;
- about 16.1 million note-window overlap calculations.

Every bar-count/phase candidate repeatedly normalizes/sorts the same notes and
scans the whole list for each window.

Recommendation: normalize once at the inference boundary; build onset/offset or
interval indexes; precompute window pitch-class/bass summaries; make chord
identification accept pre-normalized/windowed data; reuse summaries across phase
candidates; and consider a coarse-to-fine phase search. Preserve exact output on
all pinned fixtures and add a dedicated long-form benchmark gate.

#### PERF-02: Every upload is fully decoded twice and validation blocks the event loop

Affected code: `backend/app.py:201-204`, `backend/app.py:481-511`,
`backend/analyze.py:38-60`, `backend/pipeline/decode.py:99-149`.

The async upload handler calls synchronous `decode_audio` for validation, then
the worker calls `analyze_audio`, which decodes the file again. One decode of the
195-second WAV took 0.23 seconds, produced a 34.4 MB sample array, and the process
peaked at about 199 MB RSS in the measurement. During the first decode, the
single event loop cannot promptly serve status/library/health requests.

Recommendation: enforce the streaming byte cap in the request path, queue the
job, and perform the one full decode in the worker. If immediate container
feedback is important, use a bounded metadata/probe step rather than materializing
all PCM twice. Add a concurrency test proving health/status remain responsive
during upload validation.

#### PERF-03: Playback work scales linearly with every note on every frame

Affected code: `frontend/app.js:2740-2838`, `frontend/app.js:3031-3128`.

Each animation frame calls `estimateDuration`, scans all notes for active notes,
queries/toggles every piano-key DOM node, and queries/toggles every chord pill.
Listening mode also scans the entire note list and searches tracks every frame.
This is acceptable for the observed 505-note analysis but scales poorly toward
the API's 20,000-note limit.

Recommendation: cache duration; maintain a time-sorted note index and moving
active-note cursor; cache key/pill element references; use binary search for
seek jumps; and measure frame time on a large synthetic but schema-valid result.

#### PERF-04: Undo and save duplicate the largest parts of a result

Affected code: `frontend/app.js:263-304`, `frontend/app.js:1300-1315`,
`frontend/app.js:1358-1401`, `backend/analyze.py:18-35`.

Every edit deep-clones all editable fields, including both `notes` and its
`note_events` compatibility alias, and keeps up to 50 full snapshots. A save sends
the full notes array and receives the full result again. Edited server results may
also retain a third note copy in `detected_timelines.notes`.

Recommendation: keep one canonical notes array in memory, generate compatibility
aliases only at serialization boundaries, store inverse edit operations/diffs in
undo history, PATCH only changed fields, and return a small save acknowledgement
or version rather than the full result.

### P2 — Performance and storage

#### PERF-05: The saved-library endpoint reparses every complete result

Affected code: `backend/app.py:396-436`, `frontend/app.js:971-1044`.

Each library load scans every analysis directory and loads each result JSON just
to calculate key, form, duration, note count, and engine. The UI reloads this
endpoint after opening and saving. This cost grows with both library count and
result size.

Recommendation: write the summary into metadata when a result changes, maintain
a small index, and paginate. Treat result JSON as the detailed record, not the
library database.

#### PERF-06: Versioned static assets are nevertheless forced to re-download

Affected code: `backend/app.py:652-679`.

The index already rewrites asset URLs with an mtime version, but all static files
receive `Cache-Control: no-store`. That forces roughly 173 KB of JS/CSS to be
reloaded on every visit even though the URL changes when the asset changes.

Recommendation: keep `index.html` no-store, but serve versioned assets as
long-lived immutable resources. Add a response-header test so stale unversioned
assets cannot return.

### P1 — UI and accessibility

#### UI-01: Unsaved corrections can be discarded without warning

Affected code: `frontend/app.js:356-370`, `frontend/app.js:859-925`,
`frontend/app.js:1046-1069`.

Opening another analysis, starting another upload, reloading, closing the tab, or
navigating away replaces the in-memory result without checking `state.dirty`.
The UI tells the user to save/export, but it does not protect the work.

Recommendation: centralize workspace transitions behind a dirty-state guard;
add `beforeunload` protection; offer Save, Export, Discard, and Cancel; and test
each transition with dirty and clean states.

#### UI-02: Core piano-roll editing is not keyboard or screen-reader operable

Affected code: `frontend/index.html:141-224`, `frontend/app.js:1901-2114`,
`frontend/app.js:2292-2554`.

Pills and roll annotations are generic divs with pointer listeners, no tabindex,
no role, and no keyboard editing path. Renaming relies on double-click; timing
and note changes rely on dragging a canvas. The browser accessibility snapshot
exposed the tracks as generic content, not editable controls.

Recommendation: provide a synchronized semantic list/table editor for chords,
scales, sections, notes, and boxes; make items focusable/selectable; add documented
keyboard operations for move/resize/rename/delete; announce selection and edit
results; and retain the canvas as the visual surface.

#### UI-03: The upload drop zone has invalid nested interactive semantics

Affected code: `frontend/index.html:26-61`, `frontend/app.js:373-410`.

The entire drop zone is `role="button"` and contains two real buttons plus two
file inputs. In the accessibility tree it appeared as a button containing four
other buttons. Its keydown handler also receives bubbled key events from child
controls, which can trigger the file picker redundantly.

Recommendation: remove button semantics from the container; use one explicit
label/button as the keyboard file-picker target; keep drag/drop on a non-button
region; and guard keyboard handlers by event target. Add an accessibility-tree
test for non-nested controls.

#### UI-04: Progress stalls at 20% for nearly the entire analysis and cannot be cancelled

Affected code: `backend/app.py:223-242`, `frontend/app.js:927-959`.

The backend sets progress to 0.2 when processing starts and does not update it
until completion/failure. For multi-minute work, the bar therefore looks frozen.
There is no queue position, elapsed time, phase name, cancel, retry, or automatic
recovery from a transient polling failure.

Recommendation: publish real phases (decode, tuning, model load, transcription,
symbolic inference, save), elapsed time and queue position; support cancellation;
and retry polling with bounded exponential backoff before showing a terminal
status error.

### P2 — UI

#### UI-05: Long summary values are silently clipped

Affected code: `frontend/index.html:113-120`, `frontend/style.css:899-932`.

The current form value, `12-bar blues (modified, elastic meter)`, was visibly
truncated at desktop width. At a 390 px viewport, its input measured 178 px wide
but its content required 271 px. There is no tooltip, wrapping, expansion, or
separate read view, so a user cannot see the complete value without manually
moving the text cursor.

Recommendation: show the complete value in a wrapping read view with an explicit
Edit affordance, or auto-size the editor within a capped layout; provide a title
or accessible description as a fallback.

#### UI-06: Touch targets and drag handles are too small

Affected code: `frontend/style.css:625-639`, `frontend/style.css:1168-1184`.

Pill resize handles are 7 px wide and roll-note delete buttons are 16×16 px.
These are difficult on a phone or trackpad and provide no keyboard fallback.

Recommendation: use at least 24 px hit areas around visible handles and 44×44 px
touch targets where layout permits; keep the visual handle narrow if desired.

#### UI-07: The library does not expose all storage it consumes

Affected code: `backend/app.py:416-436`.

The current data directory occupied about 272 MB across 39 analysis directories,
while only six directories had the metadata required to appear in the saved
library. The code intentionally hides legacy artifacts; failed jobs are also
hidden because they have no result. The user therefore has no in-app view of all
retained storage.

Recommendation: add a storage-management view that distinguishes completed,
failed, queued, legacy, and orphaned items; show total bytes; and allow safe
deletion/migration after confirmation.

## Improvement plan

### Phase 1: Close the local-web security boundary (P0)

1. Add strict Host and Origin/Referer validation and a per-launch session token.
2. Add streaming upload/body/duration/item limits, a bounded job queue, and clear
   `413`/`429` errors.
3. Add storage quotas, failed-job cleanup, and explicit cancel/delete semantics.
4. Add CSP/frame denial, nosniff/referrer headers, and public-safe error messages.
5. Prove: hostile Host/Origin requests fail; over-limit uploads leave no files;
   a full queue rejects quickly; normal localhost upload/play/save/delete still work.

### Phase 2: Remove the dominant latency (P1)

1. Add a repeatable benchmark for the pinned 195-second symbolic fixture and
   record output hashes/semantic parity before optimization.
2. Normalize notes once and introduce indexed/incremental window summaries.
3. Reuse chord summaries across chorus-grid candidates and use coarse-to-fine
   phase evaluation if parity is maintained.
4. Decode audio only once in the worker and keep the API event loop responsive.
5. Initial target: reduce the 30.4-second symbolic baseline to 3 seconds or less
   on this machine without changing pinned fixture output or transposition behavior.

### Phase 3: Prevent data loss and make long jobs understandable (P1)

1. Add the central dirty-workspace guard and `beforeunload` protection.
2. Add real progress phases, elapsed/queued state, cancel, retry, and resilient polling.
3. Expose failed/legacy/orphaned storage with byte totals and safe cleanup.

### Phase 4: Make the editor accessible and phone-friendly (P1/P2)

1. Fix upload-zone semantics.
2. Add a semantic keyboard-editable companion view for every visual track.
3. Add keyboard move/resize/rename/delete, focus states, live announcements, and
   larger touch hit areas.
4. Show full summary values and validate at 390, 768, and 1440 px widths, keyboard
   only, reduced motion, and screen-reader accessibility-tree level.

### Phase 5: Reduce browser/library scaling costs (P2)

1. Cache duration and build time indexes for playback; avoid per-frame full scans
   and DOM queries.
2. Replace whole-result undo snapshots and saves with operation diffs/PATCHes.
3. Store library summaries in metadata/indexes and paginate.
4. Cache versioned static assets immutably while keeping the HTML shell no-store.

### Phase 6: Verification and release gate

1. Run the full existing suite and the new security/performance/accessibility tests.
2. Require exact fixture and transposition-invariance parity for inference changes.
3. Exercise upload, cancellation, errors, editing, save/reopen, export/import, and
   delete in a real browser at desktop and phone widths.
4. Capture before/after latency, peak memory, frame time, queue behavior, and disk
   growth; document accepted limits in the README.

## Verification record

- Full suite: `48 passed, 3 warnings in 517.68s (0:08:37)`.
- Warnings: deprecated `pkg_resources` use in `resampy`; MuScriptor autocast
  disabled because CUDA was unavailable (twice).
- Desktop and 390 px browser layouts were exercised with a real saved analysis;
  browser console produced no warning/error entries in that flow.
- One 195-second decode: 0.23 seconds, 34,403,840 sample bytes, about 199 MB
  maximum resident set size in the measured process.
- Symbolic long-form profile: 30.4 seconds and 133,062,891 calls.

## Audit limitations

This is a focused source/runtime review, not an exhaustive penetration test. It
did not fuzz ffmpeg/model dependencies, audit the MuScriptor/PyTorch source, or
run an external package-advisory scanner. Those are appropriate follow-ups after
dependency locking makes the scanned dependency set reproducible.
