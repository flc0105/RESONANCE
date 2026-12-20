## 0.2.0 — Development patch 435

- All 177 library tests and 201 metadata tests passed. Cases include conflicting Credits, standalone Composer and raw tags, protected names, repeated raw keys, explicit empty overrides, genre inheritance across pages and consistent release years without directory inference.
- Organizer tests covered native product dates on fetch and cache reuse, removal of the external album date, an empty metadata catalog and ISRC conflicts with no editable track mappings. Provider responses were simulated.
- All 650 frontend tests passed. Online and offline Vite builds completed. Chromium verified field removal, saving and clearing unrelated values, restoration of hidden values and sources, album footer dates and the effective track projection.
- Backend discovery by package covered 663 tests. 621 passed and 34 were skipped. The five failures and three errors matched the v434 baseline by test name. They remain in API, FLAC Manager and playback tests.

## 0.2.0 — Development patch 434

- All 201 metadata tests and 170 library tests passed. The restart matrix removed each of 15 declarations in turn, verified that reads, editing, source settings, mapped providers and fill ignored the omitted field, then checked its stored value and source after restoration.
- All 650 frontend tests passed. Both online and offline Vite builds completed. Chromium verified removal of the producer and track release date declarations, editing copyright, clearing the track page and restoration of both original values and sources after restart.
- Backend discovery by package covered 656 tests. 614 passed, 34 were skipped and the same five failures and three errors as v433 remained.

## 0.2.0 — Development patch 433

- All 15 metadata declarations were tested individually across restarts. Checks covered field visibility, Provider validation, the source policy, batch fill, visible-field saves and clearing, and recovery of the stored value and source. Strict JSON rejected comments and duplicate keys.
- The regression suite verified that ordinary read, edit and discovery paths exclude the four legacy creator fields. Batch fill kept their sources, hid their values in previews, and saved them on confirmation. Tag input required an explicitly configured source. Apple exact match and best guess both worked with the external ISRC mapping omitted.
- Backend discovery covered 656 tests with 614 passes, 34 skips, five failures and three errors. The same failure and error cases were reproduced on the v432 baseline.
- All 650 frontend tests passed. Both online and offline Vite builds completed. Chromium exercised the actual editor from a production build, verified field labels and order, and confirmed that saving copyright and clearing visible fields preserved the hidden release date and legacy producer. Restoring the date declaration exposed its original value and source after restart.

## 0.2.0 — Development patch 432

- All 15 album and track fields passed the isolation matrix. Each restart with one declaration omitted verified metadata reads, provider mapping, source policy, Browse where applicable, writes to another field, batch fill, clear, and recovery of the stored value and source. Empty declarations and hidden-value transfer and merge conflicts were also checked.
- Focused backend regression suite passed 88 tests. The full backend run covered 653 tests with 611 passes, 34 skips, and the same five failures and three errors reproduced on v431 under the same interpreter and dependencies. The final expanded field matrix passed separately.
- All 651 frontend tests passed. Both online and offline Vite builds completed. Chromium against the built app and an isolated library verified the editor and Save, Clear and restart workflow with the track release date omitted and restored.

## 0.2.0 — Development patch 431: Restore the original Genre legend hover

- Restored the legend CSS and reduced-motion rule byte-for-byte from v428 (identical in v427). The active sector rule is unchanged from v430. The script, template, geometry, tooltip, routing and track styles are unchanged.
- Three relevant regressions passed; focused Home/Genre and Track Display suite: 26 passed, 1 failed, the same missing-v426-baseline geometry assertion recorded in v430. No new focused failures. Real-browser visual testing was not performed.

## 0.2.0 — Development patch 430: Simplify Genre hover styling

- Compared with v429, only Genre component styles change: brightness-only active sector, no saturation, outline, shadow or active legend background; active legend text color remains. The script and template, ring geometry, shared Tooltip, link navigation, track list/table and BookOpen are unchanged.
- All source files were reconstructed for testing from v423 plus attached v424, v425, v427, v428 and v429 patches. The v426 ZIP is not attached, so the older `genre-ring.js` in this test baseline still exposes `midAngle`. Both before and after v430, the same existing geometry assertion fails. Focused suite: 26 passed, 1 failed (same pre-existing assertion). Full frontend Node suite with a writable TMPDIR: 651 total, 648 passed, 2 skipped, 1 failed (same assertion). These tests do not establish a complete v429 baseline or browser appearance. Production build was attempted but blocked by missing Vite. No real-browser visual verification.

## 0.2.0 — Development patch 429: Fix Genre tooltip cursor and strengthen single-sector hover

- Focused Home/Genre regression coverage verifies the actual `UiTooltip` anchor receives `cursor: default` through the explicit `anchorCursor` prop, not a class on the multi-root component; the active sector gets stronger brightness/saturation and an accent outline, the active legend gets a subtle background, and inactive sectors receive no opacity or transform changes.
- The v428 List-mode BookOpen placement and 1.6 stroke-width remain unchanged; Table mode remains unchanged. Focused Home/Genre + Track Display tests: 27/27 passed. Full frontend Node suite: 651 total, 649 passed, 2 skipped, 0 failed. `node --check` passed for both modified test modules and extracted Vue `<script setup>` blocks; template tag nesting and Genre CSS brace/no-movement checks passed. `npm run build` was attempted but cannot run because Vite is absent (`vite: not found`); browser visual verification is therefore unavailable.

## 0.2.0 — Development patch 428: Restrict genre hover to one sector and restore normal cursor

- Focused Home/genre + Track Display tests: 27/27 passed. Added behavior-level coverage that moving between legend/ring indices activates exactly one segment at a time, clears selection outside indexed targets, keeps legend navigation, removes inactive-sector opacity changes, and applies the normal cursor to the Genre tooltip anchor.
- Album List BookOpen now declares the same 1.6 stroke width as the Table icon; Table template and Table styling remain unchanged. Existing list placement and shared dimensions are preserved.
- Full frontend Node suite: 651 total, 649 passed, 2 skipped, 0 failed. Focused Home/genre + Track Display tests: 27/27 passed.
- `node --check` passed for both modified test modules and extracted Vue `<script setup>` blocks in GenreRank.vue and TrackTable.vue. Static Vue template tag-balance checks passed for both modified SFCs; shared `ui.css` brace balance passed (327 pairs). The Table branch of TrackTable.vue was compared against v427 and is unchanged; only the List-mode BookOpen receives an explicit 1.6 stroke-width.
- Production build attempted from `frontend/` but blocked because Vite is not installed (`vite: not found`). Real-browser hover and visual verification remain unavailable in this environment. No backend, API, database, metadata schema or dependency changes.

## 0.2.0 — Development patch 427: Restore genre donut layout and align BookOpen weight

- Full frontend Node suite: 650 total, 648 passed, 2 skipped, 0 failed. Focused Home/genre + Track Display + shared Tooltip regression tests: 56/56 passed.
- Regression coverage verifies the Genre tooltip anchor remains a full-width flex item inside the donut panel, the chart/legend keep their layout, ring and legend share hover state, legend RouterLink navigation remains intact, and sector geometry stays stationary. Album List BookOpen uses the same 15×15 SVG and 1.6 stroke width as the Table icon; TrackTable.vue and the Table icon rule are unchanged.
- `node --check` passed for modified test modules and genre geometry module; extracted Vue `<script setup>` blocks passed syntax checks; GenreRank/UiTooltip template tag balance and shared CSS brace balance passed (327 pairs).
- Production build attempted but blocked because frontend dependencies are not installed (`vite: not found`). Vue SFC compilation and real-browser app rendering/pointer verification remain unavailable. No backend, API, database, metadata schema or dependency changes.

## 0.2.0 — Development patch 426: Album list related-version icon and restrained genre hover

- Full frontend Node suite: 650 total, 648 passed, 2 skipped, 0 failed. Focused Home/genre and track-display tests: 26/26 passed, covering stationary genre geometry, shared ring/legend selection, tooltip gating/content, legend navigation preservation, list-only BookOpen placement/size and unchanged table-mode action placement.
- `node --check` passed for the genre geometry module and both changed frontend test modules. Node syntax checks passed for `<script setup>` blocks in `GenreRank.vue`, `UiTooltip.vue` and `TrackTable.vue`; template tag-balance checks passed for `GenreRank.vue` and `UiTooltip.vue`; shared `ui.css` brace balance passed.
- Production build attempted but blocked because frontend dependencies are not installed (`vite: not found`). Vue SFC compilation and real-browser pointer/visual verification were not available. No backend, API, database, metadata schema or dependency changes.

## 0.2.0 — Development patch 425: Album list spacing and genre hover

- Full frontend Node suite: 649 total, 647 passed, 2 skipped, 0 failed. Focused Home/genre and track-display tests: 25/25 passed, covering ring segment midpoint/offset geometry, shared tooltip wiring, displayed genre name and playback duration, responsive album-list spacing, and centered number/play-icon placement.
- Changed JavaScript and test syntax checks passed; both modified Vue `<script setup>` blocks pass Node syntax checks, and their template tag nesting checks passed. The shared stylesheet passes brace-balance checks. Existing tooltip consumers retain the default anchored mode; cursor-following behavior is opt-in.
- Production build attempted but blocked because frontend dependencies are not installed (`vite: not found`). Vue SFC compilation and real-browser pointer/visual verification were not available. No backend, API, database, metadata schema or dependency changes.

## 0.2.0 — Development patch 424: Track display settings

- Full frontend Node suite: 645 total, 643 passed, 2 skipped, 0 failed. Added coverage for separate album/ordinary column preferences, shared reactive state, album-only table/list switching, fixed list layout, the four existing optional columns, and all TrackTable page entry points.
- Focused session-state and track-display tests: 20 passed. Extension/album action regressions: 45 passed. Changed JavaScript and all seven changed Vue `<script setup>` blocks pass Node syntax checks; Vue template tag nesting was statically checked.
- Production build attempted but blocked because frontend dependencies are not installed (`vite: not found`; Vue, Vue SFC compiler and lucide-vue-next are unavailable). Actual Vue compilation, browser rendering and live-library interaction remain unverified in this environment.
- No backend, API, database, metadata schema or dependency changes. The designated `apply_rch_patch.py` validator could not be located in the supplied project, conversation Files library, accessible Spaces or filesystem; no claim of validator or RCH ZIP verification.

## 0.2.0 — Development patch 412: Listening calendar proportions

- Full frontend Node suite: 606 passed, 2 skipped. Real Vue component runtime harness with project CSS and fixture API: 1480/1280/900/780/600/390/320 px, all square cells, horizontal and vertical gaps and corner radius each 20% of cell size (within 0.2 percentage points), grid fill within 2 CSS px after padding at non-scrolling widths, narrow internal scrolling, no page overflow; date hover/click and home shelf settings passed.
- Independent reference measured directly from original approved HTML Demo at 1800 px viewport (15px cell, 3px gap, 3px radius), then scaled that geometry to 1256px panel using a numeric scale factor, not the component CSS formula. Same 365 Demo dates and project dark/light CSS: all cell intensities, colors, borders, radius (within 0.02px), square dimensions and summary match; heading, month, footer bounds measured equal. Isolated Vue runtime, not production app or pixel-identical guarantee.
- Production build attempted, Vite missing. Actual Safari, real library and standalone v407 deployment unverified; designated apply_rch_patch.py unavailable. No backend, dependency, data or other UI changes.

## 0.2.0 — Development patch 411: Listening calendar visual fidelity

- Full frontend Node suite: 606 passed, 2 skipped. Isolated Chromium Vue runtime harness with project CSS and fixture API verified six shelf categories, default two, settings, date click, hover tooltip, 365 day buttons, square cells, internal scrolling, and no page overflow at 1480/1280/900/780/600/390/320 px.
- Same-data visual comparison against approved HTML Demo with only the requested full-width sizing adjustment: 1256 px panel, 365 original Demo fixture dates, actual project dark and light styles. All 365 cells match intensity, computed background, border width, radius and square dimensions; summary, grid, heading and footer geometry match. Project font/rendering differences remain; not a pixel-identical image claim.
- No backend or dependency changes. Production Vite build remains unavailable (dependencies absent); actual deployed application, Safari and real library not verified. Independent ZIP CRC and overlay check; standalone v407 archive and designated apply_rch_patch.py unavailable.

## 0.2.0 — Development patch 410: Home shelf and calendar layout

- Frontend full suite: 606 passed, 2 skipped; targeted Home/feature tests: 21 passed; App navigation suite: 60 passed. Covers six canonical shelf IDs, default two, invalid/duplicate input, last-item protection, active selection fallback, disabled detail routes, independent save/reset and request cancellation.
- Python library suite: 162 passed, 2 skipped, 60 subtests passed; Home-specific suite: 13 passed. Python compileall passed.
- Chromium isolated Vue 3.5.13 runtime compilation and actual Home, calendar, settings, checkbox and choice-group templates/setup with project CSS and fixture API, router, storage, icons and artwork. Verified default two categories, single category without redundant navigation, six categories, selection/title changes, final-checkbox protection, save/reset, date selection and 365 date buttons. At widths 1480/1280/900/780/600/390/320 px all date cells were square and page-level horizontal overflow was absent. At 1210 px calendar content width the grid measured 1209.25 px; narrower containers use internal scrolling with 11 px minimum cells. The isolated harness does not mount the full playback shell.
- Production build attempted; Vite is not installed. Full deployed browser integration, actual browser storage, real library and Safari not verified. Cumulative delivery uses the exact 11-file v408 historical delivery list plus v409 files and the v410 revisions. No standalone v407 full archive or designated apply_rch_patch.py available; independent ZIP CRC and overlay onto supplied v408 baseline verified.

## 0.2.0 — Development patch 409: Home personalization

- Python library tests: 164 total, 162 passed, 2 skipped (Flask unavailable); includes 13 Home tests covering existing behavior, optional query scope, available/disabled library membership, album favorites, stable daily random pagination, rediscovery, release anniversary, composer count, capacity, midnight/DST splitting and legacy point events.
- Frontend Node tests: 606 total, 604 passed, 2 skipped; includes slot normalization/swap, isolated persistence/reset, calendar week alignment/intensity, active shelf queries and existing navigation regressions.
- Changed Python, JavaScript and Vue setup syntax checks passed. Chromium isolated component render using actual project templates/styles and Vue runtime at 1440/390/320px with fixture API, route, storage, icons and artwork: four slots, one carousel, ranking visibility, 365 days in 53 weeks, seven aligned rows, equal square sizes, mobile horizontal scrolling, date selection, save/cancel/reset and no page-level horizontal overflow passed. Not a complete app or real database/browser storage integration test.
- Full Vite build attempted but blocked by missing frontend dependencies (`vite: not found`). Flask HTTP integration, actual macOS/iOS Safari and real playback/library data remain untested in this environment.

## 0.2.0 — Development patch 408: Mobile bottom navigation personalization

- App-focused Node tests: 60 passed. Full frontend Node suite: 600 passed, 2 skipped. Covers default labels and Offline layout, independent storage and reset, malformed preferences, duplicate swap, dynamic candidates including hidden sidebar items, temporary plugin disappearance/return, route ownership for album/artist/composer/playlist details, live More history and cancellation of pending scroll restoration. Existing sidebar preference and Browse tests pass.
- Chromium component harness at 1440/390/320 px with actual Vue dialog/select, sidebar settings, mobile navigation templates and project CSS; surrounding shell, router, icons, library and storage are fixtures. Verified choices, preview, swap, cancel, save/readback, active detail tab, More for demoted page, unavailable plugin warning and restoration, reset, Escape and storage failure. Dialog footer, horizontal bounds and nonzero height of all four applied bottom labels pass. Screenshots use the same harness; not a deployed application.
- Production build attempted: Vite unavailable. Mac/Safari, live Offline switching, actual cross-tab browser storage events and playback not tested. No backend, database, playback engine or dependency changes. Independent ZIP overlay verification; designated apply_rch_patch.py unavailable.

## 0.2.0 — Development patch 407: Navigation personalization

- Focused frontend: 54 passed. Full frontend Node suite: 591 passed, 2 skipped. Tests cover default order, all optional entries hidden, required route protection, group reorder, plugin disappearance and return, storage failures, normalization, reset, and mobile More route identity versus restoration visibility. Existing Browse and Spectrogram tests remain unchanged.
- Real Vue dialog template and setup with actual shared dialog, checkbox, button and project CSS, mocked surrounding shell, icons and storage: Chromium at 1440/390/320 px. Verified required checkbox, cancel, reorder, save/readback, reset, Escape and failure feedback; scrollable content and footer remain within the viewport, no horizontal overflow. Not a full application mount.
- Production build attempted; Vite not installed. Mac/Safari, real deployment and live playback not tested. No backend, database, routing table, playback engine or dependency changes. Independent ZIP overlay verified; designated apply_rch_patch.py unavailable.

## 0.2.0 — Development patch 406: Browse release year and audio facts

- Related backend suites: 49 passed, 1 skipped, 44 subtests passed (Browse, library dates, random tracks, discovery, source/artwork, library domains, global search, genres and Spectrogram). Tests cover adopted album date over tag year, album-wide tag fallback, no directory fallback, mixed track specs, arbitrary source labels, missing facts, disabled/unavailable tracks, live edits, unchanged database dump, album/track membership, pagination and random exclusions. HTTP fixture skipped because Flask is unavailable. Full backend attempt timed out before completion; no full-suite pass claimed.
- Full frontend Node suite: 585 passed, 2 skipped. New scope, URL, search, dynamic values, icons and saved preferences tests. Production build attempted, Vite unavailable; live browser, Mac/Safari and actual user library not verified.
- No database schema, cache, scanner, playback or new dependency changes. Existing source page retained. Independent ZIP overlay verified; designated apply_rch_patch.py unavailable.

## 0.2.0 — Development patch 405: Metadata browse

- Backend full suite: 595 passed, 45 skipped, 251 subtests passed; unchanged v404 in this environment: 591 passed, 44 skipped, 251 subtests passed. Focused browse, random and persistence-boundary tests: 14 passed, 1 skipped. New HTTP fixture skipped because Flask is unavailable; installation attempt failed (no package available). SQL is owned by the discovery repository, not the service. Coverage includes disabled/unavailable tracks, literal names, deduplication across roles, exact membership across album/track results and random samples, pagination, metadata edits, configurable scalar/array fields and input validation.
- Frontend full suite: 584 passed, 2 skipped. Real Vue BrowseView and shared choice, search, select, dialog, checkbox, play and action-menu components with project CSS; mocked router, storage, icons, player, transport and existing album/track result components. Chromium light/dark at 1440/900/390/320 px: default fields, sorting/search, detail scope, pagination, full 134-track playback from first 100 visible rows, random selection, queue and playlist, dynamic Guitar selection/reorder and preference remount passed. No document overflow on index. Actual library service responses from an isolated copy of the migrated user database; 4 release types, 48 labels, 220 lyricist names, 82 vocalist names, 91 discovered credit roles. Group queries, detail projections and random reads leave the database SQL dump unchanged. No database schema changes or added dependencies.
- Production Vite build attempted; Vite not installed. Actual HTTP integration, full shell/card rendering, Mac/Safari and live playback not verified. Independent ZIP overlay verified; designated apply_rch_patch.py unavailable. Existing v403/v404 spectrogram source and tests byte-identical.

## 0.2.0 — Development patch 404: Spectrogram ruler precision and clipping

- Frontend full suite: 580 passed, 2 skipped; focused spectrogram suite: 6 passed. Added coverage for 44.1/48/88.2/96/176.4/192 kHz rulers, exact Nyquist position, adaptive tick density, measured gutters and fractional low-rate labels. Unchanged backend focused spectrogram suite: 7 passed, 10 subtests passed.
- Real Vue templates/setup with project CSS and mocked transport returning actual generated heatmaps: Chromium 44.1/48/96 kHz, 1440/900/390/320 px, DPR 2, 12 updated layouts. All SVG text bounds inside chart and no pairwise text overlap. A DejaVu Sans fixture reproduced the old 22.05 kHz label clipping by 5.70 CSS px; new desktop/mobile layouts retain at least 7.79 px left clearance with that font. Actual 44.1 kHz synthetic FLAC generated for this test; existing synthetic 48/96 kHz results reused. Channel change, native-size scrolling, fit, PNG export and close passed at 1440 and 320 px. Desktop 44.1/48 kHz uses 2 kHz steps, 96 kHz uses 5 kHz steps; rounded top label retains actual Nyquist coordinates.
- No backend, database, heatmap algorithm, menu registration or control changes. Production Vite build attempted but Vite is not installed in this workspace; offline dependency blocker recorded in patch 403. Mac/Safari not verified. Designated apply_rch_patch.py unavailable; independent ZIP overlay verified.

## 0.2.0 — Development patch 403: Spectrogram analysis and SVG rulers

- Reference calculation uses N-normalized Hann FFT, mean dB within equal-duration columns, an end-aligned final window for residual samples, and a finite floor below the display range. The half-amplitude bin-aligned reference measures about −18.07 dB; a two-window 40 dB contrast averages to −32.0454 dB. Palette follows the SoX intensity curves; indexed PNG retains all 1025 bins. 44.1/48/96/192 kHz FLAC tests verify actual frequency peaks, channel selection, unchanged source, no persistence, timeout and validation. Focused final backend: 7 passed, 10 subtests passed. Full backend before the indexed-PNG optimization: 591 passed, 44 skipped, 251 subtests passed; final focused run includes indexed PNG.
- Final full frontend: 578 passed, 2 skipped. Real Vue templates and setup with project CSS, mocked dispatch returning actual generated PNGs: Chromium at 1440/390/320 px, 48 and 96 kHz synthetic fixtures, six layouts. Fit without clipping or overflow, native-size scrolling, channel selection, PNG export and close passed. Exported PNG inspected with heatmap, rulers and palette present. Native FFT resolution retained. Synthetic 3:55 24/48 indexed PNG generation 0.73/0.76 s; 24/96 pure-tone fixture 1.03/0.98 s (container, not real music). No new dependency or persistent data.
- Production Vite build blocked by offline uncached vue-router; Mac/Safari and direct comparison against the user's original FLAC in Spek not tested. Spek 0.8.5 source consulted for mathematical conventions, not a pixel-exact clone. Independent ZIP overlay verified; designated apply_rch_patch.py unavailable.

## 0.2.0 — Development patch 402: Spectrogram

- New independent FLAC spectrogram extension, using the existing optional NumPy, FFmpeg and Pillow. Source-rate single-channel PCM, 2048-point Hann FFT with 50% overlap, linear-power time aggregation and fixed −120 to 0 dBFS palette. Tests verify a −6.0206 dBFS reference sine, fragmented and very short input, silence, last-column signal retention, count mismatch, nonfinite samples, invalid selection, busy state, corrupt FLAC, timeout and changed file. Real 16/24-bit FLAC fixtures at 44.1/96/192 kHz verify both channel selections, PNG axes mapping and high-frequency peaks at 17/35/70 kHz. Source hashes and fingerprints unchanged. A separate real Library/ExtensionState test indexes a fixture, dispatches the action, compares complete SQL dumps and file inventory, then disables the plugin; passed.
- Full backend run before the additional Library integration test: 589 passed, 44 skipped, 250 subtests passed; final focused spectrogram suite 6 passed, 9 subtests passed. Full frontend 577 passed, 2 skipped. Focused registration/dialog suite 40 passed. Python and JS/SFC setup syntax passed. Existing fixed extension-count expectations updated for the twelfth extension. File-directory action tests preserve FLAC Manager and directory actions; no other menu receives Spectrogram.
- Actual generated 3:55 synthetic stereo 24/48 FLAC plots (left/right filtered pink noise) took 1.71/1.78 seconds in this container; earlier 3:55 synthetic 24/48 and 24/96 sine fixtures took 0.91/1.45 seconds. Not a real-music or Mac benchmark. Actual Vue dialog/select/setup rendered in Chromium using project CSS, mocked transport returning the real generated PNGs and substituted icon components; desktop 1440px and mobile 390/320px verified channel change, fit/original-size toggle, PNG download, Escape close and no page overflow. No persistent plot or audio cache. No change to existing playback or database logic.
- Flask/Waitress unavailable; production HTTP tests skipped. Offline npm install failed on uncached vue-router, so production Vite build and actual Mac deployment not verified. Designated apply_rch_patch.py unavailable; independent ZIP overlay verified against reconstructed v401 baseline.

## 0.2.0 — Development patch 401: separate metadata cache database

- Backend full suite: 584 passed, 44 skipped, 241 subtests passed. Frontend: 574 passed, 2 skipped. New coverage rejects the obsolete main-cache schema without migrating it, verifies the separate cache schema, keeps a library write reservation throughout cache deletion, rolls back a second-delete failure, and confirms compact online Apple serialization and dual-language rollback.
- External offline migration tested on copies of the supplied 66,072,576-byte library: compact only to 39,329,792 bytes; combined split to a 13,422,592-byte library and 25,915,392-byte cache. All 835 snapshots preserved, 414 Apple rows compacted by 25,535,415 raw bytes; other provider payloads byte-identical, all keys/context/timestamps unchanged, and all 23 non-cache tables and schema objects unchanged. Integrity checks passed. Actual Library and Metadata Manager reopened the migrated copy and read all 835 cache rows. Lexical whitespace compaction retains escaped quotes, spaces inside strings, numeric spelling and repeated keys. External migration fixtures cover compact then split, existing target rejection, malformed JSON rollback and failure after copying to the attached database. The offline split uses a rollback-journal transaction across both files; runtime uses only the new cache database. Previous standalone Apple refresh utility adapted separately and verified preview-only on the migrated copy (no network).
- No frontend or Provider mapping changes. Production HTTP deployment and Mac execution not tested; existing environment dependency skips retained. Designated apply_rch_patch.py unavailable; isolated ZIP overlay verified.

## 0.2.0 — Development patch 400: duplicate track row alignment

- Frontend full suite: 574 passed, 2 skipped; duplicate finder and batch metadata focused tests: 26 passed. Component setup, identity and action/evidence template bindings are unchanged.
- Actual Vue templates/setup and shared theme CSS rendered in isolated Chromium harness (Vue runtime compiler, mocked transport/router/icons/cover). Used the supplied database row 035389cfc21e2257a905f918c3447312 (Qobuz, FLAC 16/44.1, 4:57, 31.6 MiB); comparison group and remaining evidence are fixtures. Two baseline and eight updated render cases, 320–1000 px, light/dark, 48 updated track rows. Verified 32×32 px controls, centered SVGs, identical facts/action centerlines, fixed column positions, no horizontal overflow, and evidence expansion not shifting the row header. Desktop example source center offset improved from 18.52 px to less than 0.01 px; narrow 320 px layout stacks source/specs while centering the whole facts block against actions. Inspected desktop and mobile screenshots.
- Only DuplicateTrack.vue production code changed. Existing batch ISRC warning, scanning, player and database behavior retained. Production Vite build and actual Mac deployment not tested; designated apply_rch_patch.py unavailable. Isolated ZIP overlay verified.

## 0.2.0 — Development patch 399: duplicate finder layout and batch ISRC warnings

- Frontend full suite: 574 passed, 2 skipped. Focused duplicate and metadata batch tests: 26 passed (including new multi-album conflict attribution, same-title albums, unused providers and deselect/reselect). Backend duplicate finder and metadata batch tests: 48 passed. Existing confirmation and apply logic unchanged.
- Chromium runtime-compiled actual Vue component templates and setup scripts using local Vue 3.5.13, project theme/UI CSS, fixture transport, substituted router links/icons and placeholder cover resources. Isolated batch-preview fragment uses actual computed conflict selection and actual card markup. Compared before/after and inspected desktop and 390px light/dark renderings; eight cases including baseline, no horizontal overflow or page errors. Exercised group/track evidence disclosure, tab change and clear, and reactive removal/restoration of album conflict marks. This is an isolated rendering harness, not a production build or actual Mac deployment.
- Three existing frontend production files changed. No backend, database, native playback, shared component or unrelated provider changes. Isolated ZIP overlay verified; designated apply_rch_patch.py unavailable.

## 0.2.0 — Development patch 398: Duplicate Audio Finder

- Added independent duplicate matching (exact Artist + Title, source-preserving valid ISRC, FLAC STREAMINFO MD5 and real decoded PCM MD5 with actual rate/bits/channels/sample count). Tests use real FLAC fixtures including different compression and tags, 16/24-bit samples, equal MD5 at different rates, unset MD5 and unknown sample count, corrupted declaration, missing files, changed/deleted tracks, scope and disabled library filtering, conflicting ISRC and unsupported codecs. Group verification reuses successful unchanged evidence only within the task. Cancel and disable reap decoding children. Database dumps and audio bytes unchanged by scans.
- Read-only service replay of supplied pre-refresh database: 1,782 visible available tracks, 48 exact-name groups (96 tracks), 43 ISRC groups (86 tracks). Original database SHA-256 unchanged. Actual library PCM count not measured because the music files are not supplied.
- Final backend discovery: 582 passed, 44 skipped, 241 subtests passed; duplicate finder: 8 passed. Frontend: 573 passed, 2 skipped, including 4 new registration/real page setup lifecycle tests with injected dependencies. Python and JavaScript/SFC script syntax passed. API integration tests skipped (Flask/Waitress unavailable); offline npm install failed for uncached vue-router, so Vue production build and actual Mac/browser rendering not verified.
- Six new production files, all in the two plugin directories. No existing production file changes, database Schema, normal indexing, playback or other extension modifications; existing registry count expectations updated. No persistent hash cache. Isolated ZIP overlay verified; designated apply_rch_patch.py not available.

## 0.2.0 — Development patch 397: Composer navigation from Track Credits

- Reproduced missing cross-track Composer links on v396 with a new regression test. Restored links to existing visible Composer pages while preserving current-track identity precedence, exact/unique normalized matching and explicit aliases. Unknown, performer-only, disabled-library and unavailable-only identities are not linked. Tag fallback and existing memberships remain intact. No change to displayed Credits or index source.
- Composer/Genre index tests: 8 passed. Backend library and metadata discovery: 348 passed, 1 skipped, 193 subtests passed. Frontend discovery: 569 passed, 2 skipped. Python syntax passed.
- Replay on a copy of the supplied pre-refresh database with default artist rules and refreshed index: 1,782 visible available tracks, 2,109 displayed Composer name occurrences; 1,983 links before, 2,007 after, 24 added, none lost. 102 occurrences still have no matching visible Composer identity. Actual Mac settings and post-refresh database unavailable; no live UI test. Designated apply_rch_patch.py unavailable; isolated ZIP overlay verified. No frontend rebuild or database migration needed.

## 0.2.0 — Development patch 396: open Qobuz Credits roles

- Removed the fixed 85-role vocabulary entirely. Reproduced rejection of Flute in four placements on v395; new roles now pass mapping, cached adoption and persisted Credits validation. Ordinary attribution is a name followed by role tokens; same-track independent names support leading shared-person groups. Explicit name/role evidence conflicts and malformed attributions remain unavailable, and trailing with retains its previous semantics. Unescaped commas without corroborating name evidence are intrinsically ambiguous; ordinary grammar may interpret such a token as a role. No claim of lossless parsing for arbitrary future strings.
- Read-only replay of 186 cached album responses, 1,661 tracks, 7,377 attribution segments: 1,525 available, 136 missing, zero unavailable; exact equality to old results and independent reference including all 11 real special-case songs (10 distinct strings). Injected a new role at 4,094 distinct positions in real cached credit strings (synthetic mutations, no network) and verified exact expected objects. No differences.
- Qobuz suite: 8 passed, 33 subtests. Metadata and Genre index discovery: 198 passed, 140 subtests; Composer index: 3 passed. Frontend discovery: 569 passed, 2 skipped. Python syntax passed. The Qobuz isolation, detachability, cache save and unchanged automatic policy tests passed. Native playback v394/v395 files unchanged. No live Qobuz or Mac UI test. No configuration, Schema, common mapping, other Provider or frontend change. Designated apply_rch_patch.py absent; isolated ZIP overlay verified.

## 0.2.0 — Development patch 395: renew stalled Native event stream

- Supersedes v394 active REST polling, which produced stepped progress without restoring event delivery. Actual HTTP SSE comparison with Node EventSource, real application connection/session logic and Python NativePlayback/EventBus (simulated audio engine): half-open old stream after restart, v394 yielded 2 samples 1011ms apart and 2 state GETs in the observation window; v395 renewed the stream and yielded 8 samples 343–365ms apart, position increments 0.35s, zero state GETs in the recovered steady observation window. Same-epoch silent stream also recovered, with 8 samples and zero steady-window GETs. Pause stable. The initial state synchronization request is separate from the steady observation window. No claim of real CoreAudio timing. Chromium local fixture blocked by environment URL access policy; no actual Mac/browser reproduction or production Vue build.
- Targeted connection/workspace tests: 45 passed, 1 skipped; full frontend: 569 passed, 2 skipped; Native backend and EventBus: 32 passed, 9 subtests passed. JavaScript syntax passed. Coverage includes stale stream renewal, confirmed epoch change, stale source isolation, no recurring playback GETs, and ordinary disconnect recovery. Prior Credits edits and backend source remain unchanged.
- Four production files changed: Native connection/controller/player and online session stream owner. No new endpoint, no backend/lyric/Provider/schema change. Keep epoch guard, command non-replay, request timeout and paused disconnect recovery. Designated patch tool unavailable; isolated ZIP overlay verification used. Actual incident SSE frames unavailable; cannot establish why original stream stopped on Mac. Persistent transport failures may still prevent recovery; do not treat state snapshots as continuous playback clock.

## 0.2.0 — Development patch 394: Native position synchronization recovery

- User incident REST samples show one new epoch and generation 1, revision 22–35, server position 8.331672–12.963263 seconds, while UI remains 0:01. This confirms a frontend synchronization failure for the incident; no live SSE frames were supplied to distinguish non-delivery from rejection. Six new connection regressions fail on unmodified v393 and pass after the fix. The restart test uses the actual controller/store and lyric selection logic with the reported REST values and deterministic time. Two further cases cover failed resync after command rejection and pause detected via REST.
- Native connection suite: 31 passed, 1 skipped (real Vue/Pinia dependencies unavailable); full frontend discovery: 567 passed, 2 skipped. Native backend and core EventBus suites: 32 passed, 9 subtests passed. JavaScript syntax checks passed. Tests cover healthy push-only operation, silent SSE, missed generation/epoch, failed reconnect, hung read cancellation, stale/duplicate events and responses, command non-replay, pause and detach cleanup.
- Only production change is Native connection lifecycle/recovery; playback and lyric consumers, backend, database, UI and Provider implementation remain byte-identical. Prior v392/v393 changes retained. The separate backend null-time sampling issue is not changed because the supplied incident has advancing server position. Live Mac/browser/CoreAudio and production Vue build not exercised; frontend dependencies unavailable. Designated patch tool unavailable; isolated ZIP overlay verification used.

## 0.2.0 — Development patch 393: independent Qobuz Credits

- Full Metadata backend and Composer/Genre index discovery: 200 passed, 128 subtests passed. Final Qobuz Credits suite: 7 passed, 24 subtests passed, including all eleven real special-case tracks. Frontend full discovery: 559 passed, 2 skipped. Modified Python syntax checks passed.
- Read-only cache audit: 178 current responses, 1,597 tracks, 1,462 available, 135 missing; 8 historical responses, 64 tracks, 63 available, 1 missing. Zero unavailable. Compared all 7,377 source segments and resulting role/name lists against an independent reference with explicit expected objects for the six shared-name groups and five trailing-with cases (three in history); zero object mismatches. 85 exact observed role spellings retained. Exact duplicate names within a role are deduplicated; Not Applicable is excluded. Unknown role or ambiguous comma groups fail the affected Credits field rather than guessing. The trailing modifier is retained only in raw; separately credited compound names remain literal.
- On an isolated copy of the supplied SQLite database, existing accountless Qobuz cached retrieval and track matching returned the expected objects for all eight current exception tracks across five linked albums; actual metadata save and reread of ninelie preserved its external fields. No network used. Tests verify normal cached adoption, one-provider provenance, unaffected existing Qobuz mappings, Apple/mora implementations independently removable and the new capability detachable. Default Credits automatic policy remains Apple only, byte-identical. Installed manifest update tested for six cases, including existing custom mapping and backup protection.
- Production code changes are limited to the Qobuz parser, its lazy Handler registration and its preset mapping. No common mapping/service, frontend, database schema, downloader, Apple/mora implementation or acquisition policy changes. Prior Credits editor files and tests byte-identical. Mac live UI and online Qobuz not exercised; no frontend rebuild needed for this backend-only patch. Designated patch tool unavailable; verified isolated ZIP overlay.

## 0.2.0 — Development patch 392: compact Credits editor and role management

- Frontend full discovery: 559 passed, 2 skipped; album metadata suite: 79 passed. Exercises whole-object edits, stable role row identities, pending Tokens, rename/add/remove, empty Credits, duplicate/blank role validation, blocked save/navigation, reset, field switching and provider replacement. Existing v388/v389 and v390/v391 regression tests remain green.
- Backend track metadata, Apple Credits and mora Credits suites: 41 passed, 12 subtests passed. Isolated SQLite verifies renamed and newly created roles, removed roles, custom source, independent composer preservation, empty Credits and invalid role arrays.
- Chromium isolated layout fixture using current component/theme CSS: four cases pass at 900px and 375px, including long lists and dark theme; aligned action positions, reserved reset slot, no horizontal overflow, token wrapping. This is a static layout fixture, not a mounted Vue app. JS/SFC script and modified Python test syntax passed. Vue production build unavailable because offline npm install fails with ENOTCACHED for vue-router; Mac live UI not exercised. No backend implementation, database schema, Provider, acquisition policy or common Token component changes. Designated patch tool unavailable; verified isolated ZIP overlay.

## 0.2.0 — Development patch 391: editable track Credits

- Frontend full discovery: 557 passed, 2 skipped; album metadata suite: 77 passed. The added tests execute existing Token and dialog setup scripts, verify no-op source preservation, independent roles/tracks, pending input commit, role deletion/re-entry, reset, field switching, online replacement and clear. The existing Token IME and punctuation test remains green.
- Backend track metadata, Apple Credits and mora Credits suites: 41 passed, 12 subtests passed. The new isolated SQLite test saves a manually edited structured Credits object as custom, preserves the independent composer, rejects empty role arrays atomically, and verifies explicit empty Credits and playback Tag fallback.
- No backend implementation, provider, automatic acquisition policy, database schema or common Token component changes. Vue production build and live browser/Mac interaction not exercised: offline npm dependency installation fails with ENOTCACHED. The designated patch tool is not available; isolated ZIP overlay comparison is used.

## 0.2.0 — Development patch 390: independent mora Credits and playback source boundary

- Backend metadata tests: 185 distinct tests passed across separate completed groups (71, 58, 39, 16 and one additional isolation test); a single discovery run timed out and is not counted as a completed run. Library composer/genre and backend boundary: 15 passed. Frontend full discovery: 555 passed, 2 skipped.
- mora Credits uses existing protected-name splitting and the same raw product cache. Tests verify independent lazy dispatch, actual cache fetch and field adoption, no cross-provider adapter call, original fields and sources unchanged, default policy byte-identical and automatic Credits still Apple only. A fresh subprocess with Apple, Qobuz and OTOTOY implementations physically removed verified mora extraction and track matching. Apple, Qobuz and generic provider regression suites pass.
- Read-only scan of the supplied SQLite: 209 mora responses, 1,912 track records, 1,853 available, 59 missing, zero unavailable. Roles: Composer 1,824, Lyricist 1,625, Arranger 525, Producer 32. Used the protected-name fixture MYTH & ROID; the actual deployment uses its configured protected names. Two Not Applicable lyric entries excluded.
- Playback projection prefers explicit Credits.Composer, otherwise original COMPOSER tag, with no old creator fields. Index continues using its previous effective composer; links only exist for matching indexed names. Tests cover old-field preservation and absent/partial Credits. Existing v388/v389 source and test files unchanged.
- Actual online retrieval, live Vue UI and production build were not exercised; required deployment dependencies and designated apply_rch_patch.py are unavailable in this environment.

## 0.2.0 — Development patch 389: exclusive provider tab status

- A delayed second refresh on a previously refreshed linked product reproduced two simultaneous labels in v388 using the component script and actual template conditions. The same regression passes after making status branches mutually exclusive and tracking the actual association submission targets. Covers separate platforms, disabled submission during lookup, multi-provider save, failed save/unlink, and retry. Frontend full discovery: 555 passed, 2 skipped. No backend or cache changes. Live Vue rendering, production build and Mac UI not exercised.

## 0.2.0 — Development patch 388: same-product refresh confirmation

- Regression test first failed on v387 (same linked ID, successful explicit refresh, save disabled), then passed with the fix. Failed refresh does not enable save; ordinary cache reads stay disabled, pending refresh survives same-product reread and platform switching, cancellation clears it, and successful confirmation uses the existing association endpoint. The refreshed Credits preview is adopted through the existing field action.
- Backend integration uses an old Apple cache without Credits, refreshes the linked product, confirms the same identifier, reads the newly available Credits without another request, and saves through MetadataManager.save_metadata; stored field and source are read back. Frontend full discovery: 554 passed, 2 skipped. Metadata backend: 182 passed. Modified JS and Python syntax checks passed. Live Mac/UI and Apple network not exercised.

## 0.2.0 — Development patch 387: Apple track Credits and manual scrolling

- Actual uploaded v383 baseline (574 files); merge the v384 rollback, the approved manual scrollbar styling and the Apple resource repair. Metadata backend discovery: 182 passed. Frontend full discovery: 554 passed, 2 skipped. Genre/Composer index tests: 4 + 3 passed; backend boundary tests: 14 passed. Python compileall passed. The uploaded preset lacked managedCache; restoring the existing Apple acquisition contract fixes cache-first reads. Two older single-request assertions updated to verify two locale requests per acquisition and no network on reuse.
- Regression fixtures verify album and track Genre independently, track-ID joins regardless of order, bilingual person-ID joins, absent/mismatched credits isolation, unchanged raw cache payloads and keys, atomic failed refresh, single-source save and cache-only fill. No database, shared mapping or other-provider changes. Existing on-disk manifest update tested on four representative configurations with backup, validation, idempotence and preservation of label/enabled settings.
- Isolated Chromium CSS layout: 900px and 375px, 2 and 100 role rows; short lists centered, long lists scroll to last entry, no horizontal overflow and symmetric scrollbar gutter. Production Vue build, live Apple and Mac installation not exercised. The original apply_rch_patch.py was unavailable; independently verified ZIP overlay and explicit removal of the two obsolete auto-scroll files against the intended target.

## 0.2.0 — Development patch 383: Track Credits automatic scrolling

- Frontend full discovery: 558 passed, 2 skipped. Scroll-controller tests cover overflow-only motion, endpoint dwell, reversal, resize, manual input, focus, reduced motion, hidden document, and teardown; existing credit rows and navigation tests remain green.
- Chromium isolated DOM/CSS/controller check at 900px and 375px: short-list position matches the previous layout, overflowing list completes a round trip with fixed heading and panel, bottom clearance remains, and all 100 roles are reachable without horizontal overflow. Full Vue production build and live Mac integration not exercised.

## 0.2.0 — Development patch 382: Track Credits presentation

- Frontend full discovery: 554 passed, 2 skipped; Metadata backend discovery: 181 passed; Composer/Genre index tests: 7 passed; backend boundary checks: 14 passed. Presentation fixtures verify a single Composer row, independent existing fields and detailed role lists, preserved raw data, and long lists with rights last. Backend integration verifies original-tag display fallback without changing the saved override or composer index.
- Chromium isolated layout check using component CSS and the existing scroll container: desktop (900px) and mobile (375px), short lists centered, 100 roles scrollable from title to final row without horizontal overflow. Full Vue production build and live Mac integration not exercised.

## 0.2.0 — Development patch 381: Association interaction

- Frontend full discovery: 551 passed, 2 skipped. Catalog/editor/organizer subset: 103 passed. Regression fixtures cover unchanged association refresh, per-provider preview invalidation, native disabled selector, duplicate submission, invalid and failed responses, and successful feedback.
- No backend, database schema, provider configuration or cache changes. Production build and actual Mac server integration not exercised.

## 0.2.0 — Development patch 380: Cache identity and field absence

- Metadata backend: 180 tests passed; additional absence-equivalence test and boundary suite passed (20 tests combined). Cached products use the original locale key and no query marker. Missing Credits follow the standard field-empty result, regardless of `hasCredits`; neither missing fields nor association trigger a refresh.
- Actual uploaded SQLite copied to a temporary directory: 206 Japanese Apple products read with zero network calls; all 828 cache rows unchanged, including 411 Apple snapshots. Mocked refresh replaces the two localized responses atomically. Live API and production Mac UI not tested.

## 0.2.0 — Development patch 379: Unified Apple product acquisition

- Metadata backend suites: 180 passed (138 + 42); backend architecture/persistence/read-model boundaries: 17 passed; frontend architecture: 3 passed.
- Existing unexpanded snapshots trigger a complete bilingual acquisition on product association; subsequent Credits, album/track Genre and Composer reuse it. Refresh requests both locales once, and a failed second request preserves the previous pair. Cache-only field adoption remains offline. Provider-specific acquisition remains within the Apple adapter.
- Live Apple API, actual cross-language IDs and production browser integration remain unverified.

## 0.2.0 — Development patch 378: Apple Credits

- Frontend full discovery: 548 passed, 2 skipped. Metadata backend suites: 180 passed (56 core/provider tests, one additional plugin-free test, 40 batch tests, 83 remaining metadata tests). Backend boundary tests: 8 passed.
- The new tests exercise localized identity joins, exact role retention, name boundaries, mismatch isolation, cache reuse, whole-field save, cache-only fill, independent composer and physical removal of the backend extensions directory. Original English album response tested with a synthetic localized counterpart (11/11); actual cross-language IDs, live API and browser rendering not verified.
- No table, dependency, audio tag or other provider implementation changes. Production build and real HTTP integration unavailable in this environment.

## 0.2.0 — Development patch 324: Native settings and presentation

- Native frontend tests: 10/10, including direct save after editing, invalid path rejection, no-device path save, PATH reset, unavailable-device protection, and presentation of separate decoder/AO/hardware facts. Full frontend: 455/456 (existing obsolete root-layout guard). Script syntax checks: 5/5.
- Chromium isolated rendering: actual Vue templates, project CSS, simulated native API and substitute SVG icons; light/dark, settings and signal at 1000/390/320px, no horizontal overflow. Simulated API interaction confirms direct save and invalid-path non-submission. Not a production build or actual server integration.
- No backend or database changes. Production Vite build, actual Mac and formal patch application tool remain unverified.

## 0.2.0 — Development patch 323: mpv executable settings

- Backend playback discovery: 53 passed, 2 skipped (Flask unavailable), 55 total. Native tests: 14/14, including server PATH, symlink preservation, explicit path validation, path-only persistence, invalid path non-interruption, changed path pause/resume, and a fake mpv child process over inherited FD.
- Frontend discovery: 452/453 passed; reproduced the sole obsolete root-layout guard failure on the unchanged v319 baseline. Native settings/store fixtures: 7/7, including default path, stale probe, invalid path, device selection, and path-only save. Python compileall and JS/Vue script syntax (18 files) passed.
- Production build unavailable (vite not found); actual Flask integration and macOS/CoreAudio playback remain unverified. v323 is cumulative from v319; no schema/dependency changes, no file deletions.

## 0.2.0 — Development patch 322: native playback integration

- Native backend controlled fixtures: 10/10 (including real subprocess with fake mpv, private FD IPC, queue, restore, separate volume, lock failure, device loss and bit-perfect predicate). Not a real CoreAudio or mpv integration test.
- Full frontend discovery: 450/451; the sole failure is the existing deprecated root-layout architecture guard. Added five target separation/diagnostics tests and updated tests of intentionally split seek and toast behavior. Changed JS/Vue script syntax: 18/18; Python compile check passed.
- Production Vite build attempted: vite not found. Flask not installed; full backend HTTP integration and real browser/Vue rendering not verified. Actual Mac IPC FD transport, hot-unplug safety, Native listening end-to-end and multi-client playback still require acceptance on host. No database schema or package dependency changes.

## 0.2.0 — Development patch 319: source observation boundary

- Targeted playback, output, fade, offline and listening: 86/86; full frontend discovery: 445/446, sole failure remains the existing obsolete root-layout architecture guard in the reconstructed baseline.
- Browser strategy and temporary cache imported as real ESM in controlled fixtures; source adapters and store use injected dependencies. Verified media fact snapshots, four notifications without DOM event leakage, unsubscribe, 1500 ms buffering fallback, pause cancellation, Blob revocation and temporary storage cleanup, and 2x-rate listening observations. Existing network lease, prefetch, stale preparation, listening batches and mode restore tests retained.
- Static check of 214 current-layer JS/Vue files and 878 relative bindings found no missing exports. Production Vite build attempted: vite not found. Real browser audio and Safari not verified; no backend, UI, schema or dependency changes.

## 0.2.0 — Development patch 318: Browser Playback Strategy

- Frontend targeted playback, output diagnostics, fade and offline: 74/74; full discovery: 442/443. The existing root-layout architecture guard remains the only failure in the reconstructed baseline, which includes deprecated root directories. The extracted browser module and its dependencies are imported using real ESM; the store and environment remain controlled test fixtures.
- Existing queue, repeat, shuffle, resource preparation, cancellation, Blob fallback/release, listening UUID and thresholds, session restoration, output probe and fade checks retained. Added a cross-mode stale output enumeration regression.
- Production Vite build attempted but unavailable (vite not found). Real browser audio, Safari, and server integration not verified. No backend, schema, UI or dependency changes.

## 0.1.0 — Development patch 317: Qobuz formatter import regression

- Real ESM linking regression reproduced the missing folderSize export before the fix; the same test passed after switching to the shared byteSize formatter. Four call sites and zero, KiB, MiB, GiB and missing-value formatting checked.
- Frontend targeted: 46/46; full discovery: 441/442, existing root-layout architecture guard sole failure. Static AST check across 213 current-layer JS/Vue files: 877 relative import bindings, no missing exports after fix (Vite JSON named imports accounted for; CSS query paths resolved).
- Previous mobile batch and track information changes untouched. Production Vite build and live Qobuz download not run; dependencies and live credentials unavailable. No backend or database changes.

## 0.1.0 — Development patch 316: batch toolbar typography

- Frontend discovery: 440/441 passed; existing root-layout architecture guard remains the sole failure. Targeted metadata batch: 21/21.
- Isolated Chromium using actual templates and global styles, simulated API and icons: computed search and source selector sizes are both 13px at 320, 390, 430, 768 and 900px. Mobile controls remain 36px tall, tabs remain single-line, both scrollbar rules hide the bar, and horizontal scrolling succeeds. Mobile touch emulation at 320/390/430px confirmed actual swipe, tab selection and focused search font size. Cache metrics, selection, bounded confirmation and cleanup preserved.
- CSS-only production change; no backend, schema or database changes. No real iOS Safari, production Vite build or live HTTP test.

## 0.1.0 — Development patch 315: compact mobile batch layout and track information actions

- Frontend discovery: 439/440 passed; existing root-layout architecture guard remains the sole failure. Targeted metadata batch and playback panels/actions: 37/37.
- Chromium isolated real templates and global styles, simulated API/icons: 900×650, 768×650, 430×800, 390×844 and 320×420. Phone tab labels/counts stay inline at 36px; input/select both 36px; cache metric borders and labels/values aligned. Selection, source filtering, bounded confirmation and cleanup retained.
- Track information component isolated runtime: basic album link, original tag plain text, favorite toggle and offline guards passed. Production build and HTTP integration not run. No backend, schema or database changes.

## 0.1.0 — Development patch 314: saved association information and flat cache rows

- Frontend metadata editor and batch targeted: 89/89. Frontend discovery: 438/439 passed, existing root-layout guard sole failure. Backend metadata discovery: 174/174; supplemental and cache targeted: 13/13. Backend full discovery interrupted by execution timeout; no full-suite result claimed.
- Chromium isolated real batch template/CSS and shared controls, simulated API and icons: 900×650, 768×650, 430×800, 390×844, 320×420. All rows remain flat, including multi-snapshot products; tab position, selection, fixed confirmation footer and cleanup preserved.
- Uploaded database copy: OTOTOY product 1823424 resolves to milet — Anytime Anywhere, saved Description source; 73 candidates and 76 snapshots with default configuration, no raw scope details exposed. No original database writes. Cached-only association display tested with network disabled and with absent cache; manual unlink preserved.
- No schema changes. Full production Vite/HTTP integration and formal patch script unavailable; independent overlay verified.

## 0.1.0 — Development patch 313: cache maintenance corrections

- Node discovery: 438/439 passed; the existing root-layout architecture guard remains the sole failure. Metadata batch targeted: 19/19. Python discovery: 526 tests, 483 passed, 43 environment skips, zero failures. Cache associations targeted: 7/7. Changed Python/JS and Vue script syntax checked.
- Chromium isolated using real page template and CSS, common controls, simulated API/icons/cover: 900×650, 768×650, 430×800, 390×844 and 320×420. Tab top coordinate unchanged across album/cache switches; source filter below tabs, no expansion for blank single snapshot; existing meaningful detail expands, missing-provider row selectable, 28-product confirmation retains fixed footer and cleanup succeeds. Not a production Vite/HTTP test.
- Uploaded database copy with default manifests and no live server task/config files: 73 candidates, 76 snapshots, zero unresolved references; demo_fixture selected and removed (1644 bytes); 883→882 cache records, all track, album and saved metadata counts unchanged. Integrity and foreign-key checks passed; source SHA-256 unchanged.
- No schema or core maintenance changes. Missing provider/corrupt cache content is selectable when no protected reference is found; real unresolved associations/tasks still block removal. Prior preview signatures and active protection preserved. Formal patch script missing; independent ZIP overlay verification used.

## 0.1.0 — Development patch 312: unassociated product caches

- Frontend discovery: 437/438 passed; sole failure remains the stale root-layout architecture guard. Targeted metadata batch suite: 18/18. Backend discovery: 524 cases, 481 passed, 43 environment skips, zero failures. New lifecycle tests verify shared locale grouping, saved/native/orphan references, active lookups and pending downloads, stale signatures and atomic rejection.
- Isolated Chromium using actual page and common controls with mocked API, cover and icons: 900×650 and 320×420, 28-product selection and bounded preview, expansion, fixed footer, confirmed cleanup and return to album tab passed. Not a production build or live HTTP integration.
- Database copy audit with default provider manifests and without server task/config files: 72 eligible products, 75 snapshots, 773617 payload bytes; one unverified product. Deletion in the copy preserved track, album and saved metadata counts; integrity and foreign-key checks passed. Uploaded database checksum unchanged.
- Changes are extension-only except documentation and tests; no core maintenance or schema changes. Vite unavailable; formal patch script absent. Incremental ZIP and independent overlay verification used.

## 0.1.0 — Development patch 311: maintenance interaction correction

- Node: 436/437 passed; the sole failure is the existing root-layout guard on legacy source paths. Targeted track-maintenance and folder tests passed 13/13. Python discovery: 522 cases, 479 passed, 43 conditionally skipped, zero failures. The targeted library and maintenance suite passed 31/31. Added tests exercise orphan-only cleanup, selected-track isolation, stale preview and rollback, and bounded person previews preserving the full selection.
- Isolated Chromium with the actual Vue templates and project CSS (mock API, cover and icons): 900×650, 320×420 and 390×844 viewports passed global removal preview, 112-person preview with five visible entries and the remaining count, expanded content scrolling while the footer stayed clickable, compact cache layout and selected category cleanup. This is isolated UI validation; production build still requires Vite. HTTP tests gated on Flask remain skipped.
- Syntax checks passed for 15 changed Vue scripts, JavaScript and Python files. The v310 baseline was reconstructed and matched the previous worktree (631 files). One obsolete independent album-cleanup component is removed. All extension implementations, lyric opacity, test organization and prior menu bounds are preserved. Formal apply_rch_patch.py is absent; incremental ZIP overlay plus explicit deletion verification used instead.

## 0.1.0 — Development patch 310: library maintenance

- Node 22.16.0: 434/435 passed across the organized frontend suite; the sole failure is the existing root-layout guard on stale source paths. All six track-maintenance frontend tests passed, including independent tab state, protected selection, confirmed identity removal and direct category cleanup.
- Python discovery: 521 tests, 478 passed, 43 skipped, no failures or errors. All six new library lifecycle tests passed: final-track album-data removal, standard association-free preview and filtering, orphan album revalidation, unavailable composer/alias protection, shared artwork and rollback, and reference-safe cache deletion. HTTP/auth and plugin-free HTTP integration remain conditionally skipped because Flask is unavailable. Other environment skips remain as reported by unittest.
- Syntax: all 22 changed/new Python, Vue script and Node test files passed. Vue runtime compiler compiled the six changed/new templates and six existing shared UI templates. Isolated Chromium mounted maintenance with mocked API, cover/icon components and script setup adaptation; three-tab navigation, protected person checkbox, confirmed person cleanup, direct cache-category cleanup and track-list return passed with no reported runtime errors. Not a production build or real HTTP/visual integration test.
- The artist identity allocator persists its high-water mark; existing person IDs do not change. Media cleanup holds the library/database write boundary and shares the application waveform generation lock for waveform deletion. The core never queries product cache or returns product association data from standard removal previews. All optional extension source files are byte-identical. v308 controls, lyric opacity, v309 menu bounds, branding and test organization are preserved.
- Production build attempted; Vite unavailable. The supplied context has no apply_rch_patch.py. Independent incremental ZIP integrity and overlay comparison were performed instead. No actual user database or music files were modified.

## 0.1.0 — Development patch 309: menu bounds, test organization and product subtitle

- Node 22.16.0: 431/432 across the consolidated frontend suite (53 test modules); one existing root-layout guard fails on legacy source files in the stacked context snapshot. The former supplemental FLAC import failure is fixed. Twenty-eight exclusively historical copy/style or implementation-snapshot cases removed, with meaningful mixed-case behavior retained; one new menu behavior case. The 27 cases redistributed from the cross-domain UI actions suite all pass.
- Python unittest discovery from tests/backend: 514 cases, 472 passed, 42 skipped, no failures or errors. The initial reorganized suite ran 517 cases with 42 skips. Four overlapping architecture cases were consolidated into the general boundary suite, retaining shared resource, SQL, optional plugin and caller-owned transaction coverage; one separate repository-transaction guard added. Atomicity and rollback tests retained. Flask is unavailable; HTTP cases gated on it did not run. Other conditional skips remain as reported by unittest. The consolidated backend boundary suite passed 8/8.
- Syntax: all 56 frontend test/fixture modules, 62 backend test/fixture/package modules and 8 modified Vue scripts passed. Actual TrackTable template compiled using Vue runtime compiler; isolated Chromium with production menu CSS and placement code passed four narrow viewport/anchor scenarios and asynchronous content growth, with final actions reachable and internal scrolling not dismissing the menu. Not a full application build or HTTP/browser integration test.
- Product subtitle changed only in UI branding and README. TrackTable menu markup is identical except the added bounds class, and all existing operations and columns are retained. The five v308 reusable components and 65% lyric active state are byte-identical to the baseline. All backend production Python files are unchanged. The three unused legacy UI source copies in the context received the same branding replacement; their removal is not part of the patch.
- Run backend with `.venv/bin/python -m unittest discover -s tests/backend -p 'test_*.py'` and frontend with `node --test tests/frontend/*/*.test.mjs` in the project root. The equivalent quoted glob was used on Node 22 in this environment. Remove the old test paths listed in the delivery before running; the incremental ZIP cannot remove files. Full Vite build is blocked by absent frontend dependencies (`vite: not found`). Original apply_rch_patch.py was not supplied; independent ZIP/deletion overlay verification is performed instead.

## 0.1.0 — Development patch 308: reusable frontend controls

- Root Node test_*.mjs: 429/430 passed; the only failure is the same pre-existing stale root-layout assertion as patch 307 (424/425). Focused suite: 135/135. Five added tests cover shared pagination, search state and events, choice selection, native progress semantics, lyric opacity and integration wiring. Changed Vue scripts and Node test syntax: 23/23 passed.
- Vue 3.5.13 runtime compiler: all 19 changed or new Vue templates compiled. Isolated Chromium fixture mounted the five new controls with mocked RouterLink/icons and setup adaptation; link propagation and text fallback, pagination, native input focus/submit/clear, choice state and disabled behavior, and indeterminate/zero/determinate progress passed. This is an isolated component check, not the full application SFC build or a full visual comparison.
- Existing business scripts are unchanged except the extraction of the report pagination number calculation and removal of its replaced relative navigation wrapper. Ordinary/download table headers are identical, backend and README are unchanged, and LyricTools changes only the shared opacity from 80% to 65%. Parent scoped selectors retain local heights, spacing and responsive rules; browser visual comparison of the full application remains outstanding.
- Vite unavailable in this environment; production build not completed. Original apply_rch_patch.py missing; independent ZIP CRC and overlay byte comparison used. Python and supplemental frontend suites not rerun for this frontend-only change.

## 0.1.0 — Development patch 307: release polish

- Root Node test_*.mjs: 424/425 passed, with the existing stale root-layout assertion as the sole failure. Six new behavioral tests cover playlist write/refresh outcomes and error timers, loading and retry, download refresh request ordering, track navigation identity, external mobile follow and direct queue reset, and lyrics reads waiting for later queued adjustments. Existing album pagination test also exercises independent play/add, duplicate clicks, failure and unmount.
- Focused Python artist identity and HTTP blueprint tests: 4 passed, 3 skipped (Flask unavailable). Supplemental frontend: 28/29, existing obsolete FLAC import. Changed JS, Vue scripts and Python syntax: 20/20. Table headers are identical before/after; downloaded track navigation uses the existing batched current identity lookup with album_id included. No new endpoint or schema migration.
- Production build unavailable (Vite missing); actual Vue template compilation and browser UI unverified. The supplied source does not contain the user's locally adjusted lyric opacity or apply_rch_patch.py. Incremental archive verified by independent byte comparison; formal script validation not performed.

## 0.1.0 — Development patch 306: lyric controls, copy and README

- Root Node before/after: 418/419, same pre-existing stale root-layout assertion; focused UI, album metadata, audio diagnostics, fade and batch-fill suite: 143/143. Supplemental frontend before/after: 28/29, same pre-existing obsolete FLAC import.
- Focused Python: 2 passed, 3 skipped (Flask unavailable); broader Python run did not finish. Changed Python, JS and Vue script syntax: 27/27 passed. Production build blocked by missing Vite; browser visual checks and actual Flask HTTP checks not performed.
- Both lyric controls share the 80% active background, ordinary border and cover-blur hover rules; favorite retains the filled icon. Authorized copy changes preserve distinct field states and resource-unavailable error consumers; no HTTP status or error code changes. README retains public contracts and actual operation boundaries. Original apply_rch_patch.py is missing; independent ZIP overlay comparison is used, not represented as formal script validation.

## 0.1.0 — Development patch 305: lyric follow contrast

- Focused UI/navigation/shell tests: 46/46 passed before and after. Root test_*.mjs: 418/419 passed; the existing root-layout assertion remains the sole failure. The LyricTools script and template are byte-identical to v304; only the active style and its regression assertion change. Source overlay comparison before documentation changes: 603 files, only the two intended files differ. No browser visual test or production build performed. Original apply_rch_patch.py is unavailable; formal patch delivery validation is blocked.

## 0.1.0 — Development patch 304: navigation and UI refinements

- Root Node: 418/419 passed (baseline from the actual supplied v303 archive: 413/414). The same pre-existing frontend root-layout assertion fails in both trees because obsolete pre-migration source paths are present in the supplied archive. No architecture assertion was removed and no obsolete path was deleted. Focused suite: 104/104 passed, including physical-history navigation, independent-pane scroll restoration and cancellation, collection actions and extension labels. Updated existing source-location/template assertions for the requested changes.
- Shell navigation uses real router history deltas and retains the latest physical visit for each known full route; native browser history is not rewritten. Unknown pre-refresh history is not guessed. More restores the explicitly marked playback content pane after rendering, retaining bounded retries and user-interaction cancellation; lyrics follow is excluded. Tests use simulated router and DOM fixtures, not a running Vue application.
- Track tables retain their overflow actions; album and artist links use existing identities, not name guesses. Offline collection restrictions remain. FLAC action is named 编辑 FLAC 元数据, without changing plugin identity or the management page title. Product version remains 0.1.0. No backend, schema, playback engine, queue/resource lifecycle or Qobuz changes.
- Changed JS and Vue script syntax: 17/17 passed. Offline npm ci fails (ENOTCACHED vue-router 4.6.5); npm run build fails (vite not found). Real Vue template compilation, normal/offline production build, mobile/desktop application visual verification and HTTP were not performed. Python and supplemental frontend suite not rerun. Original apply_rch_patch.py was not included; independent incremental ZIP overlay verification is used instead, not claimed as the original script's result.

## 0.1.0 — Development patch 303: resource lifecycle, Qobuz settings and mobile More

- Root Node: 414/414 passed, including six new mobile navigation tests and one new Qobuz settings entry test. Player, extension, Qobuz and application shell focused suite: 91/91; More + Qobuz suite: 20/20. Initial extraction missed two references to the playback intent in ternary expressions; corrected and reran the suite. Updated the previous assertion that Qobuz had no settings action to verify its newly requested registration; existing generic host and independent Metadata Manager assertions retained.
- Resource preparation, attachment and release are extracted into one resource lifecycle owned by the existing Store. Reversing the extraction and state qualification reconstructs the previous Player Store byte-for-byte. Seeded v302/v303 differential: all 296 actual Store snapshots match on the controlled media and API fixture. Existing queue, streaming, offline, listening, fade and resource contracts are unchanged; no native adapter or new backend dependency.
- Qobuz settings reuse the shared provider dialog and the downloader's existing Dispatch identity. Tests verify the generic settings mount, dialog ownership, original request actions and cancellation signal. No core special case, new credentials or provider config. No actual Qobuz credentials or live service requests used.
- Mobile More remembers route and scroll on leaving the section or pagehide, restores the remembered page when entering from another tab, and returns to the menu when already in More. Desktop navigation and the other mobile tabs retain normal navigation. Mode-specific storage, unavailable extension fallback, modified clicks, bounded async-height restoration, cancellation on user interaction/new navigation and disposal covered. Chromium with a representative scrollable DOM, mobile viewport and simulated router: 4/4 scenarios passed (530px child position, 170px menu position, asynchronous 610px position and disabled plugin fallback). Storage persistence tested with a controlled storage fixture; no full Vue browser app test claimed. Restoration applies to the main scroll container, limited by actual available content and a roughly five-second wait; does not persist component-local drafts, nested scroll containers or loaded records.
- JS/Vue script syntax: 203/203 passed. Supplemental frontend: 28 passed, 1 pre-existing FLAC import failure. Focused Python: 8 passed, 3 skipped; backend and Python test sources unchanged, full Python not rerun. Offline npm ci fails (ENOTCACHED vue-router); normal/offline Vite build, actual Vue template compilation, full application browser and HTTP validation remain unavailable. Original apply_rch_patch.py unavailable; independent ZIP overlay validation used.

## 0.1.0 — Development patch 302: queue state and rolling queue policy

- Root Node: 407/407 passed, including seven new standalone queue tests; initial player and UI focused suite 40/40 passed. Supplemental frontend: 28 passed, 1 pre-existing FLAC import failure. Focused Python boundary/blueprint/plugin-free HTTP suite: 8 passed, 3 skipped; full Python not rerun (backend and Python test sources unchanged).
- Seeded differential probe executes the actual v301 and current Store actions using the controlled media/API fixture. All 296 snapshots match, including sequential/shuffle traversal, repeat, duplicates, queue insertion/removal/move, selection, seek, pause/resume, persisted restore, rolling refill and history trimming, and conversion to a finite queue. Snapshot comparisons include resource track, current audio URL, position, pause status and full queue traversal. This is a simulated media test, not an acoustic or full Vue browser test.
- Queue state and rolling policy modules run without Vue, Pinia or browser APIs, reuse queue-order.js and preserve the saved queue format. The Store owns resource cancellation, request generation, media events, persistence and fade/listening integration; no second queue, adapter, unused Native Playback contract or compatibility shim. Active entry removal retains the existing two-step order remapping/entry removal around resource disposal.
- Chromium representative DOM/CSS fixture: 24 light/dark and viewport/empty-state combinations pass; measured large waveform is exactly 60px (previous 61.1875px), compact waveform remains 28px. All other component templates/styles remain unchanged. JS/Vue script syntax checks pass (200 files). Product version remains 0.1.0.
- Offline npm ci fails (ENOTCACHED vue-router); actual Vue template compilation, normal/offline Vite build and full app browser/HTTP validation remain unavailable. Original apply_rch_patch.py absent; independent actual ZIP overlay validation used.

## 0.1.0 — Development patch 301: playback boundaries and UI refinements

- Root Node: 400/400 passed; initial focused 111/111, five new UI and browser media tests. One initial full-suite failure from offline-detachment fixture omitting the now-required package manifest was resolved by copying that manifest; the import resolution assertion remains. Supplemental frontend: 28 passed, 1 pre-existing FLAC import failure. JS/Vue script syntax: 198/198. Focused Python: 8 passed, 3 skipped; full Python not rerun (backend/Python tests unchanged).
- Release version is sourced from frontend/package.json (0.1.0); npm lock agrees. Standard and offline builds share the same entry. Version import and offline-detachment source checks pass; no actual Vite build claimed. The existing NetEase request User-Agent string is intentionally unchanged; it is a provider transport identifier, not a second maintained product version.
- Release grouping uses the original ordered groups, composer exclusion and multiple-nonempty-groups rule; preference persists across navigation, unsupported groups do not reset it, missing/denied storage degrades to an in-memory choice. Original eligibility matrix and ordering assertions retained. New test also verifies re-reading the persisted value.
- Actual Chromium CSS fixture with the existing light/dark theme and runtime rules, at viewport heights 900/650/410, verifies queue and lyrics empty states with both-empty and single-empty flags (24 combinations), plus queue summary. In the 900px both-empty fixture the lower pane extends from 213 to 370.5px, empty area from 110 to 267.5px, centered content; small panes retain scrolling. Waveform measures 68px before and 61.1875px after (CSS target 61.2px), compact 28px throughout. This is a browser test of the CSS and representative DOM, not a full Vue application/browser playback test. Initial 64px minimum was smaller than content in a short viewport, corrected to 80px.
- Now Playing component template exactly reconstructs original HTML after reversing adapters; original owner script unchanged; migrated scoped rules identical. 99 other original Vue components byte-identical. Player Store exactly reconstructs v300 after restoring five delegated browser methods; engine, queue, fade/listening, resource and persistence logic otherwise unchanged. Browser output detection merges the result into current state after awaiting the device query. No new audio engine, store, backend dependency or shared contract.
- Offline npm install fails (ENOTCACHED vue-router); real Vue template compilation, normal/offline Vite build, full browser app and HTTP unverified. Original apply_rch_patch.py unavailable; independent ZIP actual overlay validation used.

## v0.1.300 — Collection, settings, metadata and playback panels

- Root Node: 395/395 passed (389 existing, 6 new); initial focused suite 165/165, metadata and lyric follow-up 94/94, new page/panel suite 6/6. First full run 388/389 due to old QueueSummary source location; moved assertion to actual queue panel and retained all original coverage. Supplemental frontend: 28 passed, 1 pre-existing FLAC import failure. JS / Vue script syntax: 195/195 passed.
- Python full run was interrupted by the execution environment at approximately 77%; no final pass count claimed. Focused backend architecture/blueprint/plugin-free HTTP suite: 8 passed, 3 skipped. Backend and Python test sources unchanged. Offline npm install failed (ENOTCACHED for vue-router); no real Vue template compilation, normal/offline Vite build, browser or real HTTP verification claimed.
- Playlist state owns its request generation, filters and batch operations; settings merge preview retains submitted snapshot and defers scan; password flow keeps credentials local and clears them after success. Track metadata state preserves draft overlays, recommendation rules and disposed-editor protection; pure acceptance rules validate provider edit contracts. Four playback panels expose explicit props and events; no new player or library store instances in the extracted panels. Queue up/down icon imports were absent in the previous template and are now supplied.
- All 98 other existing SFC template/style tails remain byte-identical; after reversing adapter props and events, the four extracted playback panels and moved scoped styles reconstruct the original template and CSS exactly. Playback owner setup and all other source files outside the intended scope remain unchanged. This is structural verification, not browser render verification. Package manifests, route declarations, backend, schema, shared contracts, player engine and fade/history rules unchanged. Independent ZIP overlay validation replaces unavailable apply_rch_patch.py.

## v0.1.299 — Frontend feature page boundaries

- Root Node: 389/389 passed (383 existing, 6 new feature-page tests). First focused extraction: 120/120 passed; later focused run had one CSS assertion reading appended JS, corrected to the original scoped style range; final root suite passed. Python: 475 passed, 41 skipped, 165 subtests passed. Supplemental frontend: 28 passed, 1 failed (pre-existing `features/flac-manager/format.js` import). JS / Vue script syntax: 185/185 passed.
- Split HTTP and media formatting without changing function definitions. Library listing lifecycle and selection actions are separate; Folders request/snapshot ownership, menu and layout are separated; extracted FolderFileRow, ArtistAliasDialog and route-owned alias draft; Home request and carousel lifecycles and Search page state are independent. Source-based dependency-injected fixtures execute actual view setup and extracted factory declarations. New tests cover stale Library responses, folder provided context and cleanup order, layout persistence, alias response after identity changes, Home observer/request disposal and explicit component bindings.
- Original 95 SFC template/style tails match byte-for-byte; FolderFileRow and ArtistAliasDialog recomposition matches the original after reversing the explicit event/prop bindings and moving the original alias scoped CSS. HTTP + format function definitions concatenate to the original file exactly. All other modified production source files contain import-only changes. Backend, schema, contracts, package manifests, route declarations and Player Store unchanged.
- Offline npm install still fails (ENOTCACHED for vue-router); no real Vue template compilation, normal/offline Vite build, browser visual or real HTTP verification is claimed. Flask and Waitress unavailable; skipped tests do not count as passed. Independent ZIP overlay validation replaces unavailable apply_rch_patch.py.

## v0.1.298 — Application shell boundaries

- Root Node: 383/383 passed (379 existing, 4 new shell tests); existing shell-related focused tests 90/90 passed. Python: 475 passed, 41 skipped, 165 subtests passed. Supplemental frontend: 28 passed, 1 failed (pre-existing FLAC format import). JavaScript/Vue script module syntax: 173 files passed.
- Extracted login, navigation, header and playback sidebar without changing template DOM or CSS rules. Recomposition of the five extracted templates with the component visibility gates and toggle event reversed matches v297 exactly; extracted search/sidebar logic and watchers also match after whitespace normalization. App owns player initialization, session, extensions, lyric and artist-credit providers; root-owned search/sidebar state survives conditional component unmounts. Added tests for cache invalidation, keyboard/focus and pointer cleanup, offline search, sidebar persistence/media listener disposal and root wiring. Existing tests now target the extracted locations. One final-run Home fixture initially captured an unrelated declaration; adjusted the source slice, and the full suite passed.
- No backend, schema, shared contract, package, route, storage key, playback-engine or extension implementation changes. Offline npm install failed (ENOTCACHED for vue-router); no real Vue template compilation, normal/offline Vite build, HTTP/browser visual verification is claimed. Independent ZIP overlay verification replaces unavailable apply_rch_patch.py.

## v0.1.297 — Frontend source layout

- Root Node: 379/379 passed (376 existing, 3 new architecture tests). The first migration run had seven failures from obsolete test paths and route simulation; after updating those references without removing assertions, all existing tests passed. Supplemental frontend suite: 28 passed, 1 failed (the pre-existing FLAC format test imports the removed features/flac-manager path; left unchanged). Python: 475 passed, 41 skipped, 165 subtests passed before the source-export root marker correction; the corrected zip_project.py was then executed and its ZIP CRC and new App path verified.
- All 171 original non-entry frontend source files match v296 after resolving relocated relative references; extracted route declaration, bootstrap body and CSS import order also match. Module-mode syntax checks passed for 166 JS/MJS and Vue script files. Architecture tests check the root layout, literal relative imports, shared/core dependencies and generic host-only extension access. Existing offline remount and physical feature removal tests passed. No schema, backend runtime, package dependency, route path, storage key, shared contract, CSS rule or playback logic change.
- Offline npm install failed (ENOTCACHED for vue-router). Normal and offline Vite builds, real HTTP and browser verification remain unperformed. The literal-import guard is not a full JavaScript or Vue parser. Independent ZIP overlay verification replaces unavailable apply_rch_patch.py.

## v0.1.296 — Playback fade timing refinement

- Root Node: 376/376 passed; focused playback-fade, player-streaming and listening tests: 44/44 passed. JavaScript syntax checks passed for the timing module and both changed test files. Added a deterministic-clock check of all four full envelope durations, midpoint gain, exact endpoint and completion timing. Player integration waits now follow the configured constants.
- Resume 300 ms, pause 250 ms, manual switch out 400 ms and in 350 ms; the existing browser-only FADE_MS remains the single source. No player action, default preference, gain curve, cancellation, backend, shared contract, schema or plugin implementation changes. The v295 listening and resource-notice changes and v294 plugin boundary fixes are retained.
- Real browser/audio listening, Vite build and Python suite not rerun for this frontend timing-only change; frontend node_modules, Flask and Waitress are unavailable. Independent ZIP overlay and byte comparison performed; apply_rch_patch.py not provided.

## v0.1.295 — Playback resource notice, listening threshold and optional fades

- Final Python: 475 passed, 41 skipped, 165 subtests passed. Root Node: 375/375 passed. Focused listening/fade/player regressions passed (51 tests). Python 3.10 grammar: 150 backend files. Existing personal-data preservation tests construct historical short sessions directly rather than bypass the new ingestion rule.
- New sessions require 15 accumulated listening seconds; initial subthreshold or duplicated intervals do not create a history session. Existing qualified sessions accept short subsequent reports; legacy rows are not deleted. The 30-second play-count rule retains its short-track completion rule, with a 15-second minimum for new sessions. Home excludes uncounted legacy subthreshold sessions. Frontend qualification, pending-order recovery, pause/resume and persisted session recovery are covered by Node tests.
- Resource-unavailable errors carry a stable code and display separately from the playback content; lyric-load failure is distinct from no matching lyrics. Fade is default-off and uses one audio element, temporary gain, cancellation and original volume restoration. Scanner, cleanup, file relocation and all existing schema modules are byte-identical to v294. No SQLAlchemy or database migration.
- Flask/Waitress and frontend node_modules are unavailable here: HTTP tests remain skipped; no browser visual or Vite build pass is claimed. Supplementary frontend suite not rerun. Independent ZIP extraction and overlay verification replaces unavailable apply_rch_patch.py.

## v0.1.294 — Plugin DAO and architecture-guard correction

- Final Python: 473 passed, 41 skipped, 165 subtests passed. Boundary guard: 7 passed. Root Node: 366/366 passed. Four moved query functions are AST-identical to v293; all 149 backend Python files parse with Python 3.10 grammar. Core-only static import checks and SQL-call classification distinguish ordinary business execute calls from database execution.
- New HTTP regression copies backend and contracts into an isolated temporary tree, removes all optional plugin implementations and provider helpers, starts a fresh interpreter, and exercises authenticated core APIs, real scan, local lyrics, collection/metadata writes, original audio Range/download and missing-source handling. This test is skipped here because Flask is unavailable; no HTTP/browser pass is claimed.
- No frontend, schema, connection, playback-history, fade, scanning policy, or Credits implementation changes. Independent ZIP overlay verified against final tree; apply_rch_patch.py was unavailable. Evaluation-only cleanup command was verified on a disposable SQLite fixture, not run on a user's database.

## v0.1.293 — Core dependency and query-contract boundaries

- Final Python: 470 passed, 40 skipped, 165 subtests passed. Four new tests verify explicit shared service resources and operation lock, literal wildcard search and album selection/artist membership, SQL execution ownership and absence of SQL predicate construction in the targeted services. Focused regression: 14 passed (including v291/v292 boundary tests and random tracks). Root Node: 366/366 passed.
- Actual v292 SQLite fixture including provider cache and separate administrator database opened by v293: 76 library Schema objects, 23 non-system tables, stored rows, authentication Schema and read projections match; v293 writes read identically in v292. Integrity check OK, foreign key check empty.
- All 147 backend Python files parse with Python 3.10 grammar. All 74 route declarations and handler ASTs equivalent after restoring renamed dependency bindings, including disabled diagnostics. Nine Controller factories now inject only necessary services. Core service predicates and sorting belong to persistence modules; direct database execution elsewhere is limited to transaction and connection controls. Shared SQLite connection policy, requirements, frontend, cross-language contracts and existing DDL unchanged.
- Flask/Waitress unavailable; dependency installation returned no matching Flask distribution in this environment. Actual HTTP and browser integration not run; 40 skipped tests are not counted as passed. Supplementary frontend suite not rerun. apply_rch_patch.py unavailable; independent ZIP overlay verification performed.

## v0.1.292 — Cross-domain read models, derived indexes and remaining persistence boundaries

- Final Python: 466 passed, 40 skipped, 165 subtests passed. Four new tests cover genre and composer refresh failure rollback (including dirty markers and new identities), provider cache rollback and no-replace semantics, and static SQL/transaction ownership constraints. Focused after extension/reference changes: 124 passed, 1 skipped, 73 subtests passed. Initial focused failure was a stale Home test reference and was corrected. Root Node: 366/366 passed.
- Actual v291 database fixture including provider metadata cache and separate administrator database opened by v292. All 76 library sqlite_master objects, 23 non-system tables, stored rows and home/search/genre/composer/statistics/source/track/album/artist/collection/playlist/cache/auth read projections match. v292 writes read identically by v291; fresh library and auth schemas match; integrity_check=ok and foreign_key_check empty. Auth file mode remains 0600.
- All 147 backend Python files parse with Python 3.10 grammar. 74 route declarations unchanged, including disabled diagnostics; Home now uses explicitly composed service. Application registration, core database policy, requirements, playlist and listening implementations, frontend and contracts byte-identical. No SQLAlchemy or database migration. SQL execution sites in backend now confined to repository/schema modules, transaction/connection commands, and existing artist schema initialization; SQL predicates and SQLite-specific connection behaviors still need review before database framework migration.
- Flask/Waitress unavailable; actual HTTP and browser integration not run. Supplementary frontend suite not rerun. apply_rch_patch.py unavailable; independent ZIP overlay verified against final worktree.

## v0.1.291 — Persistence boundaries for track maintenance, artists, metadata and lyrics

- Final Python: 462 passed, 40 skipped, 165 subtests passed. Four new tests cover explicit dependencies and persistence boundaries, rollback of index membership updates to a Savepoint while preserving the caller’s outer write, rollback of track overlay on album write failure, and lyric-offset rollback. Focused after artwork/injection changes: 111 passed, 1 skipped, 21 subtests passed. Root Node: 366/366 passed.
- A v290 SQLite fixture with tracks, favorites, listening, playlists, saved metadata and lyric offsets was opened by v291. All 74 sqlite_master objects, 22 non-system tables, stored rows and read projections match. v291 writes to metadata, lyrics, artist pin, favorites and listening read identically in v290. Fresh v291 schema matches exactly, integrity_check=ok, foreign_key_check empty.
- All 135 backend Python files parse with Python 3.10 grammar. Controller source (74 route declarations, including disabled diagnostics), application registration, shared SQLite connection policy, requirements, playlist and listening implementation, and frontend files are byte-identical. No SQLAlchemy or database migration. Cross-domain search/home/discovery, derived indexes, authentication and extension caches still have SQL outside these repositories.
- Flask/Waitress unavailable; actual HTTP and browser integration not run. Supplementary frontend suite not rerun. apply_rch_patch.py unavailable; independent ZIP overlay checked against final worktree.

## v0.1.290 — Favorites, listening and library domain layers

- Final full Python: 458 passed, 40 skipped, 165 subtests passed (v289: 454 passed, 40 skipped, 165 subtests passed). Four new domain tests cover explicit service dependencies, transaction ownership, favorite rollback, listening session/segment failure rollback and retry/idempotency, and consistent cross-domain projections. Initial migration exposed stale collection test aliases and scan mock service collisions; all fixed and rerun. Root Node: 366/366 passed.
- Actual v289 database with three indexed tracks, track/album favorites, listening events and a playlist opened by v290: all 74 sqlite_master objects, 22 non-system tables, stored rows and track/album/artist/search/collection/playlist projections match. Fresh v290 schema also matches exactly. v290 favorite and listening writes read identically by v289; integrity_check=ok, foreign_key_check empty.
- All 74 route declarations match v289, including unregistered audio diagnostics. Python 3.10 grammar: 131 backend files. Shared SQLite connection policy and frontend unchanged. Artist identity/index mutations, track maintenance, cross-domain read models and some existing SQL predicates remain for subsequent refactors. No new database dependency or schema migration.
- Flask and Waitress unavailable; actual HTTP registration/authentication integration and browser tests not run. Supplementary frontend suite not rerun. Patch application verified by independent ZIP member/overlay comparison, not apply_rch_patch.py.

## v0.1.289 — Playlist service and repository

- Full Python: 454 passed, 40 skipped, 165 subtests passed (v288: 450 passed, 40 skipped, 165 subtests passed). Initial focused suite: 22 passed, 2 skipped, 12 subtests passed. Four new playlist layer tests passed, covering caller-owned transactions and visibility, rollback of a partially inserted new playlist using a failing SQLite trigger, retry and lock release, reorder/removal/merge identity/cascade, and layer constraints. Root Node: 366/366 passed.
- Actual v288 fixture database opened by v289: all 74 SQLite schema objects, 22 non-system tables, playlist detail/list, favorites and JSON export match exactly; v289 reorder/rename/removal read back identically by v288. Schema unchanged; integrity_check=ok, foreign_key_check empty. All 74 route declarations match v288 (including the unregistered audio diagnostic); Python 3.10 grammar: 112 backend files passed.
- Shared database connection policy and all frontend source files unchanged. Existing cross-domain read models and generic personal-data cleanup remain for subsequent domain refactors. Flask and Waitress unavailable; HTTP integration and browser tests not run. Supplementary frontend suite not rerun.

## v0.1.288 — Centralized HTTP controllers

- Full Python: 450 passed, 40 skipped, 165 subtests passed (v287: 449 passed, 40 skipped, 165 subtests passed). Focused controller and local diagnostics: 6 passed, 3 skipped. Root Node: 366/366 passed.
- All 74 route declarations and handler ASTs exactly match v287, including the unregistered audio diagnostic. Authentication guard, dispatch error hook and global response headers match; common HTTP handlers and offline shell unchanged. Python 3.10 grammar and controller global-symbol checks pass. The Flask route ownership regression now covers 115 explicit method/path pairs including automatic HEAD, excluding OPTIONS; runtime assertions skipped because Flask is unavailable.
- Business service and database source files (except the diagnostic HTTP factory extraction), schema, dependencies and all frontend files are byte-identical. No new database framework. Real Flask/Waitress HTTP and browser tests not run; dependency installation failed. Supplementary frontend suite not rerun.

## v0.1.287 — Library services and database boundary

- v286 baseline Python: 447 passed, 40 skipped, 165 subtests passed. Final v287 Python: 449 passed, 40 skipped, 165 subtests passed. New tests cover SQLite PRAGMAs, commit/rollback/connection close, shared transactions and shared operation lock. First migration run found wrong GlobalSearch receiver, outdated embedded subprocess fixture calls and an unrelated homonymous variable replacement; fixed before final run. Final root Node: 366/366 passed.
- Actual v286-to-v287 fixture database comparison (two WAV tracks, playlist, favorite, lyric offset): 74 sqlite_master objects, 22 non-system tables, stored rows, PRAGMAs, configuration, track/album/playlist/collection/folder results equal. v287 writes to playlist and favorites were read back by v286 with equal results. SQLite integrity_check=ok, foreign_key_check empty.
- All 65 moved methods match the original AST after normalizing only receiver paths/method names; scan_stamp and album_year_key match exactly. Python 3.10 grammar passed; all 74 route declarations unchanged, app.py and all frontend files byte-identical. No dependencies added and no schema migration.
- Flask/Waitress unavailable; real HTTP integration and browser UI not executed. Root Node suite run; supplementary frontend suite not rerun (v286 recorded a pre-existing FLAC format import failure).

## v0.1.286 — Backend domains and Blueprints

- v285 baseline Python: 447 passed, 38 skipped, 165 subtests passed. Final v286 Python: 447 passed, 40 skipped, 165 subtests passed. Two new Flask-specific tests cover route ownership, application-wide guard, extension error envelope and bearer/session separation; skipped because Flask is unavailable. Four stale mock targets introduced during relocation were corrected; focused file-location/organizer regression: 39 passed, 1 skipped, 9 subtests passed.
- Root Node: 366/366 passed. Combined root and supplementary frontend tests: 394 passed, 1 failed (pre-existing missing `features/flac-manager/format.js` import in `frontend/tests/flac-format.test.js`), identical on v285 and v286. Frontend source and the v284/v285 waveform source/test members are byte-identical.
- Python 3.10 grammar and HTTP module global-symbol checks passed. AST comparison: all 74 declared route registrations and handler bodies preserved, allowing only `app` to `current_app` reference changes; 73 are registered by the application, one optional audio diagnostic remains unregistered. Global auth, CSRF, header/error, SSE and offline shell handler bodies preserved.
- Real Flask/Waitress HTTP integration and browser UI not executed; required packages unavailable and pip installation failed. No new dependencies, database schema changes or frontend changes.

## v0.1.285 — Restore compact player layout

- Root Node suite: 367/367 passed after updating the layout assertion to reject waveform-specific grid widening. Compact geometry, native seek input and large waveform checks remain intact.
- Chromium isolated fixture with the existing synthetic 240-second FLAC: waveform width matches v283 at 741, 800, 980, 981, 1024, 1280, 1440 and 1920 CSS pixels; at 1440 px, 714 → 526 px, 238 → 175 bars; thin-bar geometry unchanged. Native range click and keyboard step passed.
- Vite build blocked by missing Vite; full Vue application and real library not tested. No backend changes or Python suite rerun.

## v0.1.284 — Responsive compact waveform geometry

- Root Node suite: 367/367 passed (8 waveform tests). Compact geometry tests cover widths from 90 to 1800 CSS pixels, short level arrays, empty and hidden tracks, fixed thin bars, bounded sample count, and unchanged large geometry.
- Chromium isolated fixture, using the actual theme CSS and waveform functions with one 240-second synthetic FLAC analyzed by the existing RMS backend: at 1440 CSS pixels, waveform width 526 → 714 px, displayed bars 100 → 238; light and dark comparison inspected. Tested layouts at 741, 800, 980, 981, 1024, 1280, 1440 and 1920 px; native range click and keyboard step passed. Ordinary layout width matched at 981 and 1440 px. Surrounding controls are representative HTML, not a running Vue application.
- Vite build attempted but unavailable (vite not found); full application and actual library, mobile touch and mounted Vue lifecycle are not verified. Backend unchanged, no Python suite rerun. No changes to waveform cache, API, preferences or playback path.

## v0.1.283 — Waveform contrast and geometry correction

- Python full suite: 447 passed, 38 skipped, 165 subtests passed. Focused waveform suite: 8 passed, including the original silence/opposite-phase and cache tests, regeneration of obsolete peak caches, and a real 96 kHz FLAC with identical short transients but different sustained signal energy. Source checksum unchanged. HTTP integration remains skipped because Flask is absent.
- Node full suite: 365/365 passed. Waveform tests verify RMS display aggregation, rounded geometry, silence, contrast, shared request, stale response rejection, ordinary default and existing seek input. Python 3.10 grammar and changed JS/Vue script syntax checked.
- Chromium isolated rendering fixture used actual v282/v283 waveform extraction, SVG path functions and component CSS on the same synthetic 36-second 24-bit/96 kHz FLAC. Old peak data: 250–250; new normalized RMS data: 26–255. Visually inspected rendered comparison; native range click and keyboard interaction passed. The fixture uses simplified surrounding layout and theme variables, not a running Vue application.
- Vite build attempted; unavailable (vite not found). Full application layout, real-library waveform and mobile touch behavior not tested. No changes to playback output, settings preference, or other features. Existing v280/v281 changed source/test members match byte-for-byte.

## v0.1.282 — Optional waveform seekbar

- Python full suite: 445 passed, 38 skipped, 165 subtests passed. Focused waveform tests: 6 passed, including a real 24-bit/96 kHz stereo FLAC with silence and opposite-phase channels, bounded peak count, cache hit and source replacement, corrupt cache, missing dependency, busy analysis and source change during analysis. Focused tests rerun after enabling FFmpeg fail-on-decode-error. Source SHA-256 unchanged. HTTP waveform authentication/cache regression added; skipped here because Flask is absent.
- Node full suite: 365/365 passed (6 new waveform tests). Controlled script tests cover ordinary default, persisted preference, shared request, stale response rejection, cancellation on disable/disposal, busy retry, malformed response and ordinary fallback, peak pooling and existing seek control. Python 3.10 grammar and changed JS/Vue script syntax checked. No changes to playback store, online/offline resource selection, transcode, Signal Path or v280/v281 source changes.
- Synthetic 240-second stereo FLAC, 24-bit/96 kHz: 512 points, initial analysis 0.438 s, cached retrieval 0.0002 s, one 1,650-byte JSON cache file in this environment. Not a real-library or cross-device benchmark.
- Vite build attempted; unavailable (vite not found). Real browser rendering, browser keyboard/touch interaction and HTTP integration are not verified in this environment. No new package dependency.

## v0.1.281 — Shared catalog lookup deadline

- Node focused album metadata tests: 75/75 passed; root Node suite: 359/359 passed. Simulated timers cover Search and Fetch on Apple Music, mora and Qobuz, 120,000 ms deadline, cancellation, successful response cleanup, per-provider isolation, retry with original parameters and rejection of late responses. Changed Vue script and test JavaScript syntax checks passed.
- Vite build attempted; unavailable (vite not found). Live provider requests and browser UI not tested. Python suite not rerun because backend files are unchanged. Provider HTTP timeouts, retry policy and downloads unchanged.

## v0.1.280 — Original product diagnostics and dropdown tabs

- Replayed all 13 affected albums (102 tracks) from the user-provided read-only diagnostic output through the actual mora diagnostic function using reconstructed native tag and cached-track facts: 70 identity-only tracks (11 albums), 30 audio-spec conflicts (one fripSide album), two unmatched tracks (HIKARI and Greatest Works Of Art). Album counts overlap. The replay is not a live-library test. Original identities and actual paired remote materialNo values remain visible; unmatched linked values are null.
- Python full: 439 passed, 37 skipped, 165 subtests passed; focused batch tests: 40 passed. Root Node: 358/358 passed. Python 3.10 syntax and changed Vue script JavaScript syntax checked. Tests cover native identity across changed distPartNo, distinct IDs with real paired specifications, unique normalized title/duration evidence, competing local tracks, native reservation, missing duration, incomplete product lists, processing-evidence filters, independent diagnostics, selection, original-product subgroups and dropdown tab selection/keyboard state. Existing read-only/signature tests pass. Candidate/search functions, public release matching, extraction and batch write/plan code unchanged. No database schema changes.
- Vite build attempted, blocked by missing Vite. Browser rendering, real HTTP and the actual user library have not been tested; supplementary frontend suite not run. UI state tests are script-level, not DOM tests.

## v0.1.279 — mora original product identity

- Reproduced the screenshot-style DFXX00001B02A / DFXX00001B00Z_96-S01002 false positive with an Exact Match on v278; the new SQLite regression fails on v278 and passes on v279. Tests cover reliable missing materialNo, identical distPartNo with different materialNo, incomplete/duplicate/zero remote IDs, inconsistent declared count, conflicting local UUIDs, reordered tracks, purchased subsets, mixed sources and independent audio diagnostics. No network or database writes by diagnostics.
- Final Python full: 438 passed, 37 skipped, 165 subtests passed; targeted Python: 81 passed, 19 subtests passed. Root Node: 356/356. Python 3.10 syntax passed. Three v278/v279 fixture comparisons (correct identity, missing identity, sampling-rate conflict): candidate results, previews/signatures and lists identical except originalProductDifferences. v278 batch code/UI, v277 audio specification logic and all nine extension declarations byte-identical. No schema changes.
- Vite build attempted, unavailable (vite not found). Real browser, live HTTP and actual user library not tested; supplementary frontend suite not rerun.

## v0.1.278 — Batch processing progress filters

- Python full suite: 437 passed, 37 skipped, 165 subtests passed. Root Node: 356/356. Final targeted Python rerun: 38 passed (including Tag apply progression assertions); targeted Node: 15/15. Python 3.10 syntax check passed. Tests distinguish raw tags, association-only, empty overrides, saved manual/Tag/online values, cache-only evidence and cache/ISRC failures; verify refresh and selection behavior.
- Compared three fixture states (initial, subset write, final write) against v277: nine previews and signatures, and three lists excluding only the new hasSavedResult field, match exactly. Fixed extension declarations and mora diagnostics unchanged. No schema changes or migrations.
- Vite build attempted, unavailable (exit 127). Browser and actual user library not exercised; supplementary frontend suite not rerun.

## v0.1.277 — Batch diagnostic regression fixes

- Independently reconstructed v276, 363 files, identical to the prior delivery. New SQLite fixture reproduces string-zero suppression and cross-format false-positive mora audio comparisons; compatible package fallback and explicit track evidence now behave correctly, without network access or database writes. New Node test exercises globally visible original-product failures and resetting combined filters without counting failures as confirmed differences. Original v276 reproduction fails.
- Full Python: 436 passed, 37 skipped, 165 subtests passed; root Node: 356/356. All 685 product/match cases, six normal batch snapshots including signatures, and local audio/context/scan fixture outputs are byte-identical to v276. All relative frontend source import paths resolve in a static path check (577 references). Supplementary frontend/tests: 28 passed, one failed because the old FLAC-format import path is absent; the same test fails in the original v247 and is left unchanged.
- Vite build attempted, Vite unavailable (exit 127); actual browser, Flask HTTP and user library not exercised.

## v0.1.276 — Fixed plugin identity and metadata completion checks

- Independently reconstructed v275 (363 project files). Full Python: 435 passed, 37 skipped, 165 subtests passed; root Node: 355/355. Python 3.10 syntax checked. All 685 existing product/match results, six default batch snapshots including signatures, and audio/local-context fixture outputs match v275 byte-for-byte.
- Nine actual services discover via the same named directories and fixed entry points. Display-name-only edits preserve action contracts, disabled choices and data; invalid manifest IDs are rejected. Physical removal leaves an empty host and standard manual metadata saving works. The once-only disabled-ID migration command was exercised against a temporary legacy settings file, preserving its backup and unknown entries; a second run leaves it unchanged and actual services honor the migrated disabled choices. Existing service-specific data paths remain unchanged.
- Cached mora native track evidence detects original product identity, bit-depth and sampling-rate differences; AAC bit depth and unpaired/mixed-source tracks are excluded. Qobuz per-track maximums below local specifications report conflicts; larger maximums are not proof of a different edition. Tests verify no HTTP requests, no changed database state, no altered writes or signature, and isolation of diagnostic exceptions. A manual complete unlinked album has zero missing and zero fillable fields. Frontend tests exercise independent completion and check filters, including default tag ISRC comparison.
- Vite build attempted, failed because Vite is unavailable (exit 127). Flask HTTP tests skipped in this environment; actual browser, live APIs and real user library not exercised.

## v0.1.275 — Single extension identity

- Independently reconstructed v274 (363 files). Full Python: 432 passed, 37 skipped, 165 subtests passed; root Node: 355/355 (includes shared fixture module). The 685 product/matching results, six default batch snapshots including signatures, and seven audio/local context fixture outputs are byte-identical to v274.
- In separate temporary copies, rename all nine declarations without modifying source. Actual backend services initialize, action contracts and limits remain identical, safe dispatch probes return unchanged values, old IDs are rejected, and persisted disabled choices and service JSON files survive repeated renames. Frontend tests execute real declarations, registry actions/pages/settings and component request functions with renamed bindings; FLAC request header and JSON body agree. Duplicate IDs/entry keys and mismatched UI identity are rejected. Physical removal tests still pass.
- The stable frontend entry is also the enable/disable persistence key; Provider identities, explicit route paths, private mount identifiers and existing data directories are independent of the mutable registration ID. No data migration. Vite build attempted but Vite unavailable (exit 127); actual browser and live HTTP/user library not tested.

## v0.1.274 — Declarative matching and plugin boundaries

- Independently reconstructed v273 from v247 and the accepted overlays (350 files). Full Python: 431 passed, 37 skipped, 165 subtests passed; root Node: 354/354 (includes the shared test fixture module). All 685 existing product/match outputs, six default batch snapshots including signatures and seven audio/local-context fixture outputs are byte-identical to v273.
- Two newly declared HTTP sources use native identity, recording and audio evidence in actual Metadata Manager and Organizer search paths; cached search requires no extra detail request. Conflicting ISRC or sample rate prevents a match. The same test passes after physically removing all four built-in online implementations, shipped presets and Qobuz provider package. Optional match evidence failure does not bypass the prior batch diagnostic/write guard.
- Actual startup discovery initializes nine installed services without errors. With all concrete extensions removed, the generic host has zero registered entries and the standard save/index probe passes; stripped standard Python suite: 146 passed, 2 skipped, 55 subtests. Node registry tests exercise empty physical entries and a newly installed declaration. FLAC duplicate-comment structure is readable, editing refuses it and integrity reports failed without changing bytes.
- Frontend build attempted: Vite not installed (exit 127). Full Flask HTTP and actual browser, online APIs and the user music library not exercised. Generic host is retained.

## v0.1.273 — Source boundary and completion evidence

- Baseline: independently reconstructed v272 (350 project files, byte-identical to verified v272). Full Python: 428 passed, 37 skipped, 165 subtests passed; root Node: 352/352. All 685 product/matching cases, six default batch snapshots including signatures, and the seven-audio/local-context fixture outputs match the v272 reference exactly.
- Standard Qobuz tag identity extraction remains available without the online implementation. Qobuz product input validation lives in the existing Provider product module, reuses native identity parsing, and retains the original validation messages. A missing complete product module now also reports Qobuz identity capability unavailable; existing independent-provider and healthy-source write protection checks remain in place.
- Tag-only completion requires a saved nonempty value corroborated by current original tags under the active policy. Tests exercise mismarked saved values, selected album-tag subsets, genuine saved track values, and later original-tag changes without altering saved data. The older save-validation behavior is unchanged. The completed filter excludes cache-read failures even when another source is cached; existing cache filters and UI text remain unchanged.
- Frontend build attempted: Vite not installed (exit 127). No live API, actual user library or browser validation.

## v0.1.272 — Metadata handler contract and local completion

- Reconstructed v271 from original v247 and 13 accepted overlays (350 project files, equal to the independent v271 audit). Original-signature Handler and Tag completion regression tests reproduce both failures on v271. Real SQLite reads exercise restored handler calls, nested operations, concurrent requests, scope cleanup after failures and separate signature/response error classification. Existing native facts reuse assertions pass. Tag test commits a subset then the remainder, verifies saved provenance, unchanged cache/index rows and current policy evidence; Node tests cover completed, pending, absent results and diagnostic errors without changing cache filters.
- All 685 product/matching outputs, six complete default-policy batch list/preview snapshots including signatures, seven real audio fixtures and local context/Organizer scan outputs equal v271. Full Python: 426 passed, 37 skipped, 165 subtests passed; root Node: 352/352. No new module, schema migration, cache format, provider policy or UI text changes. Live APIs, real user library and browser not exercised; frontend build attempted but Vite unavailable (exit 127).

## v0.1.271 — Local identity evidence and explicit Tag acquisition

- Baseline reconstructed from v247 + v256–260 + v262–265 + v268–270 (350 project files, identical to verified v270). Full Python: 424 passed, 37 skipped, 165 subtests passed; root Node: 351/351. Two new Python cases exercise disabled online providers, actual Tag-only fill and saved provenance, explicit acquisition for all supported tag fields, fallback order, absent-tag preservation, unchanged default source profile and unchanged cache/index rows. One new Node case exercises local selection and mixed-source product link staging without a synthetic Tag link. Existing source availability/native-context and component assertion changes reflect the deliberate contract changes, not relaxed original match/write policy.
- All 685 product/matching cases and all six complete default-policy batch list/preview snapshots including signatures match v270. Seven actual audio samples and both local contexts and Organizer scan group match after flattening only the new `native` evidence namespace. Existing named evidence keys and provider presentation references remain unchanged. Original Composer/ISRC saved-overlay policy and explicit empty online values retained; missing Tag values cannot clear an overlay. Tag is optional only for fields with previously defined original-tag extraction; no change to factory/installed policies, database schema, product refs, online cache or file tags.
- Frontend build attempted: unavailable Vite dependency (exit 127). Root Node tests exercise component logic but not a browser or bundler. Live API, actual user library and project-external consumers of local context not tested. Dedicated patch-check script absent; incremental archive independently reconstructed and verified by file comparison.

## v0.1.270 — Shared facts from native candidate through field acquisition

- Baseline reconstructed from v247 + v256–260 + v262–265 + v268 + v269; all 350 project files equal the previous verified v269 tree. Full Python: 422 passed, 37 skipped, 165 subtests passed; root Node: 350/350. Three additional tests cover cached single-field reads and ISRC confirmation, independent custom decoder and retry after an invalid configured cache response, and response replacement/JSON text validation. Existing business assertions retained; affected internal handler-call and reuse-count assertions updated.
- Actual two-provider SQLite batch preview: Apple JSON decodes 4 → 1, mora JSONP decodes 3 → 1, configured track fact extractions 6 → 4. Single-field Apple fetch: JSON decodes 5 → 1, track fact extractions 6 → 2. Counts include native and configured decoder calls; returned results and batch signature unchanged. All 685 product/matching cases and six complete batch list/preview snapshots equal v269. No UI, schema, manifest, cache-key, or business match policy changes.
- Native metadata handlers receive the operation-scoped product argument; configured decoding remains authoritative when it differs from native decoding. A changed response clears only that operation's cached facts. Independent English resources, raw download and original-tag ISRC confirmation retained. Live APIs, actual user library, browser and Vite build not exercised. Incremental archive verified separately by overlay and byte comparison; supplied dedicated patch-check script absent.

## v0.1.269 — Shared facts across batch planning and ISRC confirmation

- Baseline reconstructed from v247 + v256–260 + v262–265 + v268 combined overlay (complete v267, 350 files); exact comparison with the previous verified tree. Candidate: 419 Python passed, 37 skipped, 165 subtests passed; root Node 350/350. Two new tests instrument actual cached planning and interactive bulk acquisition (candidate fetched from SQLite and supplied to the interactive test). No existing business assertions changed.
- Full cached preview fixture with Apple and mora: configured decoder calls 8 → 5, track facts extraction 8 → 6, all 13 planned writes unchanged. Interactive Apple acquisition with two requested fields: decoder calls 2 → 1, track fact extraction 4 → 2; original-tag ISRC conflict unchanged. A new cached response produces updated field values and a new plan signature; database rows unchanged by preview.
- Six complete batch list/preview snapshots including signatures and 685 product/matching differential outputs compared directly against the full v267 baseline, all identical. Prior diagnostic failure isolation, write guards, supplemental-source scope, missing shared module recovery and response/mapping isolation remain in the suite. Facts scoped to the operation, with existing response/mapping identity checks. No frontend, provider registration, data format or schema changes. Live API, user database, browser and Vite build not exercised.
- Incremental overlay verification and syntax checks performed separately; dedicated patch-check script absent from supplied project/context.

## v0.1.267 — Shared decoded product facts

- Baseline: original v247 + v256–v260 + v262 restore + v263–v266 (350 project files); v261 and v248–v255 excluded. Candidate full suite: 417 Python passed, 37 skipped, 165 subtests; root Node 350/350. Three additional tests exercise actual cached bulk field acquisition, reuse scoped to the response and provider mapping, and independent resource/position semantics. Existing business assertions retained; direct calls to the removed raw-track extraction helper migrated to the shared facts interface.
- Instrumented two-track mora cached product, three fields: shared decoder calls 6 → 1; track fact extraction calls 6 → 2. Complete field result and database state unchanged. Six full normal batch list/preview snapshots (including signatures and supplemental association) and 685 product/matching differential outputs equal v266. Prior fault-isolation and date regression tests remain covered by the full suite.
- Release matching uses shared facts and validated recording evidence directly; it no longer imports the track field adoption module. Parsed facts live only in the current operation; mapping reloads or different raw responses do not reuse that object. Native display mappings remain independent of configured evidence mappings. No new files, UI changes, data schema, cache key or manifest changes. Live API, real library and browser not verified.
- Incremental archive checked via independent overlay and byte comparison. Dedicated patch-check script absent from supplied context.

## v0.1.266 — Batch diagnosis isolation and stored associations

- Baseline: v247 + v256–v260 + v262 restore + v263–v265, excluding v261 and v248–v255. Both new regression tests fail on v265 (one list exception, one extra supplemental column) and pass on v266. Python full suite: 414 passed, 37 skipped, 165 subtests; root Node: 350/350. Original normal business assertions retained; two direct diagnostic test calls now use the single-product comparison contract.
- Real SQLite fixture: optional position capability import or execution failure after a successful cached product read; the source remains cached and reports ISRC failure. Healthy-source fallback, preserved original-tag confirmation, stale plan rejection, successful unaffected field commit, unchanged cache/track rows, and full recovery after restoring the capability. Invalid supplemental manifest after reload and fresh registry retains saved association without adding a batch column; original core unavailable association and shared-module recovery tests retained.
- Six complete normal list/preview snapshots (including signatures and a supplemental association) match v265 exactly; 685 product/matching differential cases equal the verified v247 baseline results. Both comparisons of a cached product reuse the same mapped ISRC rows and preserve their independent matching semantics. No new provider registry machinery, data schema, cache keys, or configuration changes.
- Vite build attempted but unavailable (`vite: not found`). No real browser, live API or user database validation. Incremental ZIP checked via independent overlay and byte comparison; dedicated patch checker absent from supplied project/context.

## v0.1.265 — Capability boundaries, persisted associations and delivery dates

- Baseline: original v247 + v256–v260 + v262 restore + v263–v264 (350 project files); v261 and v248–v255 excluded. Previous v264 audit: 408 Python passed, 37 skipped, 165 subtests; final candidate: 412 passed, 37 skipped, 165 subtests. Root Node suite: 349/349. Related suite: 51 passed, 32 subtests. All 685 cumulative product/matching differential cases against v247 identical.
- Four new tests exercise independent JSON search/detail with actual Apple and OTOTOY implementations removed in a fresh process; persisted association visibility and other cache reads on invalid manifest/reload and fresh registry, restoring original config; malformed Apple and Qobuz cache records without changing any stored rows; the supplied mora non-midnight delivery date from saved JSONP, distinct album and track date sources, invalid date/time rejection and unchanged saved-field validation. Existing incomplete Apple cache behavior remains a missing complete response, not a corrupt cache. Existing missing shared module and cache recovery regression retained.
- Removed manual dependency inventory and speculative provider-wide availability checks; valid config remains enabled until the requested capability succeeds/fails. Stored-only association columns are not enabled providers. Normal business assertions preserved; previous preflight-specific test expectations updated. No database/schema, user manifest or cache key migration. Remaining shared product parsing migration is not part of these repairs.
- Vite build attempted, failed because vite is not installed. No live API, real library or browser verification. Dedicated patch-check script absent; independent incremental overlay verification used.

## v0.1.264 — Shared product projection and presentation

- Baseline: original v247 + v256–v260 + v262 restore + v263; 349 project files verified byte-for-byte against the previous accepted development tree. v261 and v248–v255 excluded. Python: 408 passed, 37 skipped, 165 subtests passed; Node root suite: 349/349. Targeted Python suite: 64 passed, 45 subtests passed. Previous baseline: 407 Python passed, 37 skipped and 349 Node passed.
- Native search/detail regression: Apple declared count and Qobuz returned count remain distinct, absent track titles retain source semantics, full raw payload and identifiers retained; four built-in providers and custom JSON provider exercise the same detail projection. Existing matching and cache-only batch assertions retained. Missing shared matching module incident test still passes.
- Cumulative differential against v247: all 685 product/matching outputs identical. Original UI strings and action callbacks preserved; existing frontend assertions moved to the shared component, not changed to accept different displayed values. Node tests exercise formatting and panel behavior. Vite build attempted but unavailable because vite is not installed in this environment; browser and live library/API not verified.
- Incremental ZIP CRC and independent overlay checked; no deletions. Dedicated patch-check script not present in supplied project/context; independent byte comparison used.

## v0.1.263 — Boundary fixes and cache-read failure regression

- Implementation baseline: v247 + v256–v260, with the original v260 release_match.py restored (v262). v261 is not a prerequisite. 407 Python tests passed, 37 skipped, 165 subtests passed; root Node tests 349/349. Baseline v260 previously verified 402 Python passed and 347 Node passed.
- Incident regression: three providers with stored SQLite product caches and saved links; remove shared release_match.py in a fresh process, all three are reported as read errors instead of cache misses. Restore the original module and the complete batch list result is identical. Remove only mora.py, the other two providers still read cached data. All four incident runs preserve tracks, album metadata, track metadata, and cache rows. Browser state tests keep enabled unavailable provider columns and exclude failure-only rows from uncached counts.
- Prior boundary fault cases: missing/damaged factory presets with valid installed configuration; invalid/duplicate user configuration; missing provider modules and import-time failures; shared local source identities. Original normal business assertions retained; manifest and error-state expectations updated for the authorized fault-isolation behavior.
- Cumulative differential against v247: 685 identical product/matching cases, no exception outputs. Local fixture differential against v260: original audio/index/context fields and Organizer group identical, apart from the added availability descriptors and registry signature. No database or cache schema changes. Live API, real library, browser and Vite build not tested in this environment.
- Incremental archive verified by CRC, explicit relative-path comparison and independent overlay from the original complete baseline, including the v262 recovery. The dedicated patch-check script is not in the supplied project/context.

## v0.1.260 — Shared release matching

- Reconstructed v247 + v256–v259: 399 Python tests passed, 37 skipped, 163 subtests passed. Candidate: 402 passed, 37 skipped, 163 subtests passed. Root Node suite: 347/347 both. Three new tests cover unique native identity pairing and candidate precedence, lazy cache evidence, and exact candidates preventing summary fallback. Original business assertions retained; two imports updated to the canonical release matcher.
- Differential run: 685 identical-input result checks, zero differences and no exception outputs, including actual search handlers with mocked provider responses, partial and complete evidence, cache conflicts and read counts, native duplicates, purchased subsets and duration boundaries. Production library, live APIs, Vite and browser not tested.
- No frontend, configuration or persistence changes. Incremental ZIP independently checked against reconstructed baseline; apply_rch_patch.py unavailable.

## v0.1.259 — Shared online catalog facts

- Baseline v247 + v256 + v257 + v258: Python 395 passed, 37 skipped, 159 subtests passed. Candidate: 399 passed, 37 skipped, 163 subtests passed. Root Node suite: 347/347 on both. Four added tests cover shared preview and recording evidence, configured matching independence, audio requirements, and one response decode. Existing business assertions retained; direct mapping test calls moved to the decoded-row API.
- Differential run: 377 identical-input cases, zero changed results, including mora audio combinations, Apple/Qobuz preview and match variants, and OTOTOY previews. Production libraries, live APIs, Vite and browser not tested. No frontend, persistence or user provider configuration changes.
- Incremental ZIP verified by CRC, fresh overlay against reconstructed baseline and exact file comparison; Python syntax checked. apply_rch_patch.py unavailable.

## v0.1.258 — Shared local audio facts

- Baseline v247 + v256 + v257: Python 393 passed, 37 skipped, 159 subtests passed. Candidate: 395 passed, 37 skipped, 159 subtests passed. Root Node suite: 347/347 on both. Existing business assertions unchanged.
- Two new tests cover real mixed-specification FLAC files through index and Organizer paths, original tags and ISRC, unchanged audio bytes, and preservation of all-value versus first-value native tag selection. Seven audio fixtures compared across old and new indexers (FLAC, MP3, AAC, ALAC, WAV, Ogg Vorbis, Opus) with a fixed Python hash seed; existing fields equal. Existing local catalog context fields and Organizer scan results equal on the differential fixture (excluding random group ID).
- No schema, frontend or online matching policy changes. Python syntax checked. Live APIs, production library and mounted browser not tested. Incremental ZIP independently checked against reconstructed baseline; apply_rch_patch.py unavailable.

## v0.1.257 — Local source and online provider boundary

- Baseline v247 + v256: Python 390 passed, 37 skipped, 156 subtests passed. Candidate: 393 passed, 37 skipped, 159 subtests passed. Root Node suite: 347/347 on both. Existing business assertions retained; relocated identity tests use the canonical source functions.
- Three additional tests: independent fresh project copies with mora, Qobuz or OTOTOY online code removed while manifests remain; lazy Qobuz settings actions and shared adapter; Organizer scan/preview with an invalid online manifest, then online context after repair. No actual online requests or production library/database were used.
- Python syntax and exact incremental overlay against v247 + v256 verified; obsolete catalog/context.py must be removed. Provider configuration validation policy unchanged. No frontend changes; actual browser, live platform APIs and Vite build not run. apply_rch_patch.py unavailable; independent CRC and overlay verification used.

## v0.1.256 — Catalog panel request decoupling

- Independent baseline v0.1.247. Related Node tests: 130/130; root Node: 347/347; combined Node: 375 passed, 1 existing FLAC import failure. Original business assertions retained. Backend unchanged. Python full suite timed out; Vite missing, browser interaction not verified.
- Incremental ZIP validated by CRC and independent overlay against the uploaded full baseline; dedicated apply_rch_patch.py unavailable.

## v0.1.247 — Remove batch metadata audit

- Python 元数据补全、管理、曲目元数据、关联及缓存、Qobuz 和商品详情专项：89 项通过。
- Node 元数据补全与编辑专项：81 项通过；全量 373 项通过、1 项失败（既有 `frontend/tests/flac-format.test.js` 导入缺失模块，在 v246 复现）。
- 运行时注册表确认审计 Action 已删除，三项补全 Action 可调用；生产代码、测试、契约和 README 无审计引用。Python 与 Vue script 语法通过。
- Python 全量运行 25 秒超时，未取得完整结果；未运行 Vite 构建及浏览器联调。

## v0.1.246 — Persist viewed tag recommendations

- Metadata editor/panel Node suite: 70/70 passed. Covers field/tab switches, both recommendations, unviewed fields, delayed loading, explicit removal/clear, and online replacement of saved or unsaved recommendations. Full Node suite: 375 passed, 1 existing FLAC import-path failure (reproduced on v245). Vue script syntax check passed.
- Python targeted suite: 65/65 passed (`PYTHONPATH=tests python -m unittest test_track_meta test_metadata_batch_fill test_qobuz_metadata -q`). Backend unchanged. Full Python suite and actual browser interaction not run; Vite unavailable.
- Incremental ZIP: 5 modified files, no additions or deletions; independent overlay verification of 347 project files. apply_rch_patch.py unavailable.

## v0.1.245 — Fixed association footer

- Metadata editor/panel Node suite: 69/69 passed; full Node suite: 374 passed, 1 existing FLAC import-path failure (reproduced on v244). Both changed Vue script syntax checks passed.
- Chromium layout fixture using the actual dialog and catalog CSS: 12 cases, 0/1/100 candidates at 320×480, 390×640, 740×600 and 1280×800. Footer and header stay in place; long content scrolls independently, all three action buttons stay visible. This is a rendered structure fixture, not a mounted Vue application. Vite build blocked by missing Vite. Backend unchanged; Python suite not rerun.
- Incremental ZIP: 6 modified files, no additions or deletions; 347 project files byte-identical after independent overlay. apply_rch_patch.py unavailable.

## v0.1.244 — Qobuz search recall

- Qobuz provider, downloader, product details and Metadata Manager: 40 tests passed (`PYTHONPATH=tests python -m unittest test_qobuz_metadata test_qobuz test_catalog_product_details test_metadata_manager -q`). Eight new search regression tests cover track-to-album recall, artist release pagination and summary mapping, catalog pagination and repeated pages, artist-only search, combined queries, supplemental failure, returned track evidence, and same-name artist ambiguity. Python syntax checks passed.
- Live search not tested in this environment (no DNS resolution for www.qobuz.com or configured account); fixtures follow user terminal results and documented release-list structure. Existing account/market, product matching, cache and download paths retained. Full Python discovery stopped after 15 seconds without a final result. Frontend unchanged; Node and browser tests not rerun.
- Incremental ZIP independently checked against reconstructed v243; 6 changed files, no additions or deletions; 347 project files byte-identical after overlay. apply_rch_patch.py unavailable.

## v0.1.243 — Hidden media paths and copy cleanup

- Python targeted suite (file locations, organizer, library, scan, collections, FLAC manager): 89 tests, 87 passed, 2 skipped. Covers hidden directories, AppleDouble generated during copy, direct hidden paths, stale hidden index rows, visible conflicts, empty directory moves, and rollback. Full Python discovery exceeded execution time limit; no complete result.
- Full Node suite: 374 tests, 373 passed, 1 existing FLAC import-path failure (`frontend/tests/flac-format.test.js`). Syntax checks passed for all 24 changed Python/Vue source and test files. Vite build attempted: vite not found; browser validation unavailable.
- Reviewed approved A/B copy changes; retained A10 and existing confirmation behavior. Rewrote both README files; historical CHANGELOG and TEST-REPORT entries retained.
- Incremental ZIP verified by CRC and independent overlay against v242: 28 changed files, no additions or deletions, 347 project files byte-identical.

## v0.1.242 — Association toolbar placement

- Metadata editor/panel Node suite: 68/68 passed; full Node suite: 373 passed, 1 historical FLAC import failure reproduced on v241. Shared UiTabs, raw copy and previous scope tests pass. Changed Vue script syntax passed. Vite build blocked by missing Vite; browser rendering not tested. Backend unchanged; Python tests not rerun.
- Incremental ZIP: 5 modified files, no additions or deletions; all 347 project files verified byte-identical after overlay.

## v0.1.241 — Shared tabs and metadata editor toolbar

- Metadata editor/panel Node suite: 68 passed. Expanded Node discovery: 374 tests, 373 passed, 1 historical FLAC import-path failure also reproduced on v240. Three changed Vue script syntax checks passed. Vite build attempted: vite not found; mounted browser alignment not tested.
- Album editor and Metadata Manager settings share UiTabs, with existing dialog header-actions slot for association, current-page bulk actions and explicit track-field acquisition. Keyboard navigation, pending tokens, lazy track loading and settings busy-state behavior covered. Existing v239 search controls and v240 raw copy/folder notice tests pass.
- Identity lifecycle Python suite: 19 passed. Additional temporary SQLite cross-album merge verified both cached product rows unchanged, target identifier retained, and saved album/track metadata transferred with sources. Backend unchanged; full Python suite not rerun.
- Incremental ZIP coverage checked against reconstructed v240: 7 files (1 new, 6 changed), 347 project files byte-identical after applying, no deletions.

## v0.1.240 — Directory footer, raw copy and editor tabs

- Metadata editor/panel Node suite: 67 passed, including 4 added tests for accessible keyboard tabs with pending edits and lazy track loading, full JSON/JSONP clipboard payloads, local HTTP clipboard fallback and failure feedback, and removal of all folder notice styles. Expanded Node discovery: 373 tests, 372 passed, 1 historical FLAC import-path failure reproduced on v239. Changed Vue script syntax checks passed.
- Shared Catalog preview copies metadata.raw directly, preserves the download action and does not toggle the raw details. No backend changes; Python suite not rerun. Vite build attempted: vite not found; mounted browser layout and actual system clipboard permissions not tested. Top toolbar redesign remains a proposal only.

## v0.1.239 — Association dialog controls

- Metadata editor/panel Node suite: 63 passed. Expanded Node discovery: 368 passed, 1 historical FLAC import-path failure, 369 total. Coverage includes shared keyword, parallel search, cancellation, field-mode isolation, icon header placement and lightweight fill-only buttons. Changed JS and Vue script syntax checks passed.
- Metadata Manager Python targeted tests: 4 passed. Full Python discovery attempted but timed out without a final result; no backend changes. Vite build attempted: vite not found; mounted UI alignment and browser behavior not tested.
- Generic optional dialog header-actions slot and existing extension-owned dialog/Teleport mechanisms used; no changes to matching, provider calls, saved associations or core data paths.

## v0.1.238 — Extension ownership cleanup

- Python full discovery: 419 tests, 382 passed, 37 skipped, no failures. Node expanded discovery: 369 tests, 368 passed, 1 historical FLAC format import-path failure reproduced on v237. Python compileall and changed JS/Vue script syntax checks passed.
- Regression coverage: plain album query/save without association payload, extension-owned staged snapshots and explicit association/unlink, standard merge without product conflict choices or stale product signatures, target association retention, last association-only source cleanup and retention when source tracks remain, physical relocation behavior, shared cache initialization and existing cache reuse, source descriptors and extension-owned batch feedback. v237 matching and partial Apple tests passed in full discovery.
- Isolated copy with entire backend/extensions directory removed: 67 selected standard business tests, 66 passed, 1 skipped (Library, dates, file locations, collections, identity lifecycle, sources/artwork). Core no longer creates metadata_cache; extension opens the existing database and creates the same table when needed.
- Vite build attempted: vite not found. Flask/Werkzeug unavailable; HTTP integration skipped, mounted Vue and live provider interaction unverified. Tests used temporary databases and fixture responses. No database migration or change to user data. The cache Python module moved; remove the old backend/metadata_cache.py when applying the increment.

## v0.1.237 — Remove excessive metadata restrictions

- Python full discovery: 414 tests, 377 passed, 37 skipped. Expanded Node discovery: 369 tests, 368 passed, 1 historical FLAC import-path failure (also reproduced on v236). Regression coverage: same-provider draft replacement, explicit association/unlink with pending fields, scoped stale checks, lossless track merge, album field/identifier choices, cross-root FLAC relocation, partial/empty Apple Song lists and fixed JP cache, strong identity matching with duration differences, empty automatic source policy.
- Vite build attempted: vite not found. No mounted browser or live Apple request tests. Tests used temporary databases/files and fixture responses. No database migration.

## v0.1.236 — Restore metadata saving

- Reproduced the exact mora old-source exception through metadata.save on v235 before removing the transition guard. The same regression now saves the new product and edited album/track fields, retains untouched values and source labels, and permits explicit association replacement. Covers unlinked records, unavailable tracks, stale snapshots and atomic rollback. Python targeted 84/84, full 408 tests: 371 passed, 37 skipped. Node expanded suite: 368 passed, 1 existing FLAC import-path failure, 369 total. Python syntax checks passed.
- Only production file changed: backend/album_meta.py. No frontend changes, no database migration. Flask/Werkzeug unavailable; HTTP integration skipped. No actual remote fetch or mounted application test.

## v0.1.235 — Association ownership boundary

- Expanded Node discovery: 368 passed, 1 historical FLAC import failure, 369 total. Python full discovery: 370 passed, 37 skipped, 407 total. Python association tests: 6 passed; editor/panel fixture tests: 63 passed. Python compileall and changed JS/Vue script syntax passed.
- Covers plugin-only atomic metadata/association commit, stale snapshot and old-source rejection, invalid track rollback, saved-only unavailable albums, reused association panel, disabled-plugin manual edit, and post-panel-close draft submission. Core standard PUT rejects raw link parameters; dedicated identifier routes and redundant dialog removed.
- Production build attempted: vite not found. Flask HTTP and mounted Vue tests unavailable in this environment. No database migration or supplied database changes.

## v0.1.234 — Metadata evidence and extension startup isolation

- Expanded Node discovery (`node --test tests/*.mjs frontend/tests/*.test.js`): 367 passed, 1 failed, 368 total. The sole failure is the existing `frontend/tests/flac-format.test.js` import of the removed v225 path, reproduced on v232/v233. Python full discovery: 406 tests, 368 passed, 38 skipped, no failures.
- Tests cover unlink/merge/rebind and direct replacement conflicts, unavailable track evidence, atomic rollback and stale identifier snapshots, staged unlink/cancel/undo, mixed product drafts, preserved draft evidence after explicit association, lightweight source labels, corrupted global settings without overwrite, rejected and malformed frontend declarations.
- Production build attempted: vite not found. Flask/Werkzeug unavailable; HTTP integration and mounted Vue interaction unverified. Node module-rejection isolation does not establish isolation for build errors or the offline shell with inlined modules. No schema migration or modification of the supplied database.

## v0.1.233 — Extension isolation

- Node full suite: 334/334 passed. Python full discovery: 403 tests, 365 passed, 38 skipped, no failures. Identity lifecycle targeted: 9/9 passed. Tests cover isolated factory failure, dispatch denial and retry, explicit stale association rejection, unavailable old album, one-sided evidence conflict, clearing both identifiers while retaining field values and source labels, lyrics session lifecycle, private mounts and source-name fallback. Existing audit and matching tests passed.
- Python compileall and changed JS/Vue script syntax passed. Production build attempted: vite not found. Flask/Werkzeug unavailable, including 34 skipped API tests; full HTTP startup, browser rendering and interaction remain unverified. The Node component script fixtures do not mount Vue.
- Explicit unlink removes only the confirmed product evidence; unchanged metadata, source labels and favorites are covered by SQLite fixture snapshots. Two unlinked sides are treated consistently with existing file relocation, while mismatched or one-sided identifiers retain conflict checks. No schema migration, provider policy, audio tag or user database changes. Individual plugin startup failure isolation does not silently repair invalid shared extension configuration.

## v0.1.232 — Batch audit refinement

- Node full suite: 331/331 passed (batch UI targeted: 13/13); Python audit suite: 4/4 passed. Restored per-album and per-item expansion, retained shared controls and every evidence field.
- Chromium static layout fixture using project CSS: light/dark at 1366, 900, 800, 390 and 320 px; no horizontal overflow in tested containers, equal metric columns and aligned evidence values, native summary toggle passed. Static fixture only, not a mounted Vue application.
- Production build attempted: vite not found. Full application and Python full suite not run. Audit backend and batch page unchanged.

## v0.1.231 — Batch audit layout

- Node full suite: 331/331 passed, including new shared-control, expansion, stable detail columns and filter tests. Python audit suite: 4/4 passed. Changed Vue script syntax passed.
- Chromium static layout fixture using actual project theme and revised scoped CSS (not a mounted Vue application): light/dark at 1366, 900, 800, 390 and 320 px; no horizontal overflow in tested containers; desktop header and data column widths equal. Inspected desktop dark and mobile light screenshots.
- Vite production build attempted: vite not found; npm registry DNS unavailable. Real Vue/browser integration and Python full discovery not run. Audit backend, Dispatch, batch page and previous search-matching implementation unchanged.

## v0.1.230 — Read-only batch catalog audit

- Python targeted: 120/120 passed, including four new audit tests, batch fill, Catalog product matching, Metadata Manager, mora Catalog, Qobuz metadata, Track Metadata, Provider Registry and Organizer. Covers independent pairing without ISRC, native mora ISRC tags, platform-only ISRC comparison, GTIN normalization, mixed Qobuz track specs, AAC/FLAC differences, OTOTOY single-disc inference, count/position coverage, date-only differences, missing/invalid evidence and account-scoped cache isolation. Tests assert no network calls and identical database rows before/after audit.
- Node full suite: 330/330 passed. Tests cover adjacent entry, selected/all scope, date excluded from main differences, filtering, and disposal. Python compileall and both changed Vue script syntax checks passed. Vite build attempted: vite not found; browser visual/HTTP integration and Python full discovery not run.
- Actual service replay against a temporary copy of the supplied SQLite: 222 albums / 1745 tracks; 152 cached albums / 1250 tracks; 46 albums with main evidence differences. Audio 129 same / 22 different / 1 partial; UPC 111 same / 19 different / 22 insufficient; ISRC 145 same / 2 different / 1 partial / 4 insufficient; track structure 145 same / 7 different; album date 104 same / 48 different. All 14 ISRC disagreements from JELEE BAG and マリーゴールド reproduced. 3.79 seconds for local service replay including fixture initialization, not a browser benchmark. Original DB SHA-256 unchanged; temporary DB table snapshots unchanged during audit; remote calls blocked. The uploaded DB lacks the user's active account settings, so replay uses the existing accountless Qobuz cache policy.

## v0.1.229 — Apple/Qobuz staged search matching

- Python targeted: 120/120 passed (nine product-details/matching tests, including three new cases; Apple/Qobuz transport and cache, Metadata Manager, Organizer, Track Metadata, mora Catalog, batch fill and Provider Registry). Tests exercise summary-only and reference-only candidates, mixed Qobuz maxima, partial ISRC/format conflicts, complete-response conflicts, real SQLite cache validation and scope isolation, UPC tie-breaking, no detail requests, and unchanged preview/native matching.
- Node full suite: 329/329 passed. Added preview reconciliation test covering conflict removal from the search card while another tab is active, no promotion of unmarked candidates, and no automatic association. Python compileall and changed Vue script/Node syntax passed. Vite build attempted: vite not found. Full Python discovery, live network and browser visual/HTTP integration not run.
- No schema, Provider manifest, raw cache format, external API, UI wording or dependency changes. Cache lookup reads existing matching product only and does not add cache-only fields to search cards.

## v0.1.228 — Apple/Qobuz product details and native Qobuz lookup

- Python targeted regression: 124/124 passed, including six new product details/matching tests (first track position, audio traits, optional fields, preserved UPC, kHz conversion, ISRC conflicts, native partial albums, ambiguous candidates and no extra network calls). Metadata Manager Qobuz identity context tested in association mode; prior mora matching tests passed. Node full suite: 328/328 passed, including direct Qobuz preview on tab entry, saved/pending precedence, no search or automatic association, cancellation and optional summary fields. Python compileall and modified JS/Vue script syntax passed.
- Actual read-only replay of uploaded SQLite: 150 linked Apple cached products expose UPC, first ISRC and audio traits; 101 qualify as Best Guess. 132 linked Qobuz cached products expose UPC, first ISRC and maximum specs; 19 qualify as Exact Match, 60 as Best Guess. 21 local albums (178 tracks) have unanimous native Qobuz IDs, one not linked. These are selected cached products, not live search precision estimates. No source tags, user database, schema or Provider manifests changed.
- Vite build attempted: vite not found. Full Python suite, live Apple/Qobuz network requests and browser rendering not run this round. No extra routes or dependencies.

## v0.1.227 — mora native matching and catalog display regression

- Python targeted: 76/76 passed (mora catalog 11, Track Metadata 30, Metadata Manager 4, Organizer 24, mora extension 7). Tests include title/distPartNo changes, missing and duplicate material IDs, ambiguous products, packageId fallback and preservation of unknown track count. Python compilation and modified Vue script/JS syntax passed.
- Node full suite: 327/327 passed, including static checks of both title rows and the theme green Exact Match style. Production build attempted: vite not found. Full Python suite, browser rendering, and live mora search not run this round.
- Read-only replay of uploaded SQLite: 165 mora cache products / 1553 remote tracks; 111 of 120 linked cached native mora albums match under the actual revised algorithm; 112 unique matches across 181 native albums with available cache evidence. No user DB or tags modified. No new provider rule, schema or HTTP request.

## v0.1.226 — mora catalog format and matching

- Python discovery (two disjoint slices): 385 collected, 348 passed, 37 skipped, zero failures. The 9 new mora catalog tests and 1 new Organizer test exercise three captured product variants, one-request search, canonical URL aggregation, unknown format, native materialNo/distPartNo matching, incomplete/ambiguous evidence, cache preview and no automatic association. Streaming regression separately: 7/7 passed. After normalizing the displayed AAC bitrate to the project bit/s convention, the nine dedicated Python tests passed again.
- Node full suite after final changes: 326/326 passed. Python compileall and changed JS/Vue script syntax checks passed. Production build attempted: vite not found. Flask is unavailable; HTTP integration tests are skipped, no live mora request or browser visual acceptance performed.
- Existing v224 Online Lyrics, v225 FLAC Manager and Release Type code are byte-identical to the input baseline. The installed mora provider manifest retains user settings; update only its remoteTrack.id rule to the registered native identity Handler. No DB migration or new request endpoint.

## v0.1.225 — FLAC Manager extension

- Python full discovery: 375 collected, 338 passed, 37 skipped, no failures. FLAC Manager targeted: 19 collected, 18 passed, one skipped; actual FFmpeg FLAC fixtures exercise seven dispatch actions, byte-preserving picture transport, read-only preview, explicit save, frame/hash preservation, stale preview rejection, disable/re-enable and independent mora access. Flask/Werkzeug unavailable, HTTP auth/413/target-mismatch/legacy-route-removal tests supplied but skipped.
- Node full suite: 326/326 passed. Covers registered action visibility, full page host, offline boundaries, Base64/Blob byte roundtrip and safe MIME handling, and previous regressions. Python compileall and 27 changed JS/MJS/Vue script syntax checks passed. Vite build attempted: vite not found; browser visual/HTTP integration not tested.
- Service/writer business implementation unchanged apart from imports and moving the common track snapshot. No DB migration, new dependency or plugin-specific HTTP route. Apply the incremental patch and remove the 13 relocated files.

## v0.1.224 — Online Lyrics extension

- Python discovery: 374 collected, 337 passed, 37 skipped, no failures. Direct ExtensionState tests exercise search, preview, save, local bilingual LRC/offset after disable, persisted disabled state and re-enable; original provider conversion, transport and file conflict tests remain. Flask unavailable; HTTP dispatch status and authentication tests are supplied but skipped. Temporary Flask installation attempted; package index had no matching distribution.
- Node discovery: 324/324 passed. Lyrics toolbar contributions, result isolation on track changes/unmount, search/preview/update/save, 409 refresh and cancellation exercised with controlled request adapters. Python compile and changed JS/SFC script syntax checks passed.
- Vite production build attempted (`vite: not found`); browser visual and live NetEase requests not tested. Original provider algorithm identical except relative imports; local lyrics Core, FLAC Manager, Release Type and Catalog metadata behavior unchanged. No database changes. Remove the two relocated source files when applying the incremental patch.

## v0.1.223 — Catalog contracts and editor isolation

- Full Python discovery: 373 collected, 336 passed, 37 skipped, no failures/import errors. The retired migration tests no longer import an absent module; the active association persistence/relocation regression remains. Added coverage for obsolete file-cache isolation, per-service lazy adapter registration and concurrent initialization, typed FieldResult and unchanged wire JSON. Flask HTTP integration remains skipped in the environment.
- Node full suite: 352/352 passed. Catalog session isolation, wrong-scope edit rejection, committed association after cancelled ISRC confirmation, earlier field/recommendation/clear/ISRC flows, Qobuz settings adapters, grouping and offline feature removal are covered. Existing mock fixtures now explicitly use the current wire and editor-operation contracts; no legacy acceptance path added to production.
- Vite production build attempted (`vite: not found`); full browser and live network integration not performed. No DB schema, runtime data/configuration, external API names or Provider manifest format changes. The root contracts directory is included by the source packager. Remove the retired `tests/test_metadata_cache_migration.py` when applying the incremental patch.

## v0.1.222 — Catalog / metadata / Qobuz boundary cleanup

- Full Python discovery: 370 collected, 332 passed, 37 skipped, 1 import error (`tests/test_metadata_cache_migration.py` imports the absent `migrate_metadata_cache.py`; reproduced unchanged on v0.1.221). No other failures. Flask missing, so HTTP integration tests including the new atomic link-save test were skipped; installing Flask into a temporary target failed because the package index returned no matching distribution.
- Node full suite: 350/350 passed. Shared Qobuz settings tests exercise the actual two caller request adapters. Existing artist release grouping and tag recommendation adoption tests remain in the suites.
- Actual isolated process: remove the Downloader implementation directory from a temporary backend copy; Metadata Manager and Organizer construct and share Qobuz configuration, mocked catalog search and registered identity parsing run. Existing tests also exercise shared cache, settings, downloader disable/enable, historical evidence, publishing, and custom Provider storage keys. Core storage tests exercise invalid manifest, opaque identifiers, rollback and explicit registry with an in-memory DB (no PRAGMA discovery). Old role manifest rejection does not write back or replace the live registry.
- Vite build attempted, unavailable (`vite: not found`); no full browser/HTTP deployment test. No schema or runtime data file changes. Four relocated source paths must be removed when applying the incremental patch.

# 0.1.0 test report

Delivery type: source distribution. npm/PyPI access unavailable in build environment; no generated node_modules, frontend/dist, lockfile, or virtualenv. setup.sh generates them on the target host.

- Python core: 7 tests passed using actual synthetic stereo FLAC 24-bit/96 kHz and Mutagen/Pillow/SQLite. Includes original SHA-256 unchanged on incremental and forced scan, ordered repeated FLAC tags, artwork, Unicode search, SQL LIKE escaping, filesystem boundaries, offline restore, playlist CRUD/reorder and same-file two-line LRC matching.
- Flask HTTP API test: supplied but skipped (Flask not installed); checks login, cookie, auth on Range, exact original bytes, CSRF header, playlist persistence, logout and bearer auth. Run after setup with ffmpeg installed.
- JS module and SFC script syntax checks, and Vue 3.5.13 template compile checks: performed locally (see delivery summary). Not equivalent to actual Vite build, router/Pinia integration or browser playback validation.
- Production Vite build and full frontend/backend E2E: blocked by package installation network restrictions. No physical iOS Safari, macOS Chrome, or DAC verification.

## v0.1.1 认证补丁测试

- AuthStore 三项测试通过：首次随机密码、持久化、不重复打印、0600 权限、无明文密码、修改密码与会话 revision 轮换、异常输入。
- 原音乐库与歌词七项测试全部通过。
- Flask API 两项测试已新增/更新（登录、强制改密、Bearer 隔离、旧会话失效、Range、CSRF），因当前环境未安装 Flask 跳过。
- Python 3.10 语法、修改后的 Vue script JavaScript 语法、Shell 语法通过。未完成 Vite 构建、Vue 模板编译或浏览器实际登录联调。

## v0.1.8

- 28 项 Python 核心测试通过，6 项 Flask API 测试因缺 Flask 跳过。FFmpeg 7.1.5 实际生成 24/96、192 kHz FLAC；验证所有音质档位、规格上限、AAC-LC、输出大小、缓存复用、重启后复用、保护/回收、重复请求及源文件替换失效，SHA-256 原文件不变。
- Node 测试：原有计数 4 个场景、音质/随机队列 2 项、模拟 Audio/API 的实际 store 3 项（切音质保留位置和暂停、旧异步请求、下一首预缓存及失败不回退）通过。
- 24 个 Vue 模板编译、JS/Python 语法检查；Chromium 使用实际 TrackTable 组件脚本、模板、CSS，模拟数据和子组件，在 320、390、530、760、1120 px 双主题下验证无横向溢出、图标同行、长标题截断、浮层外部关闭。
- 未完成 Flask HTTP Range 集成测试、Vite 正式构建及实际 macOS/iOS Safari 播放联调。

## v0.1.9

- 37 Python 核心测试通过（含 9 个新增歌词测试）；7 个 Flask HTTP API 测试因无 Flask 跳过。用实际提取的原 Swift parseLyric、DateFormatter 辅助函数和 download 转换语句在 Linux Swift 上对合成日中双行 fixture 执行，输出与 Python 测试期望逐字节相同。覆盖冒号毫秒、三位及更多小数截断、空行、重复时间戳、多时间戳首项、原/译排序、原始 API 参数、远端头标记、本地文件名、覆盖冲突、符号链接、更新检测、原文件哈希及匹配优先级。不是对全部真实网易云返回的字节级保证。
- 9 个既有 Node 场景通过；Vue script setup 的 JS 语法检查通过。未完成 Vite 构建、Vue 模板编译、Safari/Chrome UI 联调或真实网易云 API 请求验证。

## v0.1.57

- Python: 104 tests, 88 passed and 16 skipped (Flask unavailable). Artist tests cover literal separators, protected boundaries, original multi-value tags, alias deduplication, ID stability, indexed pagination, rule rebuild without audio reads, and FLAC Manager index refresh after explicit saves.
- Artist avatar upload, original download at the service layer, reference cleanup, fallback, pinned-first ordering and restart persistence pass. The old-schema reset was executed on an isolated v0.1.56 database; tracks, favorites and playlists remained intact, and the new identity tables rebuilt successfully.
- Node: 76 tests passed. Python compileall and changed Vue script syntax checks passed. Flask HTTP integration, Vue template compilation, production Vite build and actual browser interaction remain unverified because PyPI/npm dependencies could not be installed (DNS/network restrictions).

## v0.1.58

- Python: 106 tests, 88 passed, 18 skipped because Flask-dependent tests cannot run in this environment. Added HTTP coverage for extension discovery, authentication, initial password restriction, selected track response, missing tracks, read-only behavior, logout and unregistering the Demo.
- Node: 81 passed, including five extension tests covering registry intersection, mount dispatch, session cleanup, stale imports/requests, errors and retry, and selected-row context without playback changes. The new UI tests exercise actual scripts with controlled Vue lifecycle and network adapters.
- Python compileall and changed JavaScript/Vue script syntax checks passed. Production build attempted; Vite is unavailable. Vue template compilation, real browser interaction and Flask HTTP integration remain unverified.

## v0.1.59

- Python: 113 tests, 94 passed and 19 skipped. Six new integrity service tests use actual FLAC 1.5.0/FFmpeg audio fixtures and SQLite library data. A 130-file scan launches exactly 3 FLAC processes; mixed batches identify PCM MD5 mismatch, unset MD5, damaged frames, truncated metadata, missing files and non-FLAC skips, including duplicate basenames and Unicode names. Source bytes are unchanged. Recursive folder/whole-album scope, mora, unavailable CLI, changed files, cancellation, single active scan and report pagination are covered.
- Node: 85 tests passed, including registry intersections, album/folder selected-context dispatch, stale report requests, paging, cancellation and late-start cleanup. Previous Demo and Artist Identity tests remain green.
- Python/JavaScript and changed Vue script syntax checked. Flask HTTP integration (including new scan API test), Vue template compilation, Vite build and real browser UI remain unverified because dependencies are unavailable in this environment. No production library throughput benchmark was performed.

## v0.1.60

- Python: 116 tests, 97 passed and 19 skipped. FLAC 1.5.0/FFmpeg fixtures retain coverage of 130 files in three processes, corrupt frames, MD5 mismatch, unset MD5 and unchanged source bytes. New tests exercise fragmented progress output, clean-exit fallback, mixed failed/unknown results and cancellation after a result has been published while the child process is still alive.
- Node: 86 tests passed, including compact pagination, page bounds and stale-request handling.
- Changed Python and Vue script syntax checks pass. Vite build attempted but Vite is unavailable; actual browser UI, Flask integration, the user's FLAC file and macOS audio output behavior have not been tested.

## v0.1.61

- Python: 117 tests, 98 passed, 19 skipped. The new terminal-output regression test exercises fragmented FLAC progress, backspaces, ANSI control sequences, unset MD5 warnings and corrupt-frame errors. Real FLAC fixtures retain 130-file/3-process coverage and cancellation/pagination tests.
- Node: 86 tests passed. Changed Python syntax checked; the progress panel is template/CSS-only. Vite build attempted but Vite is unavailable; Vue template compilation, actual browser rendering, macOS audio behavior and Flask integration remain unverified. Artist and player logic are unchanged.

## v0.1.62

- Node: 108 tests passed across `tests/*.mjs` and `frontend/tests/*.test.js`. Output probe tests cover playback/loading guards, focus, manual refresh deferral, pause, cached results across tracks/views, device invalidation, in-flight deduplication, late results, disposal and unsupported Web Audio. The actual player-store test checks preparation, media play startup and pause without modifying the media pipeline.
- Python: 117 tests, 98 passed, 19 skipped (Flask unavailable). No backend changes. JS and changed Vue script syntax checks passed; Vite build attempted but Vite is unavailable. Actual macOS/browser playback and physical output-device behavior still require on-device verification.

## v0.1.63

- Node: 108 tests passed. The integrity dialog script and template are unchanged; only its scoped styles and dialog-class-specific layout rules changed.
- Chromium layout fixture using the shared dialog markup and actual theme/component styles: 14 cases (seven viewport sizes in light and dark themes) passed. The outer dialog has no overflow, the footer remains visible, the results scroll independently on normal viewports, and compact viewports have a single inner content scroll area. Computed progress height is 13.5px and percentage size is 24px.
- Vite build attempted but Vite is unavailable; this is a static markup/CSS browser test, not a compiled Vue application or macOS Safari test. Backend files are unchanged.

## v0.1.64

- Node: 108 tests passed. Only integrity dialog styles changed; script, template and backend remain unchanged.
- Chromium static layout fixture using shared dialog markup and actual CSS: 84 state/layout checks (idle, preparing, empty report, one result, 50 results and restart, at seven viewport sizes in both themes) passed. Long reports retain a single scroll area and visible footer (14 additional layout checks). Compact dialogs shrink to their content.
- Vite build attempted but Vite is unavailable; compiled Vue and target macOS browser remain unverified.

## v0.1.65

- Python: 99 passed, 20 skipped (including Flask HTTP integration); Node: 111 passed across root and frontend tests.
- Artist artwork: actual SQLite membership and preview lookup, default and unrelated covers excluded, deterministic multi-artist selection, missing preview fallback, deletion. Frontend extracted view handlers: local toggle, track change reset, aborted/stale requests, lyrics/offline/error handling.
- Chromium static report layout fixture with updated actual CSS: 84 state/viewport/theme combinations passed, no outer scroll or clipped footer. Python and modified Vue script syntax checks passed.
- Vite build attempted; Vite not installed. Full Vue template build, HTTP integration and actual Mac playback UI not verified.

## v0.1.66

- Python: 126 tests, 105 passed, 21 skipped (including Flask HTTP integration). New mora tests exercise exact A/B templates, arbitrary extra/missing/duplicate/case-changed tags, strict full block order, padding boundary and all allowed bases, non-mora skip, independent scans, pagination, cancellation and no subprocess. Metadata-only reading skips image payloads and preserves existing editing reader hash semantics. Integrity regression verifies mora tag violations are handled by the separate mora scanner.
- Node: 112 tests passed across `tests/*.mjs` and `frontend/tests/*.test.js`. Separate action registrations, shared report lifecycle and validation display covered.
- Reconstructed ordered tags, block headers, Padding lengths and STREAMINFO sample counts from all 213 supplied Aimer metaflac records passed the actual mora validator (179 A, 34 B; 26 directories). This is metadata-log verification; original audio files were not supplied. The error log contains one AppleDouble `._` sidecar, not a FLAC.
- Chromium static layout fixture with the shared report CSS: 84 state/viewport/theme combinations passed. Vite build attempted; Vite is not installed. Compiled Vue UI and Flask HTTP integration remain unverified.

## v0.1.67 — Scan report search

- Python: 129 tests, 108 passed and 21 skipped. Shared report search tested across more than one page, Unicode normalization, filename matching, literal wildcard characters, status filters, new results and unchanged global counts. HTTP search assertions added for both extensions; Flask is unavailable, so HTTP integration tests are skipped.
- Node: 114 tests passed. Both endpoints tested through the shared report script with controlled lifecycle/network adapters: page reset, search preserved on polling and paging, stale request rejection, filter combination and clearing the query.
- Chromium: 98 static layout state/viewport/theme combinations passed with the shared report CSS and search field. Python and extracted Vue script syntax checks passed. Vite is unavailable; compiled Vue UI and macOS browser interaction remain unverified.

## v0.1.68 — Extension pages

- Node: 120 tests passed across root and frontend test suites. Six added tests cover page registration and context declarations, action navigation without a dialog, direct page loading and stale imports, unavailable/offline page handling, context-free root and immediate-directory retrieval including offline roots and per-root errors, and shared desktop/mobile navigation. Existing topbar test updated for computed navigation and extension titles; existing Dialog, scan and track menu tests retained.
- Python: 129 tests, 108 passed, 21 skipped (Flask unavailable). Backend unchanged. Nine modified/new JavaScript or extracted SFC scripts passed Node syntax checks.
- Vite build attempted; Vite not installed. Full Vue template compilation, browser navigation and actual Mac UI interaction remain unverified.

## v0.1.69 — Extension management

- Python: 134 tests, 112 passed, 22 skipped (Flask unavailable). State tests cover persistence, all disabled, startup selection, re-enable before and after restart, invalid inputs, corrupted configuration and failed atomic save. Actual registry tested with isolated Flask adapters: disabled factories skipped and management retained. HTTP integration test added for authentication, restart registration and direct routes; not executed without Flask.
- Node: 124 tests passed. New tests cover immediate mount filtering, active dialog/page teardown, stale imports and session requests, failed updates, all four status labels, and re-enable with/without a registered backend. Existing page and cross-page scan search tests retained.
- Chromium: 36 static layout cases passed (dark/light, nine viewport widths, normal/narrow panels); Python and eight changed JS/SFC scripts pass syntax checks. Vite build attempted; Vite unavailable. Compiled Vue UI, actual Flask HTTP requests and Mac browser interaction remain unverified.

## v0.1.70 — Unified extension dispatch and live lifecycle

- Python: 138 tests, 116 passed, 22 skipped. Registry tests cover explicit action lookup, invalid parameters, immediate enable/disable, startup factory filtering, atomic configuration failure, factory failure, in-flight request draining without blocking other plugin actions, concurrent re-enable, worker cancellation and invalidation of the old scan ID. Integrity lifecycle test uses a controlled real subprocess with one streamed completed result and stderr EOF before exit; disabling reaps the subprocess and joins its worker while preserving the completed result in the old Scan object. Existing real FLAC scan, mora, pagination and search tests pass.
- Node: 125 tests passed. Both scan UIs use the dispatch wrapper while retaining 900 ms polling, pagination/search, cancellation and stale-response protection. Demo dialog/pages, immediate availability, management errors and session invalidation pass. Nine changed/new JavaScript or extracted Vue script syntax checks and Python compile checks pass. Existing scan report templates/styles and page/route/navigation components are unchanged.
- New Flask integration tests assert authorization/CSRF, dispatch envelope, 404 for disabled/unknown actions and obsolete routes, scan report/search and immediate enable on a freshly started disabled plugin. Flask installation could not obtain the dependency; these HTTP tests remain skipped. Vite build attempted, Vite unavailable. Actual Mac browser interaction remains unverified.

## v0.1.71

- Python: 146 tests, 123 passed and 23 skipped (including Flask HTTP integration unavailable in this environment). Node: 127/127 passed. Modified Python, JS and Vue script syntax checks passed.
- Apple fixtures exercise artist search, public fallback, token discovery/cache, artist/album/CDN URL lookup, strict source identity/host validation, preview binding, verified PNG fallback, original-byte publication, failed download preserving existing avatar, and disabled-service rejection. A real valid uncompressed PNG above 32 MiB passed Artist Artwork storage byte-for-byte while the album artwork default still rejected it. New Flask dispatch/download/disable test is included but skipped.
- Dialog script tests verify initial search, URL bypass, stale response cancellation, explicit loaded-preview confirmation, duplicate-submit protection, artist context and disabled menu filtering. 24 static Chromium layout cases (two themes, six viewports, search and direct modes) passed using actual styles and representative markup; not a live Vue render.
- Real Apple Music requests could not be verified: DNS resolution of music.apple.com failed in the test environment. Vite build blocked by missing vite; real Flask HTTP, Apple token/CDN response and Mac browser interaction remain unverified.

## v0.1.72 — Apple artwork dialog layout

- Node: 128/128 passed, including the original Apple search/URL/preview/apply logic and the new footer registration/template check. Three changed JS/SFC scripts passed syntax checks. Python: 146 tests, 123 passed and 23 skipped. Backend unchanged.
- Chromium: 120 static layout cases passed (two themes, six viewport sizes, ten states). Checked compact loading/empty/error states, real image aspect ratios (square/portrait/landscape), rounded image edges without a colored plate, aligned buttons and no horizontal overflow. Static fixtures use actual CSS and representative markup, not a live Vue render.
- Vite build attempted; missing vite. Real Vue mounting, Flask HTTP and Mac browser interactions remain unverified.

## v0.1.73 — Apple preview loading

- Node: 129/129 passed; Apple dialog script unchanged and syntax checked. Python: 146 tests, 123 passed, 23 skipped. No backend changes.
- Chromium: 144 static layout cases passed (two themes, six viewport sizes, twelve states), including centered preview metadata/image loading, direct URL loading, reduced motion, transparent background, previous compact empty state, image aspect ratio/rounding and footer alignment. Representative static markup, not a live Vue render.
- Vite build attempted; missing vite. Actual Vue/browser interaction on Mac remains unverified.

## v0.1.74 — Qobuz Downloader

- Python: 153 tests, 129 passed, 24 skipped. Node: 133/133 passed. New tests cover credential discovery fixtures, two-stage task persistence, local HTTP Range resume and invalid ranges, actual FLAC tagging with source bytes and audio frames preserved, library destination conflicts, cleanup choice, and page request/queue lifecycle.
- Chromium: 40 static layout cases passed (two themes, five viewport sizes, four representative page/dialog states). Not a live Vue render.
- Qobuz DNS resolution unavailable; no live credentials, catalog, signed media or real provider download verified. Flask HTTP tests skipped; Vite build attempted but vite unavailable. Actual Mac browser and Qobuz interaction remain unverified.

## v0.1.75

- Python: 157 tests, 133 passed, 24 skipped. Qobuz targeted tests: 10 passed, including actual local HTTP proxy CONNECT, explicit proxy precedence, environment fallback/NO_PROXY, validation, persistent settings and unsaved discovery/test configuration, sanitized non-retrying InvalidSchema errors, original HTTP Range and FLAC workflow tests.
- Node: 135 passed, including simulated timers for all active and idle states, action restart, single timer and unmount cancellation, and proxy settings propagation.
- PySocks installation unavailable in this environment; missing dependency path tested with simulated InvalidSchema. Real SOCKS handshake, external Qobuz, Flask and Vite integration not verified. Public media DNS validation retained.

## v0.1.76

- Python: 134 passed, 24 skipped; Node: 135 passed. Python syntax checks passed.
- Fresh-process import blocking for requests and socks: plugin initialization, configuration, library/task reads, disable/enable and Demo dispatch operate without attempted network imports. Network actions report an actionable non-retryable dependency error. The Qobuz test suite with both packages blocked passed 7 tests, with 4 actual network-client tests skipped; local two-stage FLAC publication and cleanup tests remain available.
- Normal dependency environment: existing HTTP proxy CONNECT, Range transfer, configuration precedence and active-only polling tests passed. Flask HTTP startup/integration remains untested (Flask unavailable); PySocks and live Qobuz access remain unavailable.

## v0.1.77 Qobuz stepper workspace

- Python full suite: 158 tests, 134 passed and 24 skipped (including Flask integration). Qobuz targeted suite: 11 passed. Real FLAC metadata preview equals the ordered tags actually written; vendor, padding, artwork dimensions, source preservation, naming, cleanup, and selection validation covered.
- Node full suite: 136 passed; Qobuz targeted: 7 passed. Covers 100-track stable IDs/order, stage transitions, active-only polling, lazy folder and per-track metadata requests, inline publication, optional network settings.
- Changed SFC script syntax checks passed. Chromium static HTML/CSS fixtures using current themes and component styles: 70 cases across five viewport sizes, including 100 tracks, metadata popover, directory expansion, and footer outside the scroll area. Fixtures are not mounted Vue components.
- Vite build, actual Vue/Flask integration, and live Qobuz network verification were not performed in this environment.

## v0.1.78

- Python 134 passed, 24 skipped; Node 139/139 passed. Picker script tests exercise lazy navigation, encoded Unicode paths, root selection, offline roots, empty folders, failure handling, cancellation, stale request rejection and unmount. Qobuz tests verify the selected destination and preserved on-demand metadata, queue and polling behavior.
- Chromium static fixtures with project theme/component CSS: 50 cases across dark/light themes, 320–1280 px widths, roots, 100 folders, empty/loading/error states. Checked dialog and footer fit, list bounds, transparent rows and absence of individual row borders. Screenshots use sample data and a static shell.
- Flask integration and Vite build/live Vue browser integration were not run because Flask and frontend dependencies are unavailable.

## v0.1.79 — Navigable Qobuz workspace

- Python full suite: 158 tests, 134 passed, 24 skipped. Node full suite: 142/142 passed; 13 focused Qobuz and picker tests passed. Step navigation uses local view state, retains actual backend stage and completed download rows during writing, and does not submit task operations. Per-task publication drafts are restored on remount; offline selections are preserved and cannot be published. Absolute root and nested paths, lazy metadata and active-only polling covered.
- Chromium: 96 static full-page layout cases passed using project theme and component CSS, including 320–1280px widths, 100-track lists, narrow path wrapping, reached-step controls and write layout without the lookup bar or duplicate destination preview. Static fixtures use representative data, not a running Vue app.
- Vite/Vue live mounting, Flask integration (dependency unavailable), and external Qobuz requests were not verified. No backend changes or dependency changes.

## v0.1.80 — Qobuz task history and toolbar

- Python full suite: 158 tests, 134 passed, 24 skipped. Node full suite: 144 passed, including 11 Qobuz tests. Initial focus excludes completed jobs; explicit history selection remains available. New tasks remain selected while background jobs finish; completed and unfinished lists are mutually exclusive, independently collapsed, and empty groups are hidden. Existing step navigation, drafts, picker, and active-only polling tests pass.
- Chromium: 30 static layout cases passed across dark/light themes, 320–1280 px widths, and new/write/completed stages; the action row stays above the full-width stepper without overflow or overlapping step controls. These are static HTML/CSS fixtures, not mounted Vue components.
- Flask integration and formal Vite build/live Vue browser tests remain unverified due to missing dependencies. No backend or data changes.

## v0.1.81 — Compact Qobuz page heading

- Python full suite: 158 tests, 134 passed, 24 skipped. Node full suite: 145/145 passed. The page host provides a title action target; Qobuz uses it without a separate toolbar. Step navigation, task history, polling and draft tests continue to pass.
- Chromium: 32 static layout checks passed using project CSS, covering dark/light themes, 320–1280 px widths, new/write/completed states and an empty title-action target. The controls stay inside the title row and the stepper starts the workspace panel. Static fixtures use sample content, not mounted Vue components.
- Flask integration and formal Vite/Vue browser integration remain unverified because dependencies are unavailable. No backend, dependency or data changes.

## v0.1.82 — Directory failure presentation

- Python full suite: 158 tests, 134 passed, 24 skipped. Node full suite: 146/146 passed. A component-script harness exercised the shared loader with simulated failures, retry from each pane, one request per directory, retained existing rows on failed refresh, and isolation from unrelated paths.
- Chromium: 50 static layout cases passed across dark/light themes and 320–1280px widths, covering offline roots, nested directory failure, long diagnostics, retained rows, and normal rows. Screenshots are static fixtures using project CSS, not mounted Vue components.
- Flask integration and Vite/Vue live browser integration remain unverified because dependencies are unavailable. No backend, database, polling, or dependency changes.

## v0.1.85 — SSE scan state

- Base: v0.1.82, 201 files verified against cumulative delivered ZIPs. v0.1.83/v0.1.84 are not required. No changes to source indexing, schemas, UI templates, plugins, or dependencies.
- Python: 162 tests, 137 passed and 25 skipped. New event tests cover atomic snapshot/cursor, capacity, coalescing 5,000 updates, wakeup/close, duplicate scan rejection, refresh while running, completion and scan failure.
- Node: 148/148. New session tests cover snapshot recovery, completion refresh, reconnect, stale callbacks, no scan polling, disposal, Offline isolation, and avoiding stale POST response overwrites.
- Flask/Waitress unavailable; dependency installation failed. The added Flask route integration test (authentication, connection cap, Range, completion, credential invalidation) is included but skipped. Real Chromium fixture connection to loopback was blocked by ERR_BLOCKED_BY_ADMINISTRATOR. Production HTTP streaming, browser/Vue build, actual Waitress disconnect timing and playback throughput are not verified here.

## v0.1.86 — Scoped incremental scan

- Base: v0.1.85 (203 files, 1,350,087 bytes), checked against the original ZIP and delivered patch chain. Existing SSE/Offline lifecycle and folder retry are unchanged.
- Python: 166 tests, 140 passed, 26 skipped. New real FLAC fixtures exercise exact folder prefix boundaries (including `%` and `_`), sibling and other-root isolation, recursive indexing, missing files, invalid scope and symlink rejection, traversal errors, unchanged-file SQL trigger counts, restoring availability, per-directory cover candidate inspection, sidecar changes and forced rescans. Scoped HTTP route test included but skipped because Flask is unavailable.
- Node: 151/151. New tests cover exact POST payloads, Online-only banner control, removed library heading control, folder menu dispatch, saved-root action and Qobuz publication scope, alongside existing SSE/Offline and folder retry regression tests.
- Chromium: 14 static layout checks with project Dark/Light CSS at 320, 375, 520, 740, 768, 1024 and 1280 px. Banner and settings actions stay inside their layout with no overlap. This is a markup/CSS fixture, not mounted Vue. Actual Vite build, Flask/Waitress HTTP integration and real device performance remain unverified; dependencies are unavailable.

## v0.1.87 — Manual merge of unavailable tracks

- Base: v0.1.86 (203 files, 1,367,617 bytes), verified against cumulative delivered ZIPs. No database schema, Track ID or scan changes.
- Python: 169 tests, 142 passed, 27 skipped. Real FLAC fixtures validate explicit source/target choice, preservation of target metadata, duplicate live files unchanged byte-for-byte, favorites and earliest timestamp, playlist order and deduplication, playback sessions, lyric-offset conflict handling, artist references, rollback and validation of source/root/target/lock. HTTP route test is included but skipped because Flask is unavailable.
- Node: 152/152. Verify merge confirmation and offset selection, isolated entry points, existing version menu and SSE refresh without a false scan notification; scoped scan and Offline regressions pass.
- Chromium: 30 static Dark/Light layout checks at 320, 375, 560, 768 and 1280 px for unavailable list, target selection and comparison. Fixture previews use example data and project CSS, not mounted Vue. Flask/Waitress and Vite unavailable; actual HTTP and Vue mount not verified. Offline downloads and previously saved player queues retain their snapshots.

## v0.1.88 — Unavailable merge and dialog layout correction

- Base: delivered v0.1.87 (204 files, 1,397,446 bytes), matched to cumulative ZIPs.
- Python: 170 tests, 143 passed, 27 skipped. Separate old and new roots test offline and removed source roots, preservation of source and target files and favorite transfer. Existing live-source/target validation and transaction rollback pass.
- Node: 152/152. Existing normal version lookup, merge selection, scoped scan, SSE and Offline regressions pass.
- Chromium: 40 static cascade/layout checks, both CSS orders, dark/light, 320–1280 px, 100 rows per index page. At 1280×900 the dialog is 1080×852 CSS px and the list viewport is 591 px; fixed footer remains visible. The layout fixture is not a mounted Vue application. Flask, Waitress and Vite remain unavailable, real HTTP/Vue integration not tested.

## v0.1.89 — Unavailable record cleanup

- Python: 174 tests, 146 passed, 28 skipped. Actual FLAC fixtures verify the personal-data filters for each individual data type, paging and >500-record cleanup, safe default vs explicit selection, protected offline/present/uncertain paths, reappearing files and disappearing roots, stale previews, scan-lock conflicts, transaction rollback, complete reference cleanup, and unchanged original bytes. Existing merge and scoped scan tests pass.
- Node: 153/153. Script-level tests cover cross-page selection, filter resets, confirm-only execution, and preservation of existing related/merge entry points. Modified Python files and Vue script sections pass syntax checks.
- Flask, Waitress, Vite and the Vue compiler remain unavailable; the authenticated HTTP route test is supplied but skipped. Actual Vue template mounting and real HTTP/Offline browser integration are not verified in this environment. No simulated UI screenshot is used as evidence of live rendering.

## v0.1.90 — Checkbox layout and present stale-index merge

- Python: 178 tests, 150 passed, 28 skipped. Synthetic FLAC fixtures reproduce stale case/Unicode spellings after scan (Unicode previous spelling seeded independently of filesystem normalization; old path resolution simulated on Linux), preserve playlist/favorite/lyric-offset references on explicit merge, reject different physical files even if normalized spelling matches, and distinguish unreadable present media. Existing cleanup, offline/removed root merges and scan regressions pass.
- Node: 155/155. Candidate selection remains explicit; removed notices and checkbox selector are checked. Python AST and modified Vue script syntax pass.
- Chromium: 40 static CSS fixture checks (20 before and 20 after, 320–1280 px, both theme attributes and stylesheet orders). Checkbox text and mark share a row after the fix; ordinary labels and scoped lyric-offset radio controls keep their layout. No mounted Vue, Vite production build, authenticated HTTP or actual macOS filesystem verification in this environment. The user’s database and audio files were not supplied.

## v0.1.91 Artist detail

- Python unittest: 181 discovered, 152 passed, 29 skipped (Flask HTTP and environment-dependent checks), zero failures. Added tests for primary and track membership, multi-value tags and aliases, full album aggregation, disjoint appearance albums, available favorites, startup rebuild, reindexing, cascading deletion, and high-resolution artwork caching. Updated explicit FLAC save tests to exercise both relations.
- Node tests (tests/*.mjs and frontend/tests/*.test.js): 158 passed. Includes artist navigation, sort, stale response handling, shared album pagination, playback, original artist actions and extension integration.
- Chromium static layout fixture using project theme/runtime/UI CSS and new artist styles: 24 cases across dark/light themes and six viewport/main-pane widths (320–1440px), no horizontal overflow; photo fit and scope-switch CSS state checks passed. This fixture does not mount Vue.
- Full Vite build / template compilation, actual Flask HTTP and Vue integration, and Safari device testing not run. Offline npm installation failed because the required dependency archives are not cached; Flask is not installed.

## v0.1.92 Artist presentation

- Python unittest: 182 discovered, 153 passed, 29 skipped. Presentation tests exercise defaults, per-artist separation, restart persistence, validation, unchanged original artwork/list preview, crop reset on replacement/deletion, and rejected stale artwork saves. The HTTP route assertions are included but skipped because Flask is unavailable.
- Node: 160/160 across `tests/*.mjs` and `frontend/tests/*.test.js`. New checks cover crop geometry, drag bounds, save/reset/cancel draft behavior and stale photo response handling using the actual header script. Python AST and modified JS/Vue script syntax pass.
- Chromium static layout fixtures: 24 cases (Banner and Avatar, dark/light, six viewport/main-pane widths). No horizontal overflow; controls remain in bounds; Banner/Avatar cover and centered Avatar identity confirmed. Fixtures use project CSS, not mounted Vue. Full Vite build, Vue template compilation/mount, authenticated HTTP and Safari device testing remain unverified.

## v0.1.93 Artist presentation refinement

- Python unittest: 182 discovered, 153 passed, 29 skipped. Default Avatar, no-custom-artwork Banner rejection, persistence, replacement and deletion reset covered.
- Node: 160/160. Actual header script tests cover menu routing, custom artwork eligibility, crop/blur save and reset, stale photo response, original actions, and the existing detail navigation.
- Chromium static CSS fixtures: 72 cases across both themes, six widths, two name lengths, and three artwork/mode states. Header height, menu x/y and primary section start match exactly between modes; no horizontal overflow. Not mounted Vue.
- Python AST, changed JS/SFC script syntax, increment-only ZIP CRC and byte comparison passed. Full Vite build, Vue template compile/mount, Flask HTTP and Safari device tests not run (dependencies unavailable).

## v0.1.94 Artist media-area alignment

- Chromium static CSS fixtures: 72 cases, across two themes, six viewport/main-pane widths, two name lengths and three artwork/mode states. Banner photo frame height matches the full Avatar background height; toolbar x/y match, and Banner identity remains below its photo. 24 paired comparisons with v0.1.93 preserve the Avatar height and toolbar position exactly. No horizontal overflow. The fixtures use actual project CSS with static markup, not mounted Vue.
- Node: 160/160. ArtistHero template and script are unchanged. Backend and database code are unchanged; Python suite was not rerun for this CSS-only fix. Vite build, mounted Vue, HTTP and Safari device testing were not performed.

## v0.1.95 Artist image overlay and theme controls

- Node: 161/161. The added test exercises the shared overlay script with controlled Vue lifecycle and DOM adapters: open, focus containment, close emission, listener cleanup and opener restoration; template assertions cover backdrop, Escape and Tab bindings. Changed SFC script syntax checks passed.
- Chromium static fixtures using project CSS: 72 existing media-area alignment cases passed; 24 additional dark/light, six viewport widths and portrait/landscape image cases passed, including full viewport bounds, preserved aspect ratio, theme token colors for the toolbar, secondary actions and close control. These fixtures do not mount Vue.
- Production build attempted; Vite is unavailable. Actual mounted Vue, HTTP and Safari device tests remain unverified. Backend and database files are unchanged; Python tests were not rerun.

## v0.1.96 Frosted Artist controls

- Node: 162/162 across `tests/*.mjs` and `frontend/tests/*.test.js`, including whole-switch conditional rendering assertions, existing presentation save/eligibility and shared overlay tests. Changed SFC script syntax checks passed.
- Chromium static fixtures: 72 dark/light layout cases (six viewport/pane widths, two name lengths, three mode/artwork states), 216 hover checks and six mobile Lyrics style checks. Media-area height and menu position differences are 0px. Artwork control backgrounds have resolved alpha between 0 and 1 with 10px backdrop blur, including the Avatar primary action and pinned state. Banner actions below the photo keep their ordinary style. Fixtures use CSS and representative markup, not mounted Vue.
- Production build attempted; Vite is unavailable. Actual Vue template compilation/mount and Safari device tests remain unverified. Backend files are unchanged; Python tests were not rerun.

## v0.1.97 Artist scope counts and switch

- Python unittest: 182 total, 153 passed, 29 skipped. Artist identity tests 8/8, including Various Artists with Album Artist-only membership, union deduplication, unavailable tracks and unchanged detail Track Artist counts.
- Node: 162/162 across existing frontend and project tests.
- Chromium static fixtures with actual theme/runtime/UI/scoped CSS: 16 baseline and 16 updated state checks (four viewport widths, both themes and both switch states); 16 updated hover and 16 keyboard focus checks passed. The original switch already resolved both themes' tokens. The revised switch adds a distinct outline and hover/focus states. These are static markup checks, not mounted Vue.
- Production build attempted; Vite is unavailable. Actual Vue mount, Flask HTTP integration and Safari device tests remain unverified.

## v0.1.98 Neutral photo actions and discovery switch

- Node: 163/163 across project and frontend tests; changed SFC script syntax checked.
- Chromium static CSS fixtures with actual project theme/runtime/UI and component styles: 24 Avatar action normal-state checks, 24 hover checks, 16 discovery switch state checks across two themes and four widths. Play, pinned and ordinary actions share identical neutral translucent background, border, text and 10px blur; the switch uses different on/off surfaces and a 12px thumb movement. Banner ordinary primary action is outside the photo glass rule. Static fixtures do not mount Vue.
- Production build attempted: Vite unavailable. Actual Vue mounting and Safari devices not tested. No backend changes; Python suite not rerun.

## v0.1.99 Restore artist discovery switch

- Node: 163/163 across project and frontend tests. The switch style regression assertion and existing routing/filter checks pass. LibraryView.vue is byte-identical to v0.1.96; its template and script also match v0.1.98. SFC script syntax checked.
- Backend scope counts, ArtistHero and all unrelated files remain unchanged from v0.1.98. Vite build attempted but Vite unavailable; actual browser mount and Python suite not run.

## v0.1.100 Album Organizer

- Python suite: 163 passed, 29 skipped (192 total). Python Organizer: 10/10 real filesystem and synthetic FLAC tests, including cross-root relocation and simulated EXDEV copy, audio digest, personal references, companion files, collision and rollback, stale source/target, multi-disc grouping, independent releases, settings, and interrupted job record. mora HTTP transport mocked for search and the supplied product-page/CDN JSONP parsing.
- Node: 166/166 across `tests/*.mjs` and `frontend/tests/*.test.js`. Organizer tests exercise the actual component script with controlled network/lifecycle adapters, mount scope, explicit preview, source rules and manual mora confirmation.
- Live mora search attempted: DNS resolution failed. Vite build attempted: Vite unavailable. Flask HTTP, mounted Vue and Safari not verified.

## v0.1.101 Organizer source recognition

- Python unittest: 194 total, 165 passed, 29 skipped. Organizer tests 12/12, including actual FLAC scans in directories with old and current source markers, metadata-only detection, manual preview completion and exact custom labels. Existing relocation and mora mock tests pass.
- Node: 166/166. No frontend changes; Vite build and browser mount not run. Flask-dependent tests skipped because Flask is unavailable.

## v0.1.102 Organizer form and dialog interactions

- Python unittest: 196 total, 167 passed, 29 skipped; Organizer 14/14. Editable defaults, deletion of recognition rules, empty rules and restoration, raw JSONP response, previous FLAC relocation and no-directory-source-fallback tests passed.
- Node: 168/168, including the shared dialog pointer-gesture and Organizer state regressions. Changed Python and Vue script syntax checked.
- Chromium static layout fixture using project CSS: 12 theme/viewport cases (320, 390, 540, 740, 900, 1280 px), 38px input/standard button heights and aligned adjacent controls, no horizontal overflow. Native dialog with actual handler functions: 6 mouse/keyboard/busy checks. Browser download using actual download function preserved mocked JSONP response text.
- Vite build attempted but Vite unavailable; Vue mounting, Flask HTTP, live mora query and Safari touch behavior not verified.

## v0.1.103 Organizer grouping and source defaults

- Python unittest: 199 total, 170 passed, 29 skipped; Organizer 17/17. Ten actual FLAC files with distinct per-track catalog and track IDs produce one album and are relocated after one year confirmation. Mixed recognized/unrecognized source blocks preview until manually confirmed. Default URL rules match exactly music.amazon.co.jp and play.qobuz.com.
- Node: 169/169. Chromium static markup using project CSS: 12/12 toast visibility and no layout movement, 12/12 form alignment, 6/6 native dialog pointer gestures, raw JSONP download passed. Vue script and changed Python syntax checked. Vite build unavailable (vite not found); live mora, Flask HTTP, Vue mount and Safari not tested.

## v0.1.104 Organizer no-op detection and shared scrollbars

- Python unittest: 201 total, 172 passed, 29 skipped; Organizer 19/19. Actual FLAC no-op preview/execution, simulated normalization-insensitive directory lookup, distinct hard links, existing collision and personal-reference relocation regressions passed. No native macOS filesystem test.
- Node: 171/171 across tests/*.mjs and frontend/tests/*.test.js. Python AST checked; Chromium static layout with actual CSS: 8/8 theme/viewport checks confirmed the dialog and nested preview scrollbars match the existing main-page colors and thin width. Explicitly hidden scrollbar remains hidden. Vite build attempted, unavailable (vite not found); Vue mounting, Flask HTTP and Safari not verified.

## v0.1.105 Shared online metadata and source configuration

- Python unittest: 207 total, 178 passed, 29 skipped. Organizer 21/21 and online metadata 4/4: persisted editable JSON rules and empty-rule restart, exact source hosts, shared album/group context, extension enable/disable, Apple JP search and validated full track pagination, raw JSON export and rejected invalid pagination. Existing Apple artwork and FLAC relocation regression tests pass.
- Node: 173/173 across tests/*.mjs and frontend/tests/*.test.js. Shared metadata panel, provider change, explicit year confirmation, registry visibility and raw download tested. Changed Python AST and Vue script syntax checked. Chromium static fixture using actual CSS: 12 theme/viewport cases (320–1280 px), equal 38px controls, no horizontal overflow, thin scrollbars; actual Blob download function produced byte-identical JSON and JSONP files from mocked responses.
- DNS resolution unavailable for mora.jp, music.apple.com and amp-api.music.apple.com; live provider requests unverified. Vite build attempted, unavailable (vite not found); actual Vue mounting, Flask HTTP and Safari not verified.

## v0.1.106 mora Structure Validation extension

- Python unittest: 209 total, 179 passed, 30 skipped; mora 7/7, FLAC Manager targeted re-run 17 passed/1 skipped. Existing validation rules are unchanged; registry dispatch verifies the selected original snapshot, rejects stale/unavailable/non-FLAC selections and disabled extensions, and preserves source bytes. Core inspect no longer performs mora validation. Existing Organizer, online metadata and source-detection tests passed.
- Node: 174/174 across tests/*.mjs and frontend/tests/*.test.js. Registered validation action visibility, host close on disable, snapshot request and stale-response cancellation tested. Original validation markup and manager CSS compared against the preceding baseline; validation and padding function ASTs identical. Changed Python and JS/Vue script syntax checked. Vite build attempted, unavailable (vite not found); Flask HTTP, real Vue mount and Safari not verified.

## v0.1.107

- Python unittest: 183 passed, 30 skipped (213 total); Home four cases passed: empty state, mtime order, period summaries, available-track ranking and pagination, and monotonic/idempotent session updates. Existing schema unchanged.
- Node: 177/177 passed, including Home setup with controlled API responses, real player integration logic, delayed cumulative report, navigation/Offline route lifecycle, and existing extension regressions.
- Chromium: 12 static DOM layout scenarios using actual Home and application CSS (Light/Dark, 390/540/740/900/1180/1440px), no horizontal overflow beyond the recent carousel. This is not a Vue mount test.
- Changed Python AST, JS and Vue script syntax checked. Production build attempted; Vite unavailable. Flask HTTP, Vue template compilation/mount, Safari and physical media playback unverified.

## v0.1.108

- Python unittest: 214 total, 184 passed, 30 skipped. Home 5/5 covers album activity deduplication, full available album counts, mtime ordering, playback ordering independent of ranking period, album pagination, recorded threshold samples, never-played exclusion and cumulative event idempotence.
- Node: 178/178, including Home 4/4; album playback fetches all pages through the existing track API and suppresses superseded requests. Duration formatting preserves recorded seconds. Python AST and changed Vue script/JS syntax checks passed.
- Chromium: 14 static DOM layout scenarios (Light/Dark, 390/540/740/900/1180/1440/1920px), and 14 expanded-album-ranking checks; no page horizontal overflow, three equal columns at wide sizes, expanded row and meter reach the panel content edge within 1px. Static fixtures use actual project CSS, not a Vue mount.
- Production build attempted, unavailable (vite not found). Flask HTTP, Vue template compilation/mount, Safari and production playback database not verified.

## v0.1.109

- Node: 180/180 passed. Home tests (6/6) also pass with Asia/Shanghai and America/Los_Angeles time zones. Relative activity labels are unchanged; absolute dates use yyyy/mm/dd. Album summary template is retained in a comment; root Online route remains Home.
- No backend or schema changes. Production build unavailable (vite not found); Vue mount and physical browser testing not performed.

## v0.1.110

- Python unittest: 216 total, 186 passed, 30 skipped. New album order tests cover full-release mtime, unavailable tracks, search and pagination. Artist search tests cover case and Unicode normalization without changing the displayed identity or discovery scope.
- Node: 181/181 across tests/*.mjs and frontend/tests/*.test.js. Home activity artwork and names use album detail routes; relative date labels, commented album summary, root Home routing, artist scope/search and album sort query state are covered. Changed Python AST and Vue setup script syntax checks passed.
- Production build attempted, unavailable (vite not found). Vue template compilation/mount, browser visual verification and Flask HTTP integration not performed.

## v0.1.111

- Python unittest: 220 total, 190 passed, 30 skipped. Discovery tests cover all new track sorts before pagination, collection timestamps, deduplicated artist play counts and scope/pin/search combinations, recursive folder search including Unicode normalization, hidden entries, links and boundary checks, and saved playlist order.
- Node: 183/183 across tests/*.mjs and frontend/tests/*.js. New tests cover independent playlist display order, filters, shared menu and directory cache boundary. Previous Home, discovery and other regression tests pass.
- Chromium static fixtures: both themes, six viewport widths, folder and playlist header layouts (24/24). Folder search remains right-aligned on the header row; playlist play/sort controls align. Production build attempted, unavailable (vite not found); Vue mount, Flask HTTP and Safari not verified.

## v0.1.112

- Home carousel regression: 8/8 Node home tests and 5/5 Python Home tests pass. Chromium with actual Home CSS and post-render callback: inserting a new leading album or moving an existing album to the front reproduced a one-card offset; fixed callback resets to zero at 390, 740 and 1280px (6/6), preserves manually scrolled position on timing-only refresh and resets on activity switch. Browser fixture, not a Vue mount.
- Python: 190 passed, 30 skipped. Node: 185/185 passed (including frontend/tests). Vite build attempted, unavailable (vite not found); actual Vue mount and Safari not verified.

## v0.1.113 — Playback statistics

- Python `python -m unittest discover -s tests`: 224 tests, 194 passed, 30 skipped, 0 failed. Collections (6) and Home (8) cover sub-threshold intervals, idempotent and out-of-order reports, conflict rollback, track transfer/cleanup, legacy database upgrade/restart, 7/30-day boundary clipping, threshold attribution and recent albums.
- Node `node --test tests/*.mjs frontend/tests/*.test.js`: 188 passed, 0 failed. Controlled media/store tests cover pause/resume via track/queue, reload preserving UUID, explicit replay, completion, durable pending reports and unchanged Offline API isolation.
- Full Vite build attempted: `vite: not found`. Flask HTTP tests skipped because Flask is unavailable; actual Vue mount, Safari/background media behavior, concurrent browser tabs and the user's production database have not been tested.

## v0.1.114 — Sidebar synced lyrics

- Python: 224 tests, 194 passed, 30 skipped. Node: 191/191 passed, including 10 lyric scroll/state cases and existing cover, Offline, playback statistics and Home regression tests. The shared state fixtures exercise saved offsets, late responses after collapse/disposal, seek and the absence of position reads or new lyric requests while collapsed.
- Chromium fixtures with project CSS and actual shared scroll function: light/dark at 1024, 1280 and 1600px (6/6), no horizontal overflow, 14/13px fixed lyric fonts, last line reachable, outer sidebar scroll unchanged and queue returns upward on collapse. These are static DOM fixtures, not Vue mounts.
- Vite build attempted (`vite: not found`); actual Vue mount, Flask HTTP and Safari not verified.

## v0.1.115 — Sidebar lyrics, list preferences and Home panel

- Node: 199/199 passed, including compact centering, collapse, offset, route-filter restoration and explicit query/clear behavior, per-playlist and artist preferences, and independent Home panel switching.
- Python: 224 tests, 194 passed, 30 skipped.
- Chromium static DOM fixtures using project theme CSS and the shared scroll function: light/dark at 1024, 1280 and 1600px (6/6). First, wrapped middle and last bilingual rows center within one pixel; no row background, border or shadow, horizontal overflow or outer sidebar scroll. Home toggle visible at each desktop width.
- Vite build attempted: `vite: not found`. Real Vue router/component mount, full frontend build and Safari remain unverified.

## v0.1.116 — Sidebar lyric spacing

- Node: 200/200 passed, including prior playback, lyric collapse/follow, list filters and Home panel regressions. Modified Vue script syntax checks passed.
- Chromium static DOM comparisons with project CSS and shared scroll function: both themes at 1024, 1280 and 1600px (6/6). Collapsed divider top margin 24 to 8px, bilingual group spacing 15 to 18px; intra-group gap 2px, expanded divider spacing and full lyrics styles unchanged. First, middle and last active rows remain vertically centered within one pixel.
- Vite build attempted: `vite: not found`. Real Vue mount and Safari not verified. Python/backend tests not rerun (frontend-only layout change).

## v0.1.117 sidebar layout

- Node suite: 200/200 passed. Modified SFC script syntax: 3/3 passed. HomeView source unchanged. The shared lyric resource disposal, seek, follow and independent Home toggle remain covered.
- Chromium static DOM using the actual project styles and shared lyric scroll function: 120 visible view layouts (two themes, six widths, five heights, two views), 12 hidden panel layouts, 8 narrow viewport layouts and 8 old-breakpoint comparisons passed. First, middle and last lyrics centered; group spacing 18px and original/translation spacing 2px. The former 981–1100px main/sidebar overlap reproduced on the old baseline and was absent after the fix.
- Vite build blocked by missing Vite. Real Vue mounting, browser route integration and Safari were not tested; backend tests were not rerun for this frontend-only change.

## v0.1.118 — Default sidebar queue

- Node: 201/201 passed, including the default queue and icon order regression, sidebar conditional mounting, late lyric response disposal, bilingual spacing and Home layout regressions. App.vue script syntax passed.
- Sidebar lyric synchronization code unchanged: queue mode unmounts the lyric component; pending loads are invalidated on disposal, not transport-aborted. Full lyrics view and offline downloads retain their independent behavior.
- Vite build attempted: `vite: not found`. Actual Vue mounting and Safari were not tested; backend tests not rerun for this frontend-only change.

## v0.1.119 — Mobile UI and hidden media paths

- Node: 204/204 passed (including three new touch gesture tests and existing playback regressions). Modified JS/Vue script and Python syntax checks passed.
- Python: 96 related tests, 94 passed and 2 skipped (library, organizer, integrity, mora, FLAC Manager, online lyrics, scan). Hidden AppleDouble and directory regression checks preserve ordinary dotted names and reject hidden media access.
- Vue 3.5.13 runtime template compiler: 12 changed templates passed. Chromium CDP touch events: long-press opens one context menu, trailing click suppressed, normal tap and movement cancellation preserved.
- Full Vite build attempted: `vite: not found`; offline npm installation blocked by uncached dependencies. Flask HTTP integration and physical iOS Safari testing not performed.

## v0.1.120 — Inline desktop search, sidebar space and native touch selection

- Node: 208/208 passed, including native selection/drag suppression, unrelated selection and editable control preservation, desktop/mobile search layout contract and sidebar bottom-padding regression. App.vue script and context-hold.js syntax passed.
- Chromium with Vue runtime compilation, actual App header/sidebar template fragments, mocked app dependencies and project CSS: six desktop size/theme combinations (741–1440px, including 440px height), same-row search, unchanged right action coordinates, focus, Escape, Ctrl+K and submission; queue and lyrics panel reach sidebar bottom. Mobile below-toolbar search preserved. CDP touch events on text/image fixtures confirmed one menu per hold, no selection/trailing click, normal tap, movement cancellation and editable input.
- Full Vite build attempted: `vite: not found`. Physical iOS Safari and complete deployed app not tested. No backend code changed.


## v0.1.121 — Sidebar empty states and touch link preview

- Node: 209/209 passed, including lyric presence, late/error/override handling, no queue-mode playback clock, existing seek/follow and artist navigation regressions.
- Chromium with runtime Vue template compilation, mocked dependencies and project CSS: five desktop viewport/theme combinations (981–1440px, 440–1200px height), both empty modes, four queue/lyric availability combinations, compact 64–110px empty regions, complete original signal card, previous inline search and sidebar bottom-padding regression. Narrow touch viewport does not request sidebar lyrics and keeps the search popup.
- Chromium with the actual ArtistCard template, mocked child components and actual context-hold.js: touch markup has no native ancestor link, single menu per hold, no trailing navigation, ordinary tap and keyboard Enter; desktop retains href and right-click. This does not exercise the iOS native preview UI.
- Full Vite build attempted: `vite: not found`. Physical iOS Safari and complete deployed app not tested. No backend changes.

## v0.1.122 — Signal card placement

- Node: 210/210 passed. Added a regression for the card as the first lower-pane child and unchanged cover sizing.
- Chromium using the actual Vue template fragments, project CSS and mocked dependencies: five viewport/theme combinations, both sidebar views and all four content states passed. The card is between song identity and the view header; cover bounding boxes remain identical when the card appears/disappears. Previous search, bottom-padding and artist touch navigation checks also passed.
- Full Vite build attempted: `vite: not found`. Physical Safari and complete deployed app not tested.

## v0.1.123

- Node full suite: 215/215 passed (including actual Player Store with simulated Audio/API, browser preference helpers and library/playlist view scripts). New coverage: whole filtered result paging, contextual query isolation, random first entry, no-repeat shuffle cycles, repeat off/all/one, previous and next, queue edits and duplicate entries, persisted cursor, offline removal, prefetch and Up Next.
- Python full suite: 225 collected, 195 passed, 30 skipped, 0 failures. All 48 JS/MJS modules and 73 Vue SFC scripts passed Node syntax checks.
- v0.1.121/122 sidebar Signal Path and artist touch-link behavior retained; App.vue differs only in mapping Up Next selections to the actual queue index. No backend, package-lock or dependency changes.
- Production Vite build and live Vue/browser testing unavailable: npm packages missing from local cache, online installation timed out, npm registry DNS resolution failed.

## v0.1.124 — Split Play visual correction

- Chromium component DOM fixture with project theme and component CSS: dark and light themes at 960px and 390px, normal and hovered/open states. Reproduced the former arrow segment changing to the secondary surface on hover. Corrected group shares one primary background; both hit areas align at 36px and remain contiguous. Screenshots inspected. The fixture is not a mounted Vue application.
- Node full suite: 215/215 passed. PlayMenu script syntax check passed. Playback, menu logic, filter persistence and previous UI files unchanged. Vite build and real macOS/iOS browser verification not performed.

## v0.1.125 — Split Play interaction states

- Chromium DOM fixtures using project theme CSS and scoped-selector equivalents: 102 state checks passed across both themes, 320/390/960px and desktop/touch emulation. Checked transparent child backgrounds, matching foreground colors, contiguous 36px hit areas, equal background pixel samples across both halves during hover/press/open, menu-expanded arrow, keyboard focus, disabled state and layout overflow. Menu expansion was simulated with its actual active class and aria-expanded attribute.
- Node full suite: 215/215 passed. Only PlayMenu styles changed; existing actions, menu component, filters and shuffle logic retained. Full Vue mount, Vite build and physical Safari testing remain unverified.

## v0.1.126 — Split Play menu anchor and hover

- Mounted the actual PlayMenu, UiActionMenu and IconButton templates and setup logic using Vue 3.5.13 runtime compilation in Chromium, with equivalent scoped selectors and stand-in SVG icons. The previous version reproduced a missing `play-split-menu` DOM class and a 25px-high secondary-color arrow hover. The real wrapper restores contiguous 36px hit areas and matching foregrounds.
- 84 grouped checks passed across both themes, 320/390/960px and mouse/touch contexts, including independent hover, press, expanded state, emitted Play/Shuffle actions, keyboard open/Escape focus restoration and disabled state. Screenshots inspected. Node full suite: 216/216 passed, including a source guard for the wrapper.
- Full Vite build and physical macOS/iOS browser tests remain unverified; npm dependencies are unavailable in this environment.

## v0.1.127

- Targeted UI refinement only. Updated `frontend/src/components/ui/PlayMenu.vue`; no global button, IconButton or UiActionMenu hover rules changed.
- Node tests re-run: `tests/test_ui_actions.mjs`, `frontend/tests/session-state.test.js`, `tests/test_stream_quality.mjs` — 40/40 subtests passed.
- Visual verification remains limited to code inspection and state-specific style review in this environment; no full Vite build or browser E2E was completed.


## v0.1.128 — Split Play visual refinement

- Replaced the v0.1.127 scoped split styles; template and actions unchanged. No global button styles changed.
- Actual PlayMenu, UiActionMenu and IconButton templates and setup logic mounted in Chromium using the locally available Vue runtime, equivalent scoped CSS selectors and substitute SVG icons. 90 grouped checks passed in dark/light themes at 320/390/960px, with mouse and touch contexts: aligned hit areas, no divider/inset overlay, independent hover, pressed/expanded/disabled states, menu selection, play/shuffle emits, keyboard open/Escape and focus restore. Inspected the rendered comparison sheet.
- Full Node suite: 216/216 passed. Reconstructed v0.1.127 from the complete v0.1.122 ZIP plus five incremental ZIPs; all 245 files matched the input worktree byte-for-byte. Full Vite build and physical macOS/iOS browser verification remain unperformed; the component harness is not the full app.

## v0.1.129 — Split Play width

- Desktop and mobile dropdown width reduced from 32px to 25.6px. All other component code unchanged.
- Chromium component harness: 90 grouped checks across both themes, 320/390/960px and mouse/touch contexts, including actual dropdown width, hover, press, menu, keyboard and disabled states. Node: 216/216 passed. Full Vite build and macOS/iOS physical testing not performed.

## v0.1.130 — Library and album dates

- Full Python regression: 228 tests, 198 passed, 30 skipped. Full Node regression: 216/216 passed. Added date lifecycle tests, updated existing sorting/date assertions, and verified actual FLAC full rescan, metadata save, cross-root move and manual merge preserve entry dates.
- Independent maintenance command tested against v0.1.129-created disposable SQLite databases with artist memberships, favorites, playlists, listening history and lyric offsets. Original fields and other tables matched before/after; UTC millisecond conversion, album dates, known/unknown creation date, backup, integrity/foreign-key checks and rejection of repeat or invalid-mtime migration passed.
- Backend/test Python AST checks, changed JavaScript and HomeView script syntax checks passed. No full Vite build (Vite missing), live user database migration or physical browser acceptance performed.

## v0.1.131 — Album identity and rolling random playback

- Python: 230 tests, 200 passed, 30 skipped; actual FLAC 8+2 reindex, missing DATE, different release ID, unchanged file hashes, track IDs, added_at and personal collection data; random selection limits, filters, pending/recent exclusions, unavailable tracks and input validation.
- Node: 222/222. Actual Player Store action tests with fake media/API cover bounded refill, 250 transitions against a 1,200-track source, history pruning, stale replies, refill failure, small fixed sources, recovery, queue ordering and simulated quota failure. Structural write count remains one across ten normal track transitions and pagehide.
- Chromium/Vue runtime: four changed templates compiled; extracted actual sidebar and queue fragments mounted with real store getters/actions and stubbed components against a 12,000-track fixed shuffle queue. Verified 50 sidebar rows, 101 queue rows at the start, hidden count, playback order and reorder click. No complete Vite build, live HTTP API or Safari/device acceptance in this environment.

## v0.1.132 — Output preference probe lifecycle

- Node full regression: 224/224 passed. Actual player store actions with controlled media and Web Audio verify constructor/close/play ordering, cache reuse, deferred device/manual invalidation, unsupported Web Audio, pause/toggle, stale selection/reset, quality switching, temporary resource replacement and mode remount. Vue view source guards verify no page-owned probe.
- Changed JavaScript and Vue setup syntax checks and Vue 3.5.13 PlaybackView template compilation passed. A separate headless Chromium smoke test with actual AudioContext, HTMLAudioElement and a synthetic silent WAV observed construct → closed → play → playing, then reused the cache on a second start. The smoke test exercises the real diagnostics module, not the complete Vite application.
- No backend changes; Python suite not rerun. Production Vite build and physical macOS/Safari output interruption or device switching acceptance not performed.

## v0.1.133 — Sidebar resizing, context target, deferred output refresh

- Node full suite: 226/226. New tests cover bounded pointer/keyboard resizing without browser storage, separate context target versus navigation selection, cached device reading while invalidated, pending status, no active-media AudioContext construction and safe next-start refresh.
- Chromium with Vue 3.5.13 runtime compilation of actual App/FolderNode templates and relevant handlers, mock data/icons/cover/lyrics: both themes passed 125px drag and equivalent lower-pane growth, square cover, Home/End/arrow keys, 50-row queue and count, lyrics switching, short-height compact layout; actual folder node right-click, independent chosen state, row target and dismissal passed. Full Vite, full browser/backend integration and macOS hardware playback were not executed. Python not rerun (no backend changes).

## v0.1.134 — Queue actions, responsive sidebar and Organizer reopening

- Node full suite: 229/229 passed. Store tests cover next/tail insertion in sequential, fixed and rolling shuffle, multiple and duplicate tracks, unavailable tracks, empty queue, next selection, pending refill and reload. Organizer fixture verifies completed/failed reports start fresh and running reports reconnect. Existing album/folder/offline actions and home preferences remain covered.
- Headless Chromium, Vue 3.5.13 runtime compilation of nine actual changed templates, actual sidebar resize functions, ResizeObserver, shared queue summary and queue template fragments with mock tracks/icons/cover/lyrics. Both themes passed hover divider without a grip, drag into compact mode, reverse drag, Home/End, actual container height transitions to 64px/42px horizontal layout, lyrics switching, 50/101 row limits and both footer variants. Inspected screenshots.
- No backend changes; Python suite not rerun. Full Vite build and live macOS Safari/Chrome application acceptance not performed.

## v0.1.135 — Continuous sidebar divider

- Node: 229/229 passed. The drag test checks each integer pixel over the full 290–70 px range in both directions, pointer identity, clamps and keyboard reset.
- Actual Vue templates and project CSS in Chromium, simulated track and substitute icons/artwork: both themes, 330 px wide sidebar with 820 px initial height. Measured cover width and divider position at incremental drag offsets across the previous 440 px breakpoint (including one-pixel steps); maximum tracking error 0 px in both themes. Reverse drag, another one-pixel gesture, keyboard, actual container-height compact/tiny layouts, queue/lyrics switching, and both queue footers passed.
- Full Vite build and macOS/Safari application acceptance not performed. Backend unchanged.

## v0.1.136 — Continuous compact sidebar transition

- Node full suite: 229/229 passed. The drag regression test checks height-based forward/reverse movement, the compact threshold, a fresh pointer gesture, pointer identity, keyboard controls and reset.
- Chromium with actual Vue App sidebar template, resize logic and project CSS (fixture tracks and substitute icons/covers), at 1440×900, in both themes: sampled continuous drags and individual 1px steps around the compact transition and reverse transition. Maximum divider position error 0.5px; cover stays square; compact cover 64px; reverse and fresh gesture, keyboard reset, actual 440/230px container breakpoints, lyrics switch, both shared queue summaries and row limits passed.
- Full Vite build and Safari device acceptance not performed; backend unchanged.

## v0.1.137 — Sidebar lyric spacing

- Node full suite: 230/230 passed, including compact-only style guards and existing sidebar drag regressions.
- Chromium with actual SyncedLyricLines Vue template/setup and project CSS, equivalent scoped selectors and fixture lyrics: dark/light, 1440/390px, baseline comparison. Measured original/translation gap 2 → 2.296875px; inter-group text-box gap 18 → 21.59375px (CSS targets 2.3 and 21.6). Active opacity 1; past/future .65. Standalone component typography, gaps, alignment and opacity unchanged. First/middle/last-line centering within 1.5px, seek event and manual scroll pause passed.
- App.vue, runtime.css, SidebarLyrics.vue, PlaybackView.vue and shared lyric clock unchanged byte-for-byte. No Vite build or Safari acceptance run; backend unchanged.

## v0.1.138 — Signal Path presentation

- Node full suite (`node --test tests/*.mjs frontend/tests/*.test.js`): 239/239 passed. Presentation tests cover four direct reasons, measured FLAC/AAC conversion, partial specs, cache/Offline distinctions, status and error text, inspection isolation, output preference and stale/failed probes; actual store actions with controlled media events cover buffering, pause, quality change, finish and errors. Existing sidebar drag and compact lyric tests remain green.
- Changed JS modules and Vue script blocks passed Node syntax checks. Source ZIP overlay and unchanged-file comparison passed. `npm run build` attempted; Vite is not installed. Vue template compilation, browser rendering, physical device playback and RCH client/script acceptance were not performed. Backend unchanged.

## v0.1.139 — Artist credit navigation

- Node full suite: 243/243 passed, including existing Signal Path, sidebar and lyric regressions and new artist credit validation, bounded lookup batching, invalidation, retry and component integration source checks.
- Python unittest discovery: 233 tests, 203 passed, 30 skipped (Flask-dependent API/integration tests); no failures. New tests cover visible original tags, alias/protected identities, literal versus multi-value credits, album and collection projections, unavailable tracks and rebuilt identity lookup.
- Changed Python and JS/Vue script blocks checked for syntax. No database schema changes. Vite build attempted but Vite is not installed; Vue template compilation, rendered hover/layout and browser acceptance were not performed. RCH application script unavailable; independent ZIP overlay verification used.

## v0.1.140 — Directory search scopes and grouping

- Node full suite (`node --test tests/*.mjs frontend/tests/*.test.js`): 249/249 passed. Six new tests cover the three scopes, persisted preference, browse anchor and history, independent group completion/failure/retry, configured order, collapses, bounded requests, stale results and cross-root row actions with identical relative paths. Existing directory retry, tree context menu, extension, artist navigation, Signal Path and playback regressions passed.
- Changed JS and Vue script blocks passed Node syntax checks. Chromium with actual FoldersView, FolderNode and UiSelect setup/templates and Vue 3.5.13 runtime compiler, project CSS, fixture API/router/store and substitute icons: tested all three scopes, independent group retry, individual/all collapses, sticky group header, cross-root navigation/menu, simulated history return, clear and selection restore. Both themes at 320, 390, 530, 740 and 1200 px had no horizontal overflow.
- Full Vite build attempted; Vite is not installed. Real server/router integration, Safari/device acceptance and RCH application script remain untested. Backend unchanged; Python suite not rerun.

## v0.1.141 — Folder search return navigation

- Node full regression: 253/253 passed; four added view-script tests cover independent physical navigation and search return, all three scopes with cached results and scroll restoration, incomplete/failed groups and revision invalidation/new search. Existing cross-root file action, grouping and artist navigation tests remain passing.
- Modified Vue script `node --check` passed. Chromium test fixture using actual FoldersView, FolderNode, UiSelect templates, Vue runtime and project CSS with mocked router/API and substitute icons passed: two buttons in one 55px row, physical parent (list and path bar), search return, fold restoration, no repeated completed search requests, exact scroll restoration (1801px to 1801px). Dark/light at 320/390/530/740/1200px without overflow; previous grouped-search checks passed.
- Production `npm run build` attempted: `vite: not found`. Real Vue Router/backend integration, Safari and RCH apply script not executed; backend unchanged, Python tests not rerun.

## v0.1.142 — File and directory operations

- Node full suite (`node --test tests/*.mjs frontend/tests/*.test.js`): 258/258 passed. Five new tests cover dialog validation, explicit submission, MusicLibraryPicker selection, cross-root raw-file target selection, relocated browse/search anchors and retained search return/folds/scroll. Prior grouped-search and search-return tests passed.
- Python (`python -m unittest discover -s tests -v`): 240 tests, 209 passed, 31 skipped (Flask unavailable), zero failures. Six new direct service tests use temporary roots, actual FLAC/SQLite, a forced EXDEV copy branch and simulated database/filesystem failures; verify raw files, empty/hidden directories, conflicts, traversal/symlink rejection, offline/locked roots, source byte preservation, rollback, personal data, unindexed-file behavior. New Flask authorization/write route test supplied but skipped. Existing Organizer tests passed.
- Changed Python and Vue script syntax checks passed. Chromium using actual FoldersView, FileOperationDialog, MusicLibraryPicker, UiDialog, FolderNode and UiSelect runtime templates with project CSS, fixture API/router/store and substitute icons: mkdir, raw-file right-click, rename conflict/retry, cross-root move selection and payload, offline destination disabled, dark/light dialog at 320/390/740/1200px without horizontal overflow.
- Production build attempted (`vite: not found`); real HTTP/router integration, Safari and RCH apply script not executed. No database schema change.

## v0.1.143 — Global metadata search

- Node full suite (`node --test tests/*.mjs frontend/tests/*.test.js`): 263/263 passed. Five new tests cover grouped previews, category pagination, full-result playback, independent retry/empty results, stale requests, snapshot/scroll restoration and revision/session invalidation. Existing playback, artist navigation, grouped folder search and file-operation regressions passed.
- Python unittest discovery: 246 tests, 214 passed, 32 skipped (Flask unavailable), zero failures. Five direct SQLite service tests cover primary/guest artists, canonical aliases and protected names, literal Unicode/wildcards, full album aggregation without track-title false matches, independent versions, legacy track fields, bounded decoration, stable pagination, validation and empty searches. Added authenticated HTTP route test supplied but skipped.
- Changed Python and JS/Vue script syntax passed. Chromium using actual SearchView, existing ArtistCard/AlbumCard/TrackTable/ArtistCredit and Banner search handlers, Vue 3.5.13 runtime compiler, project CSS, fixture API/router/store and substitute art/icons: grouped previews, counted tabs, paging, play/favorite/queue actions, Cmd/Ctrl+K, submission, independent retry and stale/empty cases, exact 1234px scroll recovery with zero repeat requests for completed cached search. Both themes at 320/390/530/740/1200px without main horizontal overflow; 1440px desktop overview rendered.
- Production Vite build attempted (`vite: not found`); actual Flask HTTP and full Vue Router integration, Safari/device acceptance, large production-library performance and RCH application script were not tested. No database schema change.

## v0.1.144 — Global search card alignment

- Node full suite (`node --test tests/*.mjs frontend/tests/*.test.js`): 264/264 passed. Added a regression for shared album-grid usage, consistent category styling and frameless search artist cards. Existing global search, file operations and directory navigation tests passed.
- Chromium using actual SearchView, ArtistCard, AlbumCard, TrackTable and project CSS with Vue runtime compilation, fixture API/router/store and substitute artwork/icons: dark/light at 320/390/530/740/980/1200/1440/2048px. All and category tabs have identical album cover widths/heights, grid columns/gaps and artist card/avatar dimensions; search artist borders are 0px and backgrounds transparent. A standard library grid in an equal-width view gives identical album cover width and grid geometry. No main horizontal overflow. Existing search interactions also passed.
- Production build attempted (`vite: not found`); actual Vite/SFC scoped-style build, full real router/backend integration and Safari/device acceptance not run. Backend unchanged; Python suite not rerun. RCH apply script not supplied.

## v0.1.145 — Mobile search artist rows

- Node full suite: 265/265 passed, including the new mobile artist layout regression. SearchView script and template unchanged; desktop search geometry matches v0.1.144.
- Chromium fixture using actual SearchView and shared card templates, Vue runtime compiler and project CSS with simulated API/router/store and substitute artwork/icons: dark/light at 320/390/530/740/980/1200/1440/2048px. Mobile artists occupy full-width single rows, circular 64px avatars on the left, name and count on the right (12px horizontal gap), in both All and Artists tabs. Multiple results (6 preview, 8 full) stack vertically; artist navigation passes. Album grid geometry matches ordinary library layout in every tab and no horizontal overflow was observed. Desktop geometry unchanged against the previous fixture measurements.
- Production Vite build attempted (`vite: not found`); actual scoped SFC production build, live backend/router integration and physical Safari not tested. Backend unchanged; Python suite not rerun.

## v0.1.146 — Collection import/export

- Node full suite: 268/268 passed (three new collection exchange tests). Existing global search layout and mobile artist-row regressions passed.
- Python full suite before adding the HTTP route test: 252 tests, 220 passed, 32 skipped (Flask unavailable), zero failures. Six new direct service tests passed again after the final edits: flat JSON shape/order, independent path and Unicode-normalized three-field matching, ambiguity, absolute-only M3U8 without fallback, transactional import and deduplication, stale files and removed roots. A subsequent full run with the added HTTP test was interrupted by the tool timeout during the existing `test_streaming.StreamingTests.test_all_profiles_and_cache`; no failures were reported before that point. The HTTP test was skipped (Flask unavailable).
- Changed Python and JS/Vue script syntax passed. Chromium/Vue 3.5.13 runtime compilation of both modified parent templates and actual CollectionExchangeDialog/shared UiDialog, UiActionMenu, UiSelect with mocked API and substitute icons: dark/light at 320/390/530/740/1200px; menu opening, JSON default Metadata mode, preview counts, manual version selection, ordered submit, back retaining file selection, absolute-only M3U8 mode, and actual JSON/M3U8 browser downloads passed. Dialog bounds and horizontal overflow passed.
- Production Vite build attempted (`vite: not found`). Real Flask HTTP integration, complete Vue Router/Pinia integration and Safari acceptance not run. Database schema unchanged; no hash or migration mechanism.

## v0.1.147 — Collection order and playlist batch management

- Node full suite: 270/270 passed, including new picker and playlist selection tests. Python targeted suites: collection exchange 8/8, collections 6/6, discovery 4/4, global search 5/5 and library 24/24 (47 total). Collection roundtrip verifies six favorites orders in both JSON and M3U8 and new playlist order, including equal favorite timestamps. Atomic batch removal rejects foreign and stale items, preserves remaining order, other playlists, favorites and source files. Single removal retains its idempotent behavior.
- Chromium runtime fixture (actual Vue templates/scripts, shared controls and project CSS; mock API/router/store and substitute icons/artwork): hidden native file input, visible styled picker, file selection retained after preview return, M3U8 path mode and both downloads passed. Batch selection, partially selected header, adding to playlist, cancel/confirm removal, one scoped request, select-all/clear and leaving selection mode passed. Dark/light, 320/390/530/740/1200px: table and batch toolbar fit; picker/dialog bounds verified.
- Python and changed JS/Vue script syntax checks passed. Flask unavailable: 30 API tests skipped. Full Python suite and physical Safari/live router/backend integration not run; Vite build unavailable in environment. No schema changes.

## v0.1.148 — Playlist batch spacing

- Node full suite: 270/270 passed. Chromium fixture using actual PlaylistsView, TrackTable, shared UI templates and project CSS with mock API/router/store and substitute icons/artwork: dark/light at 320/390/530/740/1200px. Toolbar bottom border 0px, checkbox header/row x positions identical, left inset 12.5px at 320–530px and 17.5px at 740–1200px. No horizontal overflow. Selection, partial state, add to playlist, cancel/confirm removal, select-all, clear and exit passed.
- Only component styles changed; original templates, scripts, collection schema and backend are unchanged. Python not rerun. Production Vite build and actual Safari/deployment not tested.

## v0.1.149

- Node full regression: 272/272 passed, including two additional artist-detail and album-header tests.
- Python targeted regression: 75 passed across global search, artist identity/credits/artwork, album year, collections, collection exchange, related tracks, library dates and library tests. Four new service tests cover scoped alias matching, persistence and conflicts, removal of an alias-only identity, and full album aggregates. The 31 HTTP API tests (including the new aliases/album summary route test) were skipped because Flask is not installed. Full Python regression was not run.
- Chromium runtime fixture: actual ArtistDetailView, ArtistHero, ArtistActions, UiDialog, UiActionMenu and LibraryView templates with mocked API/router/store and placeholder secondary components. Add/remove aliases, conflict feedback, cancellation and save payload verified; full album duration remains unchanged on favorite filtering. Light/dark at 320, 390, 530, 740 and 1200px: dialog and album header have no horizontal overflow. Narrow album headings wrap the count/duration group where needed.
- Vite build attempted; unavailable (`vite: not found`). Real deployment, HTTP integration and Safari remain unverified. No schema change.

## v0.1.150 — Existing artist alias merge

- Node full regression 272/272 passed; artist detail test now covers merge preview, draft edit, renewed confirmation, cancel state and successful refresh. Python targeted regression 77/77 passed, including two new service cases for the empty alias list with standalone sana, explicit confirmation, candidate changes, source alias inheritance, third-party alias conflict, target identity/pin preservation, original track rows, favorites and all search scopes.
- Chromium runtime fixture using actual artist detail and public dialog/menu templates with mock API/router/store and placeholder icons: empty alias list, add sana and 锁那, preview, cancel without saving, edit draft, re-preview, confirm and reopen; light/dark at 320/390/530/740/1200px fit. Existing album header count/duration also verified.
- Python and Vue script syntax passed. Flask unavailable (31 HTTP tests skipped, including updated alias route test); production Vite build attempted, vite not installed. No full Python regression or real deployment/Safari test. No database schema or persisted rule format change.


## v0.1.151

- Node full regression: 275/275 passed. Includes new tests for editor field isolation, complete response reuse after cancellation, and stale extension result protection.
- Python targeted regression: 101 tests run, 100 passed and 1 skipped (Flask absent); includes album metadata storage, invalid dates, complete/partial album migration, conflicts, provider mapping/cache refresh, Organizer, library, global search, artist index, collection exchange and dates. Python compileall passed.
- Chromium fixture using actual AlbumMetaDialog, AlbumMetaSummary, MetadataPanel, ExtensionHost, UiDialog, host implementation and project CSS: simulated API/dispatch/registry, light/dark at 320/390/530/740/1200 px. Verified field isolation, one fetch for two fields, save, full description expansion, no dialog horizontal overflow. Fixture parent is not the production LibraryView or full Vue Router application.
- Vite build attempted; vite not installed. No actual HTTP service, live Apple/mora query, Safari device, Apple persistent cache terms verification, or RCH apply script validation. Full Python regression not rerun.


## v0.1.152

- Python targeted regression: 91 tests, 90 passed and one skipped (Flask dependency); includes all 11 existing Qobuz tests and five new shared metadata tests. Covers authenticated search and detail parameters, exact ID matching, independent extension state, shared configuration and credential masking, raw-byte cache, cached empty descriptions, refresh, damaged cache, connection scope, historical evidence and explicit save. The complete Python discovery run was interrupted during streaming tests; no full-suite pass claimed.
- Node: 277/277 passed (project and frontend tests). Python compileall passed. Eight user-supplied Qobuz responses parsed after undoing Markdown escaping; 64 tracks, four non-empty descriptions with attribution and eight valid release dates.
- Chromium actual Vue component templates/scripts and mocked API: light/dark at 320, 390, 530, 740 and 1200 px, including nested metadata-only settings, cached field selection, save, expanded description and no dialog overflow. Production Vite build attempted; Vite missing. Live API integration, Flask HTTP integration and macOS/iOS Safari remain unverified. User separately verified Qobuz authentication and response fields in their terminal.

## v0.1.153

- Node: 278/278 passed, including album aggregate display/formatting and the Organizer settings registration and host lifecycle.
- Python targeted: 50/50 passed (`test_album_meta`, `test_organizer`, `test_qobuz`, `test_qobuz_metadata`, `test_extension_state`), including 17 Qobuz tests and the missing-credentials management hint. Backend compileall passed.
- Chromium: actual changed Vue component scripts/templates and album hero markup with mock data/API and placeholder cover/icons; light/dark at 320, 390, 530, 740 and 1200 px. Verified inline expansion within two lines, resize and description change, full dialog content, no separate attribution row, aggregate metadata, management settings without Downloader, no nested settings dialog, only three query providers, and disabled Organizer hiding its settings entry. No horizontal overflow in the checked hero or dialogs.
- Production Vite build unavailable (Vite not installed). Live deployment/API and macOS/iOS Safari not tested.

## v0.1.154

- Node: 278/278 passed across project and frontend tests. Related Python suite: 69 passed, 1 skipped (optional dependency); Qobuz 17/17 and album metadata 6/6 passed. Python compileall passed. Coverage includes three copyright mappings, storage/validation, cache and session reuse, independent plugin lifecycle and complete album aggregates.
- Chromium: real album hero/footer markup, metadata editor, introduction and plugin components with mocked API and track rows, light/dark at 320/390/530/740/1200 px; copyright wraps, absent copyright is omitted, year fallback and online copyright fill verified. Vite build blocked (Vite not installed); live API and Safari not tested.

## v0.1.155

- Node: 280/280 passed across project and frontend tests. Targeted Python: 77 passed, 1 skipped (Flask required), including album metadata, Qobuz cache, Organizer, album year, artist identity, extension lifecycle and file relocation. Backend compileall passed. Tests cover multi-value storage, invalid types, case-insensitive Unicode deduplication, clearing genre, independent field defaults, English attribute cache isolation and Japanese fallback, Qobuz cached leaf classification, and selected-only return.
- Chromium: actual component scripts/templates with mocked API, placeholder icons and album art, light/dark at 320/390/530/740/1200 px; verified genre preview, default source, checkboxes, manual editing, save payload, hero rendering, existing copyright/footer, introduction truncation and plugin settings. Production Vite build and real online localization not verified.

## v0.1.156

- Node: 283/283 passed across project and frontend tests. Python: 285 executed, 250 passed, 35 skipped (dependency/platform conditions). Six new Composer tests passed, covering tag aliases, separators/protected names, Unicode deduplication, overlays and reset, atomic album-scoped updates, cache reuse, safe matching, mora IDs, Qobuz roles, relocation/merge storage and permanent removal. Existing real-file relocation regression also verifies Composer transfer. Python compileall and all five changed Vue script syntax checks passed. Existing Genre, copyright, album footer, collection and Organizer tests retained.
- Production Vite build and Vue template/browser checks not performed: frontend dependencies absent and npm offline install failed with ENOTCACHED. Flask API integration and live provider queries not verified. Original eleven-album API attachments were not available; provider parsing tests use synthetic fixtures.

## v0.1.157

- Python: 287 tests, 252 passed, 35 skipped (dependency/platform conditions). Eight Composer tests pass, including Qobuz Composer-only extraction, direct comparison with Downloader COMPOSER, multi-value names, missing/empty/malformed composer fields with populated role strings, ignored local PERFORMERS tags, and Organizer cache/history response paths using mock data. The raw response remains unchanged.
- Node: 283/283 passed across project and frontend tests; Composer preview selects matched nonempty composer fields only. Python compileall and the changed Vue script syntax check passed.
- Full frontend build, Vue template/browser interaction, Flask HTTP integration and live provider queries not verified (dependencies unavailable; provider tests use fixtures).

## v0.1.158

- Python: 289 tests, 254 passed, 35 skipped (dependency/platform conditions); Composer tests 10/10. Added the first four complete tracks from the user's mora `Hush a by little girl` response (relevant fields only). Before the fix all four were unmatched; after the fix all four matched with the exact Composer values. Tests exercise Organizer fetch and raw cache reuse with a mocked provider response, multi-value Composer, 3-second duration tolerance and conflict rejection, explicit discs, duplicate candidates, ambiguous multi-disc releases, trusted ID matching and empty Composer without role fallback.
- Node: 283/283 passed. Python compileall passed. No frontend changes; Qobuz Downloader unchanged. Live provider requests, Flask HTTP integration, browser interaction and production Vite build not verified.

## v0.1.159

- Python: 292 executed, 257 passed, 35 skipped (dependency/platform conditions). Node: 286/286 across project and frontend tests. Python compileall and all three changed/new Vue script syntax checks passed.
- Migration: exercised a v158-style SQLite database and actual on-disk legacy cache layout in temporary directories. Imported Apple JP and en-US, mora JSONP, Qobuz scoped and history records (5/5, raw bytes and context equal); existing user metadata and task evidence unchanged. SQLite quick_check passed. Damaged legacy record rolls back all inserts and leaves the source directory in place. Repeated invocation imports zero duplicates. Confirmed links are saved transactionally with album edits, survive service/library reconstruction, allow offline Composer extraction from the same Apple cache, survive clearing saved album fields, and transfer on full album relocation. Failed link validation rolls back the update. Existing Qobuz account-scope, cache corruption, preview sharing and historical evidence tests passed, as did Composer-only and mora duration/matching regressions.
- Frontend script tests cover default Apple Copyright, linked-product reopening and switching without search, link submission in the save payload, pending Token input commit, IME Enter handling, literal punctuation, independent token editing/removal, dirty-only batch save, tag restoration, and existing Genre selection. Layout uses a single-line grid with aligned columns; actual browser rendering, template compilation and production Vite build not verified (Vue/Vite dependencies missing; npm ci --offline failed with ENOTCACHED). Flask HTTP and live provider API queries not verified. No actual deployed database was modified.

## v0.1.160

- Python full regression: 295 tests, 260 passed, 35 skipped (dependency/platform conditions). Track metadata 13/13 passed, including the added Lyricist assertions using the four complete user-supplied mora tracks, strict source validation, independent multi-field overlays and transfer, English Apple song-ID mapping across translated titles and reordered tracks, and complete/partial English cache behavior. The original Japanese flowering payload also matched 10/10 against local fixtures derived from its track fields, with synthetic English Rock categories. Provider network calls in tests are mocked.
- Node full regression: 288/288 passed (project .mjs and frontend .test.js suites); includes field switching, separate saved values, selective reset, fixed-provider previews and cache re-extraction. Python compileall and the three changed Vue script syntax checks passed. No schema migration.
- Live API requests, Flask HTTP integration (Flask not installed), actual Vue template compilation, production Vite build and browser layout not verified (frontend dependencies absent). No deployed database or audio modified.

## v0.1.161

- Node full regression: 288/288 passed; metadata editor 12/12 passed. Composer defaults to replacing saved values, tags and explicit empty overrides with selected matched nonempty candidates. Unmatched or empty candidates and other track fields remain intact. Lyricist and Track Genre retain the previous overwrite option. Vue script syntax check passed. Backend unchanged; Python regression not rerun. Vue template compilation, production build and browser verification not run (frontend dependencies absent).

## v0.1.162

- Node full regression: 289/289 passed; metadata editor 13/13 passed. Python full regression: 295 tests, 260 passed, 35 skipped; track metadata 13/13 passed. All three track fields replace existing values with selected matched nonempty candidates. Shared Genre defaults, full Music candidates, per-track and batch selection, mixed selection state, unmatched/empty selection protection and unchanged raw cache tested. Python compileall and both changed Vue script syntax checks passed. Vue template compilation, production Vite build, browser and live API/Flask integration not run (dependencies absent; provider tests mocked). No schema change.

## v0.1.163

- Node full regression: 290/290 passed; metadata editor 14/14 passed, including single- and multi-disc preview numbering. Vue script syntax check passed. Existing candidate selection tests retained. Chromium static DOM fixture using shared UiCheckbox styles and new preview layout: verified aligned right columns and no horizontal overflow at 320, 390, 540 and 800 px; ten sample tracks occupy 40 px rows at 540 and 800 px. This is a layout fixture, not a mounted Vue component or production build. Frontend dependencies absent; production Vite build and interactive browser verification not run. Backend unchanged; Python tests not rerun.

## v0.1.164

- Python full regression: 297 tests, 262 passed, 35 skipped. Node full regression: 293/293. Tests cover independent extension registration, configured provider capabilities and order, missing-field fallback versus errors, identifier-only saves and unlinking, shared cache and relocation, preservation of edited sources, and removal of the duplicate album action. Python compileall passed.
- Offline migration tested against actual v163 schema with existing meta/sources, three platform links including orphan IDs and shared raw cache. Verified preserved payloads, backup, integrity_check and rollback on invalid link. No deployed database or audio modified.
- Flask HTTP integration, live provider requests, Vue template compilation, production Vite build and mounted browser interactions not verified in this environment (dependencies absent).

- Corrected delivery: retired v158→v159 migration entry point and its two migration-only tests removed; current association regression retained. Python: 295 tests, 260 passed, 35 skipped. Inline v163→v164 migration validated from a directory without project code: success, invalid link rollback, repeated invocation rejection, cache preservation.

## v0.1.165

- Node full regression: 294/294 passed; metadata editor 18/18 passed, including pending Genre token commit on save and preservation of sources. Changed Vue script syntax passed. Chromium static DOM fixture using project light/dark theme CSS and updated component layout: 320, 390, 540 and 800 px widths, aligned source/acquisition controls and tabs/association, no horizontal content overflow. Static layout fixture, not mounted Vue; production build and full interactive browser validation not run (frontend dependencies absent). Backend and database unchanged; Python tests not rerun.

## v0.1.166

- Node regression: 295/295 passed, including 19 metadata editor tests. Python: 295 tests, 260 passed, 35 skipped; 9 album metadata tests passed. Both source selectors use exactly four options; original tag indicator, retained platform source, custom on new or edited non-platform values, and default backend source tested. Python and Vue script syntax checks passed. Production Vite build and mounted browser not verified (frontend dependencies absent). No database schema change.


## v0.1.167 — fixed acquisition profile and one-click draft

- Python unittest: 297 total, 262 passed, 35 skipped. Node: 296/296 passed, including album metadata 20/20.
- Fixed provider restrictions are enforced by the service and returned capabilities; Description/Release Date preferences remain unchanged.
- Mocked provider integration verifies shared raw responses, fallback only on confirmed missing fields, ambiguous release rejection, isolated failures, partial track updates, and unchanged persisted metadata/identifiers until explicit save.
- Existing compact UI and four source options remain intact. No schema or migration change.
- Production Vite build, live browser mount and real online API calls not verified in this environment.


## v0.1.168

- Python: 299 total, 264 passed, 35 skipped; track metadata 17/17. Node: 298/298, including metadata editor 22/22. Python compilation and modified Vue script syntax checks passed.
- Association preflight makes no catalog search or fetch when links are missing; pending links and explicit unlinks are respected. Linked-only acquisition isolates unavailable providers; no automatic metadata save.
- Synthetic 26-track, two-disc fixture based on the reported track titles verifies mora missing disc numbers with sequential and repeated track numbers, and a 27-track Apple release with shifted positions. Duplicate titles with compatible durations and incompatible durations are rejected. Per-track failures are reported even when every track lacks a match. Actual mora product response for this album was not available; live API requests and mounted Vue build remain unverified.

## v0.1.169

- Python full regression: 301 tests, 266 passed, 35 skipped. Track metadata 18/18; Organizer 22/22. Node full regression 299/299; metadata editor 23/23.
- Actual user-supplied 27-track mora JSONP and Japanese Apple JSON loaded through the SQLite cache and Metadata Manager single-field and batch paths: 26/26 matches for each track field, 26 nonempty Composer, 25 nonempty Lyricist (kanazawan is null), 26 Genre values. Local 26 track positions/titles follow the user report; durations are simulated from mora, English Apple genres simulated from the Japanese data. No search or network calls; track_meta remained empty until explicit save.
- Regression verifies linked product priority over a different session candidate, association reopening and switching, pending unlink, Organizer reuse/refresh and rejection of unindexed groups. Python compilation passed. Actual local file durations/tags, online provider requests, mounted Vue and Vite production build not verified.

## v0.1.170

- Python unittest discovery: 302 tests, 267 passed, 35 skipped. Node tests (`tests/*.mjs` and `frontend/tests/*.test.js`): 300/300 passed. Album metadata frontend script tests: 24/24; association SQLite tests: 2/2.
- Start with Apple-only saved identifiers, explicitly associate mora and Qobuz, restart the library/service, and verify all three links in context and batch preflight. Confirm normal metadata saving preserves the links, invalid association is rejected and unlink affects only its provider. Online candidate requests are mocked; no search is invoked by batch preflight.
- Explicit association commits only the identifier, not the album/track editing drafts. Failed commit does not emit success; missing association prompt is shown only in the association panel opened by one-click acquisition. Linked-only action stays in that panel. Vue script tests use mocked component dependencies; production build, real browser mounting and live catalog/API integration are not verified.

## v0.1.171

- Track-tab batch requests use the same scoped field list for preflight and acquisition; only mora and Apple are required. The album tab retains full acquisition. Scoped linked-only retry and draft-only track application pass frontend regression tests.
- Python: 303 tests, 268 passed and 35 skipped. Node: 301/301 passed. Focused track metadata: 19/19; album editor: 25/25. Python compileall and Vue script syntax passed. No actual Vite build, mounted browser or live platform requests were performed.

## v0.1.172

- Python: 306 tests, 271 passed, 35 skipped; Node: 303/303. Python compileall and changed Vue script syntax passed. Existing platform association and scoped batch acquisition tests still pass.
- Derived genre index: exact Vorbis fields, independent album/track overrides, casefolded identities, display spelling, pagination, availability, album moves, deletion, rollback and initial installation against an existing indexed database. Track Credits covers strict ALBUMARTIST, Composer, Lyricist and album copyright precedence; no legacy alias fallback.
- Static Chromium layout check at 260, 390, 700 and 1000 px using the genre and credit CSS: equal tile heights and no horizontal overflow. This does not mount Vue. Production Vite build, Flask HTTP integration and actual device testing were not run because dependencies/deployment are unavailable.

## v0.1.173

- Python: 307 tests, 272 passed and 35 skipped. Track metadata: 20/20. Node: 303/303. Python compileall passed.
- Actual user-provided flowering Japanese Apple response: with simulated local positions and durations from the response, all ten tracks match after normalizing reported title suffixes (previously 7/10 even with matching ISRC). English genre values simulated. Synthetic mora cases cover duplicate, omitted and full-width secret-track suffixes; real mora flowering response and actual local tags/timings were not supplied. Position mismatch, missing duration, ISRC conflict, duration mismatch, different recording version and duplicate candidates remain rejected.
- Existing association, scoped acquisition, effective metadata, genre index and playback tests pass. No frontend changes, schema changes or live API/browser testing.

## v0.1.174

- Python unittest discovery: 307 tests, 272 passed, 35 skipped. Node: 304/304, including 27 metadata editor script tests. Python compileall passed.
- Association dialog retains the last successful product per provider across tab changes; save from an existing or empty tab submits all changed links together. Cancel does not write identifiers; a failed request preserves the local selections for retry. Unlink remains a single-provider operation. Unconfirmed association previews no longer overwrite the outer field preview cache.
- SQLite regression commits mora and Qobuz together on an Apple-only album, restarts the library, confirms all three links, verifies rollback when one submitted reference is invalid, and checks that the outer metadata save and single-provider unlink preserve other identifiers. Canonical Apple product reference is returned by the actual catalog fetch path.
- Production Vite build, mounted Vue browser interaction and live provider requests were not run.

## v0.1.175

- Python unittest discovery: 307 tests, 272 passed and 35 skipped. Node: 304/304, including 27 metadata editor script tests. Python compileall passed.
- Partial associations proceed without a dialog: Apple-only acquisition, missing Qobuz Description fallback, mora-only track acquisition, missing fixed providers, pending unlink, and provider error isolation. No automatic search or metadata persistence. Only an entirely unlinked acquisition scope opens the association dialog; saving a relevant association resumes that scope, while manual association and unrelated providers do not trigger acquisition.
- Production Vite build, mounted Vue browser interaction and live provider requests were not run.

## v0.1.176

- Python 全量 308 项：273 通过、35 跳过；Node 全量 304/304。Track Meta 21 项、商品关联 2 项和前端元数据编辑 27 项专项通过。
- Aimer《BEST SELECTION "blanc"》附件 Qobuz 第 3 首，时长 362 秒；以模拟 Apple 曲名波浪线及 ISRC 差异复现位置匹配，已通过。真实 Apple 商品响应和本地 FLAC 时长尚未取得。此前 flowering、egomaniac feedback 的响应字段回归、mora 连续曲号、重复位置及超出时长容差验证通过。
- 专辑与曲目获取范围隔离，部分关联、失败提示、关联后继续、禁止自动保存、无外置 Genre/Composer 时编辑框为空、Effective Metadata 原有读取逻辑回归通过。
- 正式 Vite 构建、Vue 浏览器挂载、真实在线请求未验证。

## v0.1.177

- Python 全量 309 项：274 通过、35 跳过；Node 全量 306/306（元数据编辑专项 29/29，Track Meta 专项 22/22）。
- Composer、Lyricist、Track Genre 初始标签预览、成功覆盖、未匹配、缺字段、缺失平台、单项确认、全空响应及未勾选有效候选均经过测试。明确空数组保存后再次读取仍为空，原始标签不变；移除覆盖恢复标签。预览和获取不自动写库。
- 本包合并 v0.1.176 的位置匹配及页签范围改动，直接覆盖 v0.1.175；Album Genre 保持仅显示外置值。无数据库迁移。
- 正式 Vite 构建、Vue 浏览器挂载、真实在线请求未验证。


## v0.1.178 Composer browsing and shared artist cards

- Python: 311 tests, 276 passed, 35 skipped. New composer index tests verify case-normalized identity reuse, distinct performer/composer relationships, shared configured artwork without album fallback, strict Vorbis/overlay reading, explicit empty values, availability, favorites, random playback, and restart.
- Node: 307/307 passed, including shared detail route and composer-only track filtering, existing artist and search behaviors, navigation, credits links. All Vue script blocks passed Node syntax checks.
- Chromium static CSS validation: both themes at 260, 390, 700, 1000 and 1460 px, transparent frameless cards, circular avatars and no horizontal overflow. This validates layout CSS, not mounted Vue interaction.
- Existing source baseline reconstructed from the original archive and effective patches through v177; 297 files byte-identical. Incremental ZIP CRC and overlay equivalence verified. No deleted files or standalone migrations.
- Production Vite build, full mounted Vue interaction and Flask HTTP E2E remain unverified: dependencies unavailable in this environment.

## v0.1.179 Shared people grid spacing

- Node full suite: 307/307 passed.
- Chromium static CSS with actual shared grid and card styles: desktop content widths 260, 390, 700, 980, 1100, 1460 and 2000 px yield 1, 2, 4, 6, 6, 6 and 6 columns; mobile 260 and 390 px yield 2 and 3 columns. Circular avatars and no grid overflow at tested widths.
- All 299 baseline files verified against original source plus effective patches through v178. No template, script, backend or schema changes. Production Vite build and mounted application not tested.

## v0.1.180 Independent composer pins and quantity sorting

- Python: 312 tests, 277 passed, 35 skipped; composer role pin isolation, old database initialization, restart, detail/list/filter consistency, distinct album counts and available composed-track counts verified. Existing artist pins and artwork remain intact.
- Node: 307/307 passed; shared card/detail actions select the role-specific pin API; both list sort options and independently saved browser preferences verified. Modified Vue script blocks and Python syntax checked.
- Baseline: 299 files byte-identical to original source plus effective patches through v179. Incremental ZIP CRC and overlay equivalence checked. New table automatically created on startup; no migration script or deletions.
- Production Vite build, mounted Vue and Flask HTTP integration remain unverified (dependencies unavailable).

## v0.1.181 Manual catalog source selection

- Two new regressions reproduced unexpected automatic source jumps on v180. Both pass after the fix: explicit tab selection stays active for missing fields, cached and refreshed products; initial automatic fallback remains ordered.
- Node: 309/309 passed (31 metadata editor tests); changed Vue script syntax checked with Node. Backend unchanged; Python suite not rerun. Production Vite build, mounted browser and live provider requests not tested.

## v0.1.182 Album favorites

- Python: 314 tests, 278 passed, 36 skipped (including Flask API tests). Verified independent track/album favorites, idempotence, search/sort/pagination, temporary unavailability, restart, and full album relocation with rollback.
- Node: 311/311 passed. Store persistence response, duplicate request guard, failure handling, independent list preference and album detail track filter tested.
- Chromium: actual shared CSS with static album action markup, both themes at 260/320/390/740/1000px; heart 36×34px, filled accent and no action overflow.
- Baseline: 299 files byte-identical to original source plus effective patches through v181. Incremental ZIP CRC and overlay checked. Automatic table creation, no standalone migration or deletion. Production Vite build, mounted Vue and Flask HTTP integration not verified (dependencies unavailable).

## v0.1.183 Disc-local and release-wide track numbering

- Regression using the 14 song IDs, names, disc/track positions, ISRCs and durations supplied for Apple product 1862907111 (rye): v182 matches 7/14, normalized positions match 14/14. Local durations are simulated using the Apple durations; English genre response is simulated. Actual local file metadata and live requests are not verified.
- Verified both numbering directions, reordered responses, title changes, duration conflicts, duplicate candidates, incomplete numbering, mora continuous numbering with missing disc fields, and actual single-field/batch service paths using mocked catalog responses. No track metadata is saved by acquisition.
- Python: 315 tests, 279 passed, 36 skipped. Node: 311/311 passed. Changed Python files compile. No frontend or schema changes.
- Baseline: 299 files byte-identical to original source plus effective patches through v182 and existing deletions. Incremental ZIP CRC and overlay equivalence checked. Production Vite build, Vue mount and live provider/Flask HTTP integration not verified.

## v0.1.184 Shared credit spaced-slash boundary

- Regression with protected `MYTH & ROID`: old code splits `MYTH & ROID / TK` into `MYTH` and `ROID / TK`; the shared splitter now returns `MYTH & ROID` and `TK`. Both Composer and Lyricist paths tested using Vorbis tag and simulated mora response; reversed ordering, standalone protected name, `AC/DC`, and explicit structured lists covered. The user's actual protection configuration, raw tags and saved overlay have not been inspected.
- Python: 316 tests, 280 passed, 36 skipped; Track Meta 24/24 passed. Node: 311/311 passed. Changed Python files compile. No frontend, schema or source-policy change; saved overlays are not rewritten.
- Baseline: 299 files byte-identical to original source plus effective patches through v183 and existing deletions. Incremental ZIP CRC and overlay equivalence checked. Live provider/Flask HTTP integration not verified.

## v0.1.185 Unspaced credit slash and playback history

- Shared Composer/Lyricist splitter: `トミタカズキ/Diggy-MO'` yields two names; spaced and asymmetric slashes, repeated delimiters, structured lists, protected `MYTH & ROID` and configured `AC/DC` pass. Names containing literal slashes require protected-name configuration for scalar strings. Actual tag and simulated mora matching paths tested; saved overlays remain unchanged.
- Playback context: all 25 tab pairs tested for live and inspected contexts, with entry/exit, different inspected IDs, Queue and library routes retaining Push. Desktop/mobile navigation, playback switcher and player bar use the same predicate via RouterLink replace; native history and explicit preview playback action unchanged. No mounted Vue/browser or production Vite build verification (dependencies unavailable).
- Python: 317 runnable tests, 281 passed, 36 skipped; Track Meta 25/25. Unfiltered discovery additionally reports a pre-existing import error for test_metadata_cache_migration.py because migrate_metadata_cache.py is absent from the supplied v184 source ZIP; reproduced on unchanged v184. Node: 313/313 passed. Changed Python and JS/SFC script syntax checks passed. Live provider, Flask HTTP integration and physical device validation not performed.
- Baseline: v184 ZIP; only changed project files packaged, CRC and overlay equivalence checked. v183 disc numbering and v184 protected-name regression passed. No schema, dependency, data migration or unrelated UI text changes.

## v0.1.186 Cancel individual catalog association selection

- The association dialog can discard the current platform's preview and pending selection independently of saved associations, outer-editor drafts, other platform selections and cached responses. Tests exercise cancellation while busy, preserving search results, excluding canceled products from the save payload, revisiting a canceled tab without auto-loading, disabling save when the last candidate is canceled, and explicitly selecting a replacement. Existing association, unlink, single-field and Organizer tests pass.
- Node: 315/315 passed, including Album Meta 33/33 and the v185 playback-context regressions. Python Track Meta: 25/25 passed, including disc-number matching and protected-name slash splitting. Changed SFC script and test syntax checks pass. Production Vite build attempted but Vite is not installed; real Vue/browser interaction and live provider/HTTP integration were not performed. No full Python rerun for this frontend-only change.
- Baseline: exact v184 source overlaid with the v185 patch. Only five project files changed; incremental ZIP CRC and overlay equivalence verified. Other navigation changes evaluated only. No schema, backend, dependency or unrelated UI text changes.

## v0.1.187 Manual catalog source selection and compact cancel action

- Node: 316/316 passed, including 34/34 album metadata tests. Manual field panels expose all three platforms, retain selection during missing fields, search and refresh, and reject applying unsupported track fields. Previous association cancellation and playback navigation tests remain passing.
- Python: 318 runnable tests, 282 passed and 36 skipped; Metadata Manager 3/3, Track Meta 25/25, Organizer 22/22. The new matrix exercises search and fetch for all 8 field/association contexts across 3 providers, with mocked search/network/cache fixtures. One-click settings, scope and fallback regression tests pass. Unfiltered discovery hits the existing missing standalone `migrate_metadata_cache.py` import; excluded that test module in the final run.
- Changed Python and Vue script syntax checks passed. Headless Chromium static header fixture using actual header markup and CSS: 320/390/800 px, long title, both 28 px icons on one row, no horizontal overflow. This was not a mounted Vue application test.
- Vite build attempted, blocked by missing Vite. No live provider, Flask HTTP or physical device verification. `apply_rch_patch.py` unavailable; independently verify incremental ZIP CRC and byte-for-byte overlay against the current baseline.


## v0.1.188 Extended album and track metadata

- Node 318/318 passed (35 album metadata tests, 5 track information tests); full run includes `tests/*.mjs` and `frontend/tests/*.test.js`.
- Python 320 runnable tests: 284 passed, 36 skipped, zero failures. Album Meta 10/10, Track Meta 26/26, Metadata Manager 3/3. Excluded the pre-existing migration test module requiring the absent `migrate_metadata_cache.py`. Tests exercise all 12 manual field/association contexts across three providers, actual temporary SQLite caches, fixed sources, valid/missing/invalid ISRC, tag precedence over saved overlay, independent album/track copyright, release type mapping and validation, editing without automatic persistence, and old manual navigation behavior.
- Python/JavaScript syntax and incremental ZIP overlay verification executed separately. No live APIs, physical devices, full Vue runtime or production build verification; Vite unavailable. Official apply script not supplied.

## v0.1.189 Metadata Manager batch fill and Arranger

- Node full suite: 321/321 passed. Added page registration, cross-page selection and filters, association entry, preview field selection, subset execution and stop behavior, and preferred manual provider regressions. Tests exercise the extracted page scripts, not a mounted Vue runtime.
- Python: 325 runnable tests, 289 passed, 36 skipped, zero failures. Excluded the pre-existing test_metadata_cache_migration.py module because the supplied baseline does not contain migrate_metadata_cache.py. New temporary-SQLite tests cover cache-only reads (network mocked to fail), existing and explicitly empty fields, effective tags, source policy, exact Qobuz cache validation, no performers parsing, subset writes, stale preview after cache/association changes, and preservation of values saved after preview. Per-album writes are transactional; repeated fill is idempotent.
- Arranger is a separate multi-value Track Meta field with fixed mora source, no automatic fallback. Manual field selection still exposes all three providers and starts with the first configured source. Existing manual association behavior is retained.
- Production Vite build attempted but blocked by missing Vite. No mounted Vue, live platform API, physical-device, large-library performance or real deployment/database verification. Official apply_rch_patch.py not supplied; incremental ZIP CRC and independent byte-for-byte overlay verification used instead.


## v0.1.190 Producer, track release date and grouped batch preview

- Node full suite (`tests/*.mjs`, `frontend/tests/*.test.js`): 323/323 passed. Python: 326 runnable tests, 290 passed, 36 skipped, zero failures; excluded the existing test_metadata_cache_migration.py import failure (missing migrate_metadata_cache.py). Metadata batch fill 6/6, Track Meta 26/26, Metadata Manager 3/3.
- Tests cover fixed source policies, three-provider manual search/fetch, date validation and preserved date precision, independent album/track dates, protected producer tags and saved dates during cache-only fill, no performers parsing, grouped multi-disc preview with duplicate titles, selected fields/counts and unchanged signed write plan. Existing batch fill and association regressions pass.
- Static Chromium layout fixture using the preview markup and CSS in light/dark themes at 320, 390, 800 and 1200 px: no horizontal overflow, scrollable content and visible footer. This fixture is not mounted Vue integration. Production Vite build attempted but blocked by missing Vite. No live provider, full browser integration or physical-device verification.
- No database schema or dependencies changed. Official apply_rch_patch.py not supplied; incremental ZIP validated independently.

## v0.1.191 Mobile metadata batch layout

- Node full suite (`tests/*.mjs`, `frontend/tests/*.test.js`): 323/323 passed, including field section collapse preserving selection and signed preview. Python metadata batch fill: 6/6 passed; no backend changes, full Python suite not rerun.
- Chromium with Vue 3.5.13 runtime compiler, actual MetadataBatchPage setup and template, shared UiCheckbox/UiSelect/UiDialog setup and templates, mocked dispatch, host, cover and icons: light/dark at 320/390/430/740/800/1200 px. Mobile list and preview have no horizontal overflow; checked provider action context, card selection, collapsed scopes and count updates, confirming writes through mocked dispatch, and visible sticky action/footer within the scrollport. Desktop retains the table and expanded field sections.
- Production build attempted; Vite not installed. No full application build, real backend browser integration or physical iOS/Android device verification. Screenshots use mock data and placeholder icons.
- No database, backend, schema or dependency changes. Official apply_rch_patch.py unavailable; incremental ZIP validated independently.

## v0.1.192 Metadata batch diagnostics and compact layout

- Node full suite (`tests/*.mjs`, `frontend/tests/*.test.js`): 324/324 passed. Python: 327 executed, 291 passed, 36 skipped, zero failures/errors; baseline missing `migrate_metadata_cache.py` prevents importing its migration test module, excluded. Batch-fill tests: 7/7 passed, covering missing-field identity and actual provider reasons, fallback order, mixed tag ISRC, protection of saved values and signed subset commits without network requests.
- Frontend state tests cover fillable default, keyword/status tabs, preserved selection, scoped diagnostic grouping, editor saved-overlay loading and refresh on save/close. Chromium with Vue 3.5.13 runtime compilation of actual page, UiCheckbox, UiDialog and AlbumMetaDialog (mocked dispatch/API, host, cover/icons, token/select controls) passed light/dark layout/interaction at 320/390/430/740/800/1200px. Checked no page/dialog horizontal overflow, mobile fixed selection area and action bounds, card selection, details, actual editor load/save and search/status tabs. Screenshots use mock data.
- Production `npm run build` attempted; Vite unavailable. Full application build, live Flask/API browser integration and real devices remain unverified. Official `apply_rch_patch.py` unavailable; patch verified by CRC and independent complete overlay comparison. No schema, dependency or audio-file changes.

## v0.1.193 Metadata batch layout

- Node: 324/324 passed (`node --test tests/*.mjs frontend/tests/*.test.js`). Python batch fill: 7/7 passed (`python -m unittest discover -s tests -p 'test_metadata_batch_fill.py'`).
- Chromium: mounted the page Vue template/script and existing checkbox/dialog/editor with simulated API/dispatch, artwork/icons and app shell; used project theme CSS and header layout without test-only title sizing. Light/dark at 320, 390, 430, 740, 800 and 1200 CSS px all passed. Asserted search height and theme color, clear-button centering, header title and actions fit, card metric/action row separation, checkbox selection, search/filter, settings dispatch, diagnostic preview and editor save. Visually reviewed mobile header/cards and desktop screenshots.
- Vite build attempted: vite not installed. Physical Safari/device and live backend not tested. Backend files unchanged. Official apply_rch_patch.py unavailable.

## v0.1.194 Declarative Metadata Provider

- Python: 329 runnable tests, 293 passed, 36 skipped, zero failures/errors. The baseline `test_metadata_cache_migration.py` cannot import the absent `migrate_metadata_cache.py` and was excluded. Registry tests 2/2; full existing Catalog, Metadata Manager, Organizer, Qobuz and batch-fill tests included. Node: 325/325 passed (`node --test tests/*.mjs frontend/tests/*.test.js`). Python compileall and changed Vue script execution/syntax checks passed.
- Registry fixtures verify the entire approved fourteen-field matrix, explicit roots, unsupported/missing/unavailable results, fixed date/description mapping, English Genre and release-type handler. A real local HTTP server serves a fourth provider registered only by JSON: search with encoded query, fetch, match, associate, cache-only preview and apply, source policy independence, mapping edits against existing cache, rejection of an outdated plan, retained source identity and atomic rejection of an invalid Handler configuration. Network invocation during cache-only fill is forbidden by assertion. Existing match, protected credit name, tag ISRC and saved-field tests pass.
- Chromium used the actual Vue runtime-compiled MetadataBatchPage and AlbumMetaDialog with simulated host, dispatch/API and child controls, light/dark 320/390/430/740/800/1200px. MetadataPanel and UiCheckbox were also mounted with simulated four-provider responses, at 320/390/800px in both themes: unsupported prompt, missing per-track field, failed matching, request timeout, disabled adoption, four tabs and no horizontal body overflow. These are component tests, not full backend browser integration.
- Production build attempted (`npm run build`): vite unavailable. Live external catalog services, full Flask/browser integration and physical devices unverified. The official `apply_rch_patch.py` is unavailable; independent ZIP CRC and overlay verification performed. Existing SQL tables, cache identities and saved fields retained; no audio/sidecar writes or database migration.


## v0.1.195 来源规范、设置页签与标签推荐

- Node 325/325 通过；Python 330 项可运行测试中 294 通过、36 跳过；基线缺少 migrate_metadata_cache.py，相关测试单独排除。
- 验证 source-policy.json 唯一来源顺序、旧 settings.json 不参与读取、有效 profile 更新与预览失效；SQLite 实际持久化带原始标签的 Composer/ISRC 在线覆盖与来源，已保存字段保护及 cache-only 不联网；字段确实缺失可清空，失败与不支持保护原值。
- Chromium 实际 Vue 设置组件与模拟接口，320/390/800px 深浅主题六组通过；同一 Dialog 的三 Tab、Qobuz 未保存输入保留、保存不退出、键盘切换和无横向溢出。
- 正式 Vite 构建缺少 Vite；真实平台 API、完整前后端联调、Safari 真机未验证。未提供 apply_rch_patch.py，独立核验 ZIP 与基线叠加。

## v0.1.196 单一来源规范

- Node 全量 325/325；Python 专项 Metadata Manager 3/3、Provider Registry 2/2、批量补全 10/10、Track Meta 26/26。Python 全量运行超时，未取得最终汇总；旧迁移脚本缺失的测试仍排除。修改模块 Python 语法检查通过。
- 单一扁平配置读写、旧结构拒绝、Provider 能力生成选项、首选平台更新、曲目多来源补全和实际来源保存、Composer/ISRC 标签推荐及数据库持久化测试通过。一次性迁移命令在六种正常配置及一种无效配置上实际验证：保留选择、备份原文件、无效数据时原文件不变。
- 未执行正式 Vite 构建、实际浏览器/真机或真实平台 API 联调。未提供 apply_rch_patch.py；独立 ZIP CRC 与完整基线叠加核验通过。

## v0.1.197 平台并行获取、超时与来源编辑

- Node 全量 329/329 通过（含 4 个新增专项：跨平台并发、30 秒时限及原请求重试与迟到响应隔离、关闭中止全部请求、共享字段顺序与单来源替换/后备编辑）。Python Metadata Manager、Batch Fill、Track Meta、Provider Registry、Organizer 共 63/63 通过，覆盖 v195 标签推荐及持久化、v196 扁平来源与逐曲目 fallback。
- Chromium 使用实际 Vue 组件与模拟 dispatch，320/390/800px 深浅主题，平台关联与设置各六组通过。模拟时钟推进 30 秒，验证其他平台同时完成、实际重试按钮、迟到响应、mora 规格和匹配文案、来源替换/添加/排序/保存、Qobuz Tab 草稿及无横向溢出。检查桌面/手机截图，设置头部和底部操作保持可见。
- mora socket 超时原有 30 秒；新增前台整次查询超时与 AbortSignal，服务端同步网络调用仍按底层请求完成或超时。历史原始响应含 mediaFormatNo、mediaType、productTypeNo，现有样本不足以建立可靠编码映射，保留原规格展示。
- 未执行完整 Python 回归、真实平台 API 或 Safari 真机联调；正式前端构建因缺少 Vite 未完成。正式 apply_rch_patch.py 未提供，使用独立 ZIP CRC 和完整基线叠加校验。

## v0.1.198 元数据默认字段、批量选择及动态来源提示

- Node 全量 331/331 通过，Python Metadata Manager 3/3、Batch Fill 10/10、Track Meta 26/26、Provider Registry 2/2、Album Meta 10/10（51/51）通过。包含真实本地 HTTP 第四平台接入及来源预检、共享字段顺序、六张补全后归零、失败/停止/刷新选择状态。
- Chromium 实际 Vue 组件与模拟接口，390/1200px 深浅主题四组通过：六张成功补全后选中数归零，再选剩余一张计数为一，不可补全行不能加入全选，空表列随四平台变化，Track 初始发行日期及对应获取动作正确。
- 用户审计报告：62 张专辑，2203 字段完全一致、604 Genre 子集、3 历史署名拆分差异、373 手动来源、5 未验证字段；168 条可比较关联中 160 条曲目数一致。仅分析报告，未修改用户数据库。报告商品身份比较包含曲目级与专辑级标识层级差异，不能直接认定错关联。
- 未完成完整 Python 回归、真实部署及 Safari 真机联调；正式 Vite 构建缺少依赖。未提供 apply_rch_patch.py，独立 ZIP CRC 和基线叠加校验。

## v0.1.199 艺术家身份与曲目/专辑生命周期

- Python 可运行回归 338 项：302 通过、36 跳过（原始基线缺失的 `test_metadata_cache_migration` 依赖单独排除）；新增 `test_identity_lifecycle.py` 六项通过，覆盖隐藏身份、头像/展示选择、过期确认、别名归一化、最后一首移除及跨专辑商品关联冲突。
- Node 全量 331/331 通过。修改的五个 Vue 文件 script 语法与 Chromium Vue 模板编译通过。
- 用户上传 SQLite 的隔离副本中 Yuuri 92→優里 535、DAZBEE 48→ダズビー 562 归并预览及确认通过，保留共享头像哈希，Yuuri 展示设置继承；真实图片目录未提供。合成 PNG 验证原图及显示参数。
- Flask 环境、正式 Vite 构建与完整浏览器交互及 Safari 真机未验收。未修改用户数据库、音频、实际配置；无 Schema 迁移。

## v0.1.200 艺术家别名启动修复

- v199 隔离配置复现同名别名启动异常；v200 新增两项测试覆盖原配置直接启动、Unicode 归一化、链式别名、重启、头像和展示设置保留及撤销归并。身份生命周期专项 8/8 通过。Python 可运行回归 340 项，304 通过、36 跳过；原缺失迁移模块的测试仍排除。Node 全量 331/331 通过。Python 修改模块及测试语法通过。
- Flask 未安装，实际 dev.py HTTP 启动及用户实际配置尚未验证。无配置迁移、数据库结构或前端改动。

## v0.1.201 平台商品关联快捷搜索

- Node 全量 333/333 通过，含专辑级关键词、四平台并行搜索、独立结果及错误重试、关闭取消请求、手动保存关联与单字段默认行为回归。Python 全量发现 342 项：305 通过、36 跳过、1 项导入失败（基线已有的 migrate_metadata_cache 模块缺失，原始 v0.1.200 同样复现）。Metadata Manager 专项 4/4 通过，含首曲艺人与专辑艺人不同的测试。Vue script 与新增 Python 测试语法通过。
- 后端实现与 v0.1.200 字节一致；没有新增接口字段、数据库改动或依赖。未完成 Vue 模板编译、Vite 构建、真实浏览器与平台 API 联调（当前无前端依赖）。未提供 apply_rch_patch.py；执行独立增量 ZIP CRC 与基线覆盖逐文件比对。

## v0.1.202 平台商品关联文字链接

- Node 全量 334/334 通过，Metadata Panel 所在专辑元数据专项 44/44 通过；新增静态结构回归确认快捷链接与 Label 同行、无选中态或 Tab 样式，保留平台页签及搜索入口。原有并行查询、独立结果、失败重试、取消请求与手动关联测试通过。Vue script 语法检查通过。
- 生产后端与 v0.1.201、v0.1.200 字节一致，无新增依赖及数据库改动。未安装前端依赖，未完成 Vue 模板编译、Vite 构建及实际浏览器视觉验收。

## v0.1.203 平台商品关联全局搜索位置

- Node 全量 334/334、专辑元数据专项 44/44 通过，Vue script 语法通过。结构回归检查「一键搜索」位于专辑标题行、平台页签之前，单平台输入行仅保留普通搜索；v201 并行搜索及 v202 文字链接回归通过。组件 script 与样式逐字节一致。
- 未安装前端依赖，未执行 Vue 模板编译、Vite 构建或实际浏览器视觉验收；未找到 apply_rch_patch.py，独立检查 ZIP CRC 与完整基线覆盖。

## v0.1.204 平台商品关联标题行按钮尺寸

- Node 全量 334/334、专辑元数据专项 44/44 通过，Vue script 语法检查通过。生产组件仅增加一键搜索按钮专用 class 和对应的局部尺寸样式；script、其他模板、共享 CSS、UI 文案和 README 不变。
- Chromium 使用 Vue 运行时编译实际标题和平台页签模板，加载项目主题及布局 CSS（隔离 DOM，模拟数据，转换 scoped 的 global/deep 选择器）。390/1200px、深浅主题、两组专辑标题共八组验证：原 v200 标题行 20px，v203 为 38px，v204 恢复 20px；一键搜索按钮 16px，平台页签始终 38px。未进行完整 Vite 构建、真实应用/平台 API 或 Safari 验收；未找到 apply_rch_patch.py，使用独立 ZIP CRC 和完整基线覆盖校验。

## v0.1.205 平台商品关联全局文字操作

- Node 全量 334/334、专辑元数据专项 44/44 通过；Vue script 语法通过。仅修改标题行一键搜索的按钮模板及局部 CSS；查询逻辑、原有搜索快捷链接、平台页签、其他模板及共享 CSS 不变。
- Chromium 使用实际 MetadataPanel 模板、Vue 运行时及项目主题 CSS，模拟数据完整渲染弹窗；1200px 深浅主题和 390px 深色三组截图均实际查看。标题行 20px，文字操作 19.5px，平台页签 38px；验证键盘聚焦样式及按钮可点击。取消强制高度及边框。未执行完整应用/Vite 构建、真实平台 API、Safari 联调。未找到 apply_rch_patch.py，使用独立 ZIP CRC 及全基线覆盖验证。

## v0.1.206 完整发行日期

- Python 专项 75/75 通过，覆盖专辑保存、曲目校验、三平台字段提取、缓存补全及 Organizer 年份操作；全量 343 项中 306 通过、36 跳过、1 项因基线缺少 migrate_metadata_cache 模块而无法导入。Node 全量 335/335 通过，包含两处日期 placeholder 和此前平台关联搜索回归。Python AST 与 Vue script 语法检查通过。
- 完整日期统一保存为 YYYY-MM-DD，保留既有完整日期规范化（包括 mora 的斜线及午夜时间）；仅年份、年月、无效日历日期均拒绝。读取用户提供的 SQLite 快照，67 条专辑元数据及 630 条曲目元数据中没有仅年份的发行日期；未修改数据库。未进行完整 Vite 构建（缺前端依赖）及在线平台联调。

## v0.1.207 已补全筛选

- Node 全量 336/336、批量元数据补全专项 7/7 通过，覆盖 Album/Track 单独及合计可补全数量、零值、不同缓存状态、关键词过滤、零值记录不可选、既有选择保留及刷新后分类更新。Python 批量补全专项 10/10 通过；Vue script 语法检查通过。
- 生产改动仅限批量补全页签筛选及其无障碍标签，复用现有 counts 和列表刷新。后端、数据库、样式与既有元数据编辑功能不变。未进行 Vite 构建（缺少前端依赖）或实际浏览器联调；未找到 apply_rch_patch.py，独立检查增量 ZIP CRC 和完整基线覆盖。

## v0.1.208 已补全缓存前置条件

- Node 全量 336/336、批量补全专项 7/7、Python 批量补全专项 10/10 通过，Vue script 语法通过。覆盖未关联、仅关联无缓存、无注册平台、混合平台状态、已有缓存且可补全为零、非零可补全、缓存建立或失效后的分类及计数更新；保留筛选、选择和编辑行为。
- 仅调整已补全的共享筛选条件，复用现有缓存状态，后端、数据库、UI 文案和样式不变。未执行 Vite 构建（缺前端依赖）或实际浏览器联调；未找到 apply_rch_patch.py，独立检查 ZIP CRC 和完整基线覆盖。

## v0.1.209 未缓存筛选

- Node 全量 336/336、批量补全前端专项 7/7、Python 批量补全专项 10/10 通过；Vue script 语法通过。覆盖已缓存与未缓存互补、未关联、仅关联无缓存、混合平台状态、无平台、关键词、选择及刷新后缓存建立和失效时的分类。保留已补全的缓存前置条件和零值判断。
- Chromium 使用实际页签结构和组件 CSS、模拟数量，在 320/390/740/1200px 视口验证五个页签同一行、等高且无溢出；移动端标签与数量上下排列。未执行完整应用浏览器联调、Vite 构建（缺前端依赖）。未找到 apply_rch_patch.py，独立执行 ZIP CRC 和完整基线覆盖校验。

## v0.1.210 OTOTOY 手动简介来源

- 最终 Python 全量发现 348 项：311 通过、36 跳过、1 项导入失败（`migrate_metadata_cache` 模块缺失，在原 v0.1.209 基线上独立复现）。Provider Registry 专项 8/8（含 5 个 OTOTOY 新测试）、Metadata Manager 4/4、Batch Fill 10/10、Organizer 22/22。Python 编译检查通过。Node 全量 337/337，通过新增的小窗口主动选择及来源标记/identifier 保存回归。前端完整 Vite 构建无法执行（当前环境未安装 Vite）；未进行浏览器真实应用联调。
- 使用用户提供的 HAR 响应离线回放 gzip 搜索，准确区分鹿乃BEST 的 1137722（24bit/96kHz）和 1137723（16bit/44.1kHz），各 15 首。用户实测曲目 JSON 的 1266083（1 首）和 1137723（15 首）在模拟 OG 响应下经实际 Provider 提取通过。测试覆盖 Referer、gzip、空结果、异常搜索响应、Head 分段读取、重复 OG 属性、SEO 前缀及 HTML 实体、简介为空、商品 ID 与曲目完整性验证、缓存复用。当前环境无法解析 ototoy.jp；本次集成的实际在线请求需在用户环境验收。
- 自动隔离：原三平台预制配置及 source-policy.json 字节一致；仅手动 Provider 不出现在来源规范、商品关联、一键搜索、Organizer 或批量补全平台状态，直接调用不允许的入口被拒绝。手工编辑来源规范仍不能触发自动获取。仅有 OTOTOY identifier 和缓存的专辑在批量补全中仍属未缓存；普通平台简介为空也不会自动回退 OTOTOY。手动采用简介后仅保存 Description 和 provenance/商品 ID，其他字段不映射；缓存仅包含 OG 与原生曲目 JSON，不保存 HTML。停用、删除已安装配置及隔离目录中移除两个平台文件均通过验证，已保存数据保留。

## v0.1.211 Provider 业务角色

- Python Provider Registry / Metadata Manager / Batch Fill / Organizer 专项 45/45 通过；覆盖默认核心角色、补充来源字段可见性、来源规范及自动回退隔离、批量缓存分类、商品关联与保存来源、旧安装配置角色转换及停用状态保留、重复加载幂等、非法及冲突角色拒绝。Python 全量测试本轮超时，未取得最终统计（运行过程中已有一项错误），不计为通过。
- Node 项目测试 308/308、frontend/tests 29/29，共 337/337；变更 Python 文件 AST、JavaScript 与 Vue script 语法检查通过。原三平台预制配置、默认来源规范、OTOTOY 请求/映射 Handler 不变；未执行完整 Vite 构建（依赖未安装）、浏览器联调及在线平台测试。
- 后端以 ProviderRole 枚举作为内部角色定义，前端以共享冻结枚举及判断函数消费 API 角色；旧声明仅在已安装配置加载时转换，写回后执行统一新标准。未找到 apply_rch_patch.py，采用原始基线及连续补丁重建、ZIP CRC 与逐文件覆盖比对验证。

## v0.1.212 Partial 筛选

- Python Batch Fill / Provider Registry / Metadata Manager / Organizer 专项 47/47 通过（Batch Fill 12/12）；Node 项目测试 309/309、frontend/tests 29/29，共 338/338。覆盖本地少于、等于、多于远程，多个来源总数冲突，缺少有效缓存、Apple 未完整加载、补充来源隔离、重新扫描及列表刷新、原筛选和选择行为；只读列表不发起网络请求或改写数据库。
- Python AST、Vue script 语法检查通过。Chromium 使用实际页签 CSS 和模拟计数，在 320/360/390/740/1200px 检查六个页签同排、等高、无溢出（独立布局测试，非完整应用）。Vite 构建已尝试，因缺少 Vite 未完成；未进行完整浏览器联调。未找到 apply_rch_patch.py，使用完整基线和连续补丁重建、ZIP CRC 和逐文件覆盖比对验证。

## v0.1.213 ISRC 不一致筛选

- Python Batch Fill / Provider Registry / Metadata Manager / Organizer / Track Meta 专项 74/74；Node 项目 310/310、frontend/tests 29/29，共 339/339 通过。覆盖普通标签、mora UUID 优先、大小写及连字符归一化、缺失/无效/歧义值、已保存值而非远程候选、无关联专辑、多个冲突曲目、修改后刷新及原 Partial/Provider Role 行为；数据库快照比较及网络 mock 确认列表只读且不新增请求。
- Python AST、Vue script 语法检查通过。Chromium 独立页签布局使用实际 CSS，在 320/360/390/740/741/900/1200px 下验证七个页签同排、数量对齐及无溢出；不是完整应用联调。Vite 构建因缺 Vite 未完成。未找到 apply_rch_patch.py，采用完整基线和增量覆盖比对及 ZIP CRC 验证。

## v0.1.214

- Python: 76/76 passed (`PYTHONPATH=.:tests python3 -m unittest test_track_meta test_metadata_manager test_metadata_batch_fill test_organizer test_provider_registry`). Tests cover Apple/Qobuz product previews across fields, mora UUID precedence, valid/absent/ambiguous ISRC, unmatched recordings, Organizer unindexed FLAC, Partial and stored ISRC mismatch regressions.
- Node: 340/340 passed (`node --test tests/*.mjs frontend/tests/*.test.js`), including shared product acceptance, multi-provider association confirmation, cancellation and Organizer year selection. Python and Vue script syntax passed.
- Production Vite build blocked by missing Vite; no live provider or browser integration test performed.

## v0.1.215

- Node full suite 341/341 passed; shared product preview and confirmation, Partial and ISRC mismatch regression tests included. Vue script syntax passed.
- Chromium isolated layout test with actual shared component CSS and sample tracks: 320/360/390/540/541/768/1200px, right-aligned ISRC, row/column spacing, ordered numbering, long title wrapping and no horizontal overflow. Production Vite build blocked by missing Vite. No full application browser test.

## v0.1.216

- Python targeted suite: 78/78 passed (`PYTHONPATH=.:tests python3 -m unittest test_track_meta test_metadata_manager test_metadata_batch_fill test_organizer test_provider_registry test_metadata_associations`). Apple/Qobuz conflict, matching values, missing local tag, mora UUID precedence, both interactive scopes and cache-only regressions covered; non-fatal socket ResourceWarning observed.
- Node full suite: 342/342 passed (`node --test tests/*.mjs frontend/tests/*.test.js`). Both one-click scopes wait for the shared confirmation; cancel preserves draft, confirm adopts, no conflict proceeds. Manual association, field and Organizer acceptance and aligned track list regressions pass.
- Python and Vue script/JS syntax passed. Vite unavailable (`vite: not found`); application browser integration not run.

## v0.1.217

- Python targeted suite: 92/92 passed (`PYTHONPATH=.:tests python3 -m unittest test_metadata_batch_fill test_album_meta test_metadata_manager test_track_meta test_organizer test_provider_registry test_metadata_associations`). Covers Apple Music and Qobuz cached product conflicts, mora UUID precedence, equal/missing values, selected provider filtering, signed preview invalidation, unconfirmed write rejection, atomic album/track overlay deletion including unavailable tracks, and preservation of unrelated albums and saved associations. Non-fatal socket ResourceWarning observed.
- Node full suite: 344/344 passed (`node --test tests/*.mjs frontend/tests/*.test.js`). Batch preview/confirm/cancel and deferred clear/save, shared product acceptance and previous ISRC layout/confirmation regressions pass.
- Python and changed Vue script/JS syntax checks passed. Chromium isolated toolbar markup with project CSS verified at 320/360/390/540/768/1200px: acquisition and clear controls remain side by side with no toolbar overflow. Production Vite build and full app browser integration not performed; Vite not installed. Full Python suite not run.

## v0.1.218

- Node 全量 345/345 通过，包括标准编辑器在无扩展时编辑、按当前页签清空、保留另一页签草稿及待保存关联；实际扩展 Host 执行、确认、取消、加载失败重试、关闭、Abort 与退出会话；单项、批量获取及现有 ISRC/Partial 筛选回归。
- Python 专项 93/93 通过，包括专辑与曲目外置元数据独立清空、事务回滚和商品关联保留；本轮未改变后端生产代码。
- 修改后的 JS 与 Vue script 语法检查通过。Vite 正式构建执行时报 `vite: not found`，未完成真实应用浏览器联调。

## v0.1.219

- Python 相关专项 97/97 通过：标准映射 Handler、无 matching ISRC 路径、缓存附加资源、自由注册 Provider 及角色隔离；平台间检查独立于本地标签、已保存值和来源优先级；两类冲突去重、无效值、时长不匹配及诊断只读。包含 v217 批量确认及 v218 清空作用域回归。
- Node 全量 346/346 通过：二级筛选及专辑去重统计、现有明细入口、共享确认及标准编辑器边界回归。Python 与修改后的 Vue script 语法检查通过。
- Chromium 独立渲染新筛选和诊断明细结构与实际组件 CSS（320/360/390/540/768/1200px），列对齐、无重叠及无横向溢出。正式 Vite 构建执行失败（vite not found），未进行完整应用浏览器联调；未执行 Python 全量测试。

## v0.1.220

- Python 相关专项 99/99 通过（`PYTHONPATH=.:tests python3 -m unittest test_track_meta test_metadata_batch_fill test_album_meta test_metadata_manager test_organizer test_provider_registry test_metadata_associations`）。验证 Composer 与 ISRC 标签推荐值的实际保存、mora UUID 归一化、保留已采纳值及来源、移除覆盖后的回退、批量缺失判定与来源顺序独立；v218 清空作用域与 v219 一致性诊断回归通过。
- Node 全量 349/349 通过（`node --test tests/*.mjs frontend/tests/*.test.js`）。验证当前字段推荐值显式保存、标签来源主动采纳、手动编辑改为自定义、未打开曲目页或保存其他字段不采纳、显式移除及清空不自动回填，以及单项获取与一键获取仍可覆盖已采纳的标签值。
- Python 与修改后的 Vue script 语法检查通过。正式 Vite 构建失败（`vite: not found`），未进行完整应用浏览器联调及 Python 全量测试。

## v0.1.221

- Python 相关专项 142/142 通过：艺术家主创专辑读取已保存发行类别、未设置与清除后的状态、参与专辑及作曲家和通用专辑列表隔离；同时验证 v219 ISRC 诊断与 v220 推荐值持久化。非致命 socket ResourceWarning。
- Node 全量 350/350 通过：0/1/3/10 张专辑与不同覆盖率、同类及混合类别、未分类、三种排序、刷新及切换艺术家状态。Python AST 与 Vue script 语法检查通过。
- Chromium 独立布局测试（使用现有样式及模拟渲染结构，280/320/360/390/540/768/1200px）：开关与排序不重叠，无横向溢出，隐藏开关时排序位置和尺寸不变，分组前后卡片宽度一致。正式 Vite 构建失败（`vite: not found`），未执行完整应用浏览器联调及 Python 全量测试。
