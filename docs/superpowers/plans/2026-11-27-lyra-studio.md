# Lyra Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lyra watches a Google Drive inbox for product clips filmed on the owner's phone, auto-edits 3 cinematic, text-led TikTok Shop videos per product, and drops them (with captions) in a Drive "Ready" folder.

**Architecture:** A new `lyra/studio/` package forms a pipeline: Drive → analyze (ffprobe + keyframes) → plan (one Claude call, structured JSON, honesty-validated) → render (ffmpeg filter graph + ASS text) → deliver (Drive upload, HUD alert, SMS). An APScheduler job in `lyra/scheduler.py` runs it every 10 minutes; two chat tools expose status and redo.

**Tech Stack:** Python 3.11+, ffmpeg/ffprobe (external binary, with libvidstab optional), google-api-python-client (Drive v3), anthropic SDK (already used), APScheduler (already used), pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-tiktok-shop-content-engine-design.md`

## Global Constraints

- Output: H.264/AAC MP4, 1080×1920, 30 fps, total length 12–25 s.
- Variants per product: `STUDIO_VARIANTS` (default 3); each variant has a different hook angle and segment order.
- On-screen text: 3–7 words per line, each line on screen ≥ 1.5 s; one bold sans font (Montserrat Bold, OFL, bundled); white with soft shadow; inside TikTok safe area.
- Honesty: every on-screen factual line must cite a line from the product's notes; with no notes, only visual/descriptive lines (`source: "visual"`) are allowed, never feature/price/performance claims. No invented reviews, stats, or scarcity.
- Style: subtle warm grade, stabilization when available, 3–6% slow push-ins on static shots, 0.5× slow motion only for clips ≥ 50 fps, shots ~1–2 s (hero shots longer), at most 2 soft transitions (0.2–0.3 s) per video. No stickers, emojis, glitch, spins, letterboxing, multi-color text.
- Audio: keep clips' natural sound at volume 0.3; silent track if a clip has none. No music.
- Language of text/captions: `STUDIO_LANGUAGE` (default `English`), overridden by the notes' language.
- Drive layout: `Lyra Studio/Inbox/<Product>/` and `Lyra Studio/Ready/<Product>/`; folder is ready when its newest file is ≥ `STUDIO_SETTLE_MIN` (10) minutes old; poll every `STUDIO_POLL_MIN` (10) minutes.
- Drive token separate from Calendar: `data/google_drive_token.json`, scope `https://www.googleapis.com/auth/drive`.
- Failures: HUD alert + SMS naming the product; retried once on the next run, then marked `failed`.
- Local work dir `data/studio/work/<slug>/`, deleted after 7 days.
- Never require the owner to touch the PC after one-time setup.

## Review Focus

1. **iPhone/Android clips with rotation metadata, landscape or mixed orientation, HEVC `.MOV`.** Expected: every output is upright 1080×1920; landscape is blur-padded, never stretched or sideways. (Test in Task 6.)
2. **Folder still uploading, or containing non-video files** (Google Doc notes, photos, `.txt`, `redo.txt`). Expected: unsettled folders are skipped; photos ignored; Google Doc notes exported as text. (Tests in Tasks 2 and 7.)
3. **Product names with spaces, apostrophes, Filipino characters (ñ), or emoji.** Expected: Drive names kept as-is; local paths and ffmpeg arguments use a safe slug and never break. (Tests in Tasks 1 and 6.)
4. **Claude returns segment times past a clip's end, a total length outside 12–25 s, too few variants, or an unsourced claim.** Expected: plan is repaired (clamp) or rejected and re-requested once; never rendered with an invented claim. (Tests in Task 4.)
5. **Text containing `:`, `,`, `'`, `{`, `\`, or long lines.** Expected: ASS escaping keeps text literal; lines wrap within the safe area. (Test in Task 5.)

---

### Task 1: Config, data models and test scaffold

**Files:**
- Modify: `lyra/config.py` (append a `# --- Lyra Studio` section)
- Modify: `.env.example` (same keys, commented)
- Create: `lyra/studio/__init__.py` (empty), `lyra/studio/models.py`
- Create: `requirements-dev.txt` (`-r requirements.txt`, `pytest>=8`), `tests/__init__.py`, `tests/conftest.py`, `tests/studio/test_models.py`

**Interfaces:**
- Produces in `config`: `STUDIO_VARIANTS: int = 3`, `STUDIO_LANGUAGE: str = "English"`, `STUDIO_POLL_MIN: int = 10`, `STUDIO_SETTLE_MIN: int = 10`, `FFMPEG: str = "ffmpeg"`, `FFPROBE: str = "ffprobe"`, `STUDIO_DIR = DATA_DIR / "studio"`, `ASSETS_DIR = ROOT / "assets"`.
- Produces in `lyra/studio/models.py` (dataclasses):
  - `ClipInfo(path: Path, name: str, duration: float, fps: float, width: int, height: int, rotation: int, has_audio: bool)` with property `is_vertical -> bool` (after applying rotation).
  - `TextLine(text: str, start: float, end: float, source: str)` — `start`/`end` relative to the segment; `source` is a notes line or `"visual"`.
  - `Segment(clip: str, t_in: float, t_out: float, effect: str, text: list[TextLine])` — `effect` ∈ `{"none","push_in","slow_mo"}`; property `out_duration -> float` (doubles for `slow_mo`).
  - `Variant(angle: str, hook: str, segments: list[Segment], caption: str, hashtags: list[str], transitions: list[int])` — `transitions` = indices of segment boundaries that get a soft dissolve; property `duration -> float`.
  - `EditPlan(product: str, variants: list[Variant])`, with `to_dict()` / `from_dict(d)`.
  - `slugify(name: str) -> str` — ASCII-safe, lowercase, `-` separated, max 60 chars, never empty (fallback `"product"`).

- [ ] **Step 1: Write failing tests** in `tests/studio/test_models.py`:
  - `test_slugify_handles_unicode_and_emoji`: `slugify("Señorita's Air Fryer 🔥") == "senoritas-air-fryer"`; `slugify("🔥🔥") == "product"`.
  - `test_slow_mo_doubles_duration`: `Segment("a.mp4", 1.0, 2.5, "slow_mo", []).out_duration == 3.0`.
  - `test_variant_duration_sums_segments`: two segments 1.5 s and 2.0 s (`none`) → `Variant(...).duration == 3.5`.
  - `test_plan_round_trip`: `EditPlan.from_dict(plan.to_dict()) == plan`.
  - `test_clipinfo_rotation_vertical`: `ClipInfo(..., width=1920, height=1080, rotation=90, ...).is_vertical is True`.
  - `tests/conftest.py`: fixture `ffmpeg_available` that skips when `shutil.which(config.FFMPEG)` is None; fixture `tmp_data(monkeypatch, tmp_path)` that points `config.DATA_DIR` and `config.STUDIO_DIR` at `tmp_path`.
- [ ] **Step 2:** Run `pytest tests/studio/test_models.py -v` → FAIL (module not found).
- [ ] **Step 3:** Implement config values and `models.py` per Interfaces (`slugify` via `unicodedata.normalize("NFKD")` then strip non `[a-z0-9]`).
- [ ] **Step 4:** Run `pytest tests/studio/test_models.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(studio): config and data models`.

### Task 2: Google Drive client

**Files:**
- Create: `lyra/studio/drive.py`, `scripts/drive_auth.py`
- Test: `tests/studio/test_drive.py`

**Interfaces:**
- Consumes: `config.DATA_DIR`; the existing OAuth client file `data/google_credentials.json` (`gcal.CLIENT_FILE`).
- Produces:
  - `SCOPES = ["https://www.googleapis.com/auth/drive"]`, `TOKEN_FILE = DATA_DIR / "google_drive_token.json"`
  - `configured() -> bool`, `authorize() -> None` (same pattern as `gcal.authorize`)
  - `class Drive(service=None)` — `service` injectable for tests; default builds `drive v3` from the token, refreshing like `gcal._service`.
    - `ensure_layout() -> dict[str, str]` → `{"root","inbox","ready"}` folder ids, creating missing ones; cached in `store` key `studio_drive_ids`.
    - `product_folders() -> list[dict]` → `[{"id","name","newest_modified": float}]` for direct child folders of Inbox (newest = max `modifiedTime` of children, epoch seconds).
    - `list_files(folder_id: str) -> list[dict]` → `[{"id","name","mimeType","modifiedTime"}]`
    - `download(file_id: str, dest: Path) -> Path`
    - `read_notes(folder_id: str) -> str` — concatenates every `.txt` file and every Google Doc (exported as `text/plain`) except `redo.txt`; `""` if none.
    - `ready_folder(product: str) -> str` (creates `Ready/<product>` if missing)
    - `upload(path: Path, folder_id: str, mime: str) -> str`
    - `delete(file_id: str) -> None`
  - Module constants: `VIDEO_MIMES` = mimeTypes starting with `video/`; `REDO_NAME = "redo.txt"`.
- `scripts/drive_auth.py`: mirrors `scripts/google_auth.py`; tells the user to enable the Google Drive API on the same Cloud project, runs `authorize()`, then `Drive().ensure_layout()` and prints "Drive linked. Upload clips to Lyra Studio/Inbox/<product name>/ from your phone."

- [ ] **Step 1: Write failing tests** using a `FakeService` (in-memory dict of files with `parents`, `mimeType`, `modifiedTime`, `content`, implementing the `files().list/create/get_media/export_media/delete().execute()` chain the code uses):
  - `test_ensure_layout_creates_once`: two calls create exactly 3 folders total.
  - `test_product_folders_reports_newest_child_time`: folder with children modified at T1<T2 → `newest_modified == T2`.
  - `test_read_notes_merges_txt_and_google_doc_skips_redo`: `notes.txt` "Sealed box", Google Doc "Used 2 weeks", `redo.txt` "x" → result contains both lines and not "x".
  - `test_read_notes_empty_when_only_videos` → `""`.
- [ ] **Step 2:** `pytest tests/studio/test_drive.py -v` → FAIL.
- [ ] **Step 3:** Implement `drive.py` per Interfaces. Queries use `'<id>' in parents and trashed = false`, `fields="files(id,name,mimeType,modifiedTime)"`, paginate with `pageToken`. Downloads via `MediaIoBaseDownload`; uploads via `MediaFileUpload(resumable=True)`.
- [ ] **Step 4:** `pytest tests/studio/test_drive.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(studio): Google Drive client and auth script`.

### Task 3: Clip analysis (probe + keyframes)

**Files:**
- Create: `lyra/studio/analyze.py`
- Test: `tests/studio/test_analyze.py`

**Interfaces:**
- Consumes: `ClipInfo`, `config.FFMPEG/FFPROBE`.
- Produces:
  - `probe(path: Path) -> ClipInfo` — via `ffprobe -show_streams -show_format -of json`; fps from `avg_frame_rate`; rotation from stream side data `rotation` or tag `rotate`, normalized to {0,90,180,270}; raises `ValueError` if no video stream.
  - `keyframes(clip: ClipInfo, out_dir: Path, every: float = 2.0, max_frames: int = 8, width: int = 512) -> list[tuple[float, Path]]` — JPEG frames at evenly spaced timestamps (`every` s apart, capped at `max_frames`, always at least 1), auto-rotated, returns `(timestamp, path)`.
  - `has_vidstab() -> bool` — `ffmpeg -filters` contains `vidstabdetect` (cached).
- Test fixture helper (in `tests/studio/media.py`): `make_clip(path, seconds, w, h, fps, audio=True, rotate=0) -> Path` using `ffmpeg -f lavfi -i testsrc2=...` (+ `sine` audio, `-metadata:s:v rotate=` / `-display_rotation`).

- [ ] **Step 1: Write failing tests** (all use `ffmpeg_available`):
  - `test_probe_reads_basic_fields`: 3 s, 720×1280, 60 fps, audio → `duration≈3.0 (±0.1)`, `fps==60`, `has_audio`, `is_vertical`.
  - `test_probe_detects_no_audio`: `audio=False` → `has_audio is False`.
  - `test_probe_landscape_rotated_is_vertical`: 1280×720 with rotate 90 → `is_vertical`.
  - `test_keyframes_count_and_cap`: 20 s clip → 8 frames; 1 s clip → 1 frame; each file exists.
  - `test_probe_rejects_non_video`: a `.txt` file → `ValueError`.
- [ ] **Step 2:** `pytest tests/studio/test_analyze.py -v` → FAIL.
- [ ] **Step 3:** Implement per Interfaces (`subprocess.run(..., check=True, capture_output=True)`; pass paths as list args, never shell strings).
- [ ] **Step 4:** `pytest tests/studio/test_analyze.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(studio): clip probing and keyframes`.

### Task 4: Edit planning with Claude (honesty-validated)

**Files:**
- Create: `lyra/studio/plan.py`
- Test: `tests/studio/test_plan.py`

**Interfaces:**
- Consumes: `ClipInfo`, `EditPlan/Variant/Segment/TextLine`, keyframes from Task 3, `brain.client` (`lyra.brain.brain.client`), `config.MODEL`, `config.STUDIO_VARIANTS`, `config.STUDIO_LANGUAGE`.
- Produces:
  - `PLAN_SCHEMA: dict` — JSON schema mirroring `EditPlan.to_dict()` (variants → angle, hook, caption, hashtags, transitions, segments → clip, t_in, t_out, effect enum, text[] → text, start, end, source).
  - `build_messages(product: str, notes: str, clips: list[ClipInfo], frames: dict[str, list[tuple[float, Path]]]) -> list[dict]` — one user message: product name, notes (or "NO NOTES"), per clip its name/duration/fps/orientation followed by its frames as base64 JPEG image blocks labeled `clip @ t s`.
  - `SYSTEM_PROMPT: str` — states every Global Constraint relevant to editing (lengths, text rules, honesty, style, `slow_mo` only for clips with fps ≥ 50, `push_in` for static shots, hook in first 1–2 s, product visible early, at least one "legit" proof shot — unboxing/close-up/in use, final shot + line pointing to the yellow basket, distinct angles e.g. "problem → solution", "is it legit? let's test it", "quick unboxing reveal"), caption + 3–6 hashtags in the target language.
  - `validate(plan: EditPlan, clips: dict[str, ClipInfo], notes: str) -> tuple[EditPlan, list[str]]` — returns repaired plan and a list of unfixable errors:
    - repairs: clamp `t_in/t_out` into `[0, duration]`; drop segments shorter than 0.4 s; downgrade `slow_mo` to `push_in` when clip fps < 50; drop transitions beyond the first 2; drop text lines outside their segment.
    - errors: variant count ≠ `STUDIO_VARIANTS`; duplicate hooks or identical segment order across variants; any variant duration outside 12–25 s; a text line with `source != "visual"` whose source isn't a substring (case/space-insensitive) of `notes`; any text line > 7 words or on screen < 1.5 s; unknown clip name.
  - `make_plan(product: str, notes: str, clips: list[ClipInfo], frames: dict, client=None) -> EditPlan` — calls `client.messages.create(model=config.MODEL, max_tokens=16000, system=SYSTEM_PROMPT, messages=..., output_config={"effort": "medium", "format": {"type": "json_schema", "schema": PLAN_SCHEMA}})` like `brain.triage_emails`; validates; on errors makes **one** retry with the error list appended as a follow-up user message; raises `PlanError(errors)` if still invalid or on `stop_reason == "refusal"`.

- [ ] **Step 1: Write failing tests** with a `FakeClient` returning canned JSON:
  - `test_validate_clamps_times_past_clip_end`: `t_out=9` on a 5 s clip → `t_out == 5.0`.
  - `test_validate_downgrades_slow_mo_on_30fps`.
  - `test_validate_rejects_unsourced_claim`: notes "Sealed box", line "Lasts 10 years" with `source="Lasts 10 years"` → error mentions the line.
  - `test_validate_accepts_sourced_claim_case_insensitive`: source "sealed BOX" → no error.
  - `test_validate_rejects_length_out_of_range`: 30 s variant → error; 10 s variant → error.
  - `test_validate_rejects_duplicate_hooks`.
  - `test_validate_rejects_long_or_brief_text`: 8-word line → error; 1.0 s line → error.
  - `test_make_plan_retries_once_then_succeeds`: first response invalid, second valid → returns plan; client called twice; second call contains the first error text.
  - `test_make_plan_raises_after_second_failure` → `PlanError`.
  - `test_build_messages_marks_no_notes`: empty notes → message text contains "NO NOTES".
- [ ] **Step 2:** `pytest tests/studio/test_plan.py -v` → FAIL.
- [ ] **Step 3:** Implement per Interfaces.
- [ ] **Step 4:** `pytest tests/studio/test_plan.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(studio): Claude edit planning with honesty validation`.

### Task 5: Visual style building blocks (filters + text)

**Files:**
- Create: `lyra/studio/style.py`, `assets/fonts/Montserrat-Bold.ttf` + `assets/fonts/OFL.txt`
- Test: `tests/studio/test_style.py`

**Interfaces:**
- Produces (pure functions returning ffmpeg filter strings or file text, no subprocess):
  - Constants: `W, H, FPS = 1080, 1920, 30`; `SAFE = {"left": 90, "right": 150, "top": 260, "bottom": 560}` (right/bottom clear of TikTok buttons, caption and basket); `FONT_NAME = "Montserrat"`, `FONT_FILE = config.ASSETS_DIR / "fonts/Montserrat-Bold.ttf"`.
  - `grade() -> str` — `eq=contrast=1.06:saturation=1.05:gamma=0.98,colorbalance=rm=0.03:bm=-0.03,curves=all='0/0 0.75/0.72 1/0.95',hqdn3d=1.5:1.5:6:6,unsharp=5:5:0.6`.
  - `fit_vertical(clip: ClipInfo) -> str` — vertical: scale/crop to fill 1080×1920; landscape: blurred, darkened full-frame background (`boxblur=30`) with the clip scaled to width 1080 centered on top. Rotation is handled by ffmpeg autorotate (keep it on).
  - `push_in(duration: float, amount: float = 0.05) -> str` — smooth zoom from 1.0 to `1+amount` over `duration` (scale to 1.06× then time-based `crop` centered; no `zoompan` jitter).
  - `slow_mo() -> str` — `setpts=2.0*PTS` (audio for that segment muted: handled in render).
  - `stabilize_detect(trf: Path) -> str` / `stabilize_apply(trf: Path) -> str` — `vidstabdetect=shakiness=5:result=<trf>` / `vidstabtransform=input=<trf>:smoothing=15:zoom=1`.
  - `escape_ass(text: str) -> str` — escape `\`, `{`, `}`, and newlines → `\N`.
  - `wrap(text: str, max_chars: int = 22) -> str` — word-wrap into ≤ 2 lines joined with `\N`.
  - `build_ass(variant: Variant, segment_starts: list[float]) -> str` — full ASS file: styles `Hook` (Montserrat 88, top-third, `MarginV` from `SAFE["top"]`) and `Line` (Montserrat 64, lower-middle above `SAFE["bottom"]`), white `&H00FFFFFF`, shadow 3 with 60% black, no outline color effects; hook from 0.0 to 1.8 s with `\fad(200,200)`; each `TextLine` placed at `segment_starts[i] + start` with `\fad(150,150)`; times formatted `H:MM:SS.cc`.

- [ ] **Step 1: Write failing tests:**
  - `test_escape_ass_keeps_text_literal`: `escape_ass("Hi {x}, a\\b: it's")` contains `\{x\}` and `it's` and no raw `{`.
  - `test_wrap_two_lines_max`: a 40-char sentence → exactly one `\N`; no line > 22 chars unless a single word is longer.
  - `test_build_ass_times_offset_by_segment_start`: line at `start=0.5` in segment starting at 3.0 s → dialogue starts `0:00:03.50`.
  - `test_build_ass_margins_inside_safe_area`: parsed style `MarginL >= 90`, `MarginR >= 150`, `Line` `MarginV >= 560`.
  - `test_build_ass_uses_one_font_white`: every style uses `Montserrat` and primary colour `&H00FFFFFF`.
  - `test_fit_vertical_landscape_uses_blur_pad` / `test_fit_vertical_portrait_has_no_blur`.
- [ ] **Step 2:** `pytest tests/studio/test_style.py -v` → FAIL.
- [ ] **Step 3:** Implement; download Montserrat Bold + OFL from the Google Fonts GitHub repo into `assets/fonts/`.
- [ ] **Step 4:** `pytest tests/studio/test_style.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(studio): cinematic style filters and ASS text`.

### Task 6: Renderer

**Files:**
- Create: `lyra/studio/render.py`
- Test: `tests/studio/test_render.py`

**Interfaces:**
- Consumes: `style.*`, `analyze.has_vidstab`, `ClipInfo`, `Variant`.
- Produces:
  - `render_segment(seg: Segment, clip: ClipInfo, out: Path, work: Path) -> Path` — one intermediate MP4 (1080×1920, 30 fps, AAC 44.1 kHz stereo): trim `t_in..t_out` → stabilize (if `has_vidstab()`) → `fit_vertical` → `grade` → `push_in`/`slow_mo` per `effect`; audio = clip audio at `volume=0.3` (muted for `slow_mo`), or `anullsrc` when `has_audio` is False; `-t` = `seg.out_duration`.
  - `render_variant(variant: Variant, clips: dict[str, ClipInfo], out: Path, work: Path) -> Path` — renders segments, joins them (hard cuts via concat; boundaries in `variant.transitions` use `xfade=transition=fade:duration=0.25` + `acrossfade`), burns `build_ass(...)` with `subtitles=<ass>:fontsdir=<assets/fonts>`, final encode `libx264 -crf 19 -preset medium -pix_fmt yuv420p -movflags +faststart`, `aac 160k`.
  - All work files under `work/` use slug names (`seg-00.mp4`, `v1.ass`), never product names. On Windows, pass the ASS path to the `subtitles` filter with `\` → `/` and `:` escaped as `\:`.

- [ ] **Step 1: Write failing tests** (`ffmpeg_available`; clips from `tests/studio/media.py`):
  - `test_render_variant_output_format`: variant of 3 segments (5 s each from a 1280×720 landscape clip rotated 0, a 720×1280 60 fps clip with `slow_mo`, and a no-audio clip) totaling ~14 s → output probe: 1080×1920, fps 30, `has_audio`, duration within ±0.3 s of `variant.duration` (minus transition overlap).
  - `test_render_rotated_phone_clip_is_upright`: 1920×1080 stream with rotate 90 → output 1080×1920 and the middle frame's top-left pixel region matches the source's expected corner color (testsrc2 corners differ).
  - `test_render_paths_with_unicode_product_dir`: work dir `tmp/Señorita's 🔥/` → renders without error.
  - `test_render_text_with_special_chars`: text line `"It's 50% off: {wow}"` (source visual) renders without ffmpeg error.
- [ ] **Step 2:** `pytest tests/studio/test_render.py -v` → FAIL.
- [ ] **Step 3:** Implement per Interfaces.
- [ ] **Step 4:** `pytest tests/studio/test_render.py -v` → PASS. Then open one output by eye (`data/studio/…/v1.mp4`) and check: upright, warm subtle grade, smooth push-in, text inside safe area, readable.
- [ ] **Step 5:** Commit `feat(studio): ffmpeg renderer`.

### Task 7: Pipeline, delivery and scheduling

**Files:**
- Create: `lyra/studio/watcher.py`, `lyra/studio/deliver.py`
- Modify: `lyra/scheduler.py` (`start()`: add job)
- Test: `tests/studio/test_watcher.py`

**Interfaces:**
- Consumes: `Drive` (Task 2), `analyze` (3), `plan.make_plan/PlanError` (4), `render.render_variant` (6), `store`, `scheduler.push_alert`, `phone.text_me/configured`.
- Produces:
  - `deliver.publish(drive, product: str, videos: list[Path], plan: EditPlan) -> str` — uploads `<Product> - 1.mp4`… and `<Product> - 1 caption.txt` (caption + blank line + hashtags joined with spaces) to `drive.ready_folder(product)`, returns the Ready folder id; replaces same-named files from a previous run.
  - `deliver.notify_ready(product: str, n: int) -> None` — `push_alert(f"{n} videos ready for {product}", "info")` and, if `phone.configured()`, `phone.text_me(f"Lyra: {n} videos ready for {product} in Drive > Lyra Studio > Ready.")`.
  - `deliver.notify_failed(product: str, reason: str, final: bool) -> None` — warn alert + SMS; message says "I'll try again" unless `final`.
  - `deliver.cleanup(work_root: Path, days: int = 7) -> None`.
  - `watcher.FIRST_RUN_TIPS: str` — the spec's filming tips (60 fps, soft light, plain background, hold 3–5 s, close-up + in-use + unboxing per product, add a notes file with features and why it's legit). Sent once (SMS + alert) after the first successful product; flag in `store` `studio_tips_sent`.
  - `watcher.process_product(drive, folder: dict, client=None, redo_note: str = "") -> list[Path]` (passes `redo_note` to `make_plan`; Task 8 adds that parameter, so Task 7 passes it only once it exists) — download videos (skip non-`video/*`), probe (skip & log unreadable clips; raise if none left), keyframes, `read_notes`, `make_plan`, render `STUDIO_VARIANTS` variants, `publish`, `notify_ready`; saves the plan JSON to `work/<slug>/plan.json`.
  - `watcher.run_once(drive=None, now: float | None = None) -> dict` — state in `store` key `studio_state`: `{folder_id: {"status": "done"|"failed"|"retry", "processed_at": float, "attempts": int}}`. For each product folder: skip if `newest_modified > now - STUDIO_SETTLE_MIN*60`; process if new, or if a `redo.txt` exists newer than `processed_at` (read its text, pass it to `process_product(..., redo_note=text)`, then delete `redo.txt`), or status `retry`. On exception: attempts += 1, status `retry` if attempts < 2 else `failed`, `notify_failed`. Then `cleanup`. Returns a summary `{"processed": [...], "failed": [...], "skipped": [...]}`. When called with `drive=None`, does nothing (returns empty summary) if the module-level `drive.configured()` is False; otherwise builds `Drive()`.
  - In `scheduler.start()`: `sched.add_job(watcher.run_once, "interval", minutes=config.STUDIO_POLL_MIN, id="studio", max_instances=1, coalesce=True)` — wrapped so exceptions are logged, not raised.

- [ ] **Step 1: Write failing tests** with fake drive (Task 2's `FakeService`), monkeypatched `make_plan` (returns a fixed valid plan) and `render_variant` (writes a tiny file), `tmp_data`:
  - `test_run_once_skips_unsettled_folder`: newest file 2 min old → in `skipped`, nothing rendered.
  - `test_run_once_processes_settled_folder_once`: two consecutive runs → processed once; Ready folder holds 3 mp4 + 3 caption files.
  - `test_run_once_ignores_photos_and_txt_as_clips`: folder with `img.jpg`, `notes.txt`, `a.mp4` → only `a.mp4` downloaded as a clip.
  - `test_redo_txt_triggers_rerun_and_is_deleted`.
  - `test_failure_retries_once_then_marks_failed`: `make_plan` raises twice → after run 1 status `retry` + SMS says "try again"; after run 2 status `failed`; run 3 doesn't call `make_plan`.
  - `test_first_run_tips_sent_once`.
  - `test_cleanup_removes_old_work_dirs`: dir with mtime 8 days ago removed, 1 day kept.
- [ ] **Step 2:** `pytest tests/studio/test_watcher.py -v` → FAIL.
- [ ] **Step 3:** Implement `deliver.py`, `watcher.py`, scheduler job.
- [ ] **Step 4:** `pytest tests -v` → all PASS.
- [ ] **Step 5:** Commit `feat(studio): watcher pipeline, delivery and scheduling`.

### Task 8: Chat tools, setup checks and docs

**Files:**
- Modify: `lyra/tools/__init__.py` (two `Tool` entries), `scripts/check_setup.py` (Studio section), `README.md` (feature row + "Lyra Studio" section), `.gitignore` (`data/studio/`)
- Create: `lyra/studio/status.py`
- Test: `tests/studio/test_status.py`

**Interfaces:**
- Consumes: `store` `studio_state`, `Drive.product_folders`, `Drive.list_files`.
- Produces:
  - `status.summary() -> dict` → `{"configured": bool, "done": [names], "waiting": [names], "failed": [names]}` (names resolved via `product_folders()`; `waiting` = not yet processed or settling).
  - `status.request_redo(product: str, note: str = "") -> str` — case-insensitive match on Inbox folder name; uploads `redo.txt` containing `note` (e.g. "make it shorter"); returns a spoken confirmation, or "I couldn't find a product called X" listing close names. `plan.build_messages` includes the redo note when present (read via `read_notes`' sibling: pass `redo_note` into `make_plan` → appended as "OWNER FEEDBACK: …"). Add parameter `redo_note: str = ""` to `make_plan` and `build_messages`.
  - Tools: `studio_status` ("Which product videos are ready, waiting or failed in Lyra Studio.") → `status.summary`; `studio_redo` ("Re-edit a product's videos, optionally with feedback like 'make it shorter'.", params `product`, `note`) → `status.request_redo`.
  - `check_setup.py`: `[ OK ]/[FAIL]` for `ffmpeg`/`ffprobe` on PATH (fix: "winget install Gyan.FFmpeg"), `[WARN]` if no `vidstabdetect` ("stabilization will be skipped"), `[WARN]` if `data/google_drive_token.json` missing ("run python scripts/drive_auth.py"), `[FAIL]` if font file missing.
  - README section: one-time setup (enable Drive API, `drive_auth.py`, install ffmpeg), the 5-step phone workflow from the spec, how to write notes, how to ask for a redo, `.env` keys.

- [ ] **Step 1: Write failing tests:**
  - `test_summary_groups_by_state`.
  - `test_request_redo_matches_case_insensitively_and_uploads_note`: Inbox has "Air Fryer"; `request_redo("air fryer", "shorter")` → `redo.txt` with "shorter" uploaded to that folder.
  - `test_request_redo_unknown_product_lists_options`.
  - `test_make_plan_includes_owner_feedback` (in `test_plan.py`): `redo_note="shorter"` → message contains "OWNER FEEDBACK: shorter".
  - `test_tools_registered`: `"studio_status"` and `"studio_redo"` in `lyra.tools.BY_NAME`.
- [ ] **Step 2:** `pytest tests/studio -v` → new tests FAIL.
- [ ] **Step 3:** Implement; update README, `.env.example`, `.gitignore`, `check_setup.py`.
- [ ] **Step 4:** `pytest tests -v` → all PASS; `python scripts/check_setup.py` shows the new Studio section.
- [ ] **Step 5:** Commit `feat(studio): chat tools, setup checks and docs`.

### Task 9: End-to-end check on real-looking footage

**Files:**
- Test: `tests/studio/test_e2e.py` (marked `@pytest.mark.e2e`, skipped unless `ANTHROPIC_API_KEY` set and `LYRA_E2E=1`)

**Interfaces:**
- Consumes: everything above, with the fake Drive and the real Claude API and ffmpeg.

- [ ] **Step 1: Write the test:** three generated clips (a 6 s portrait 60 fps, a 5 s landscape, a 4 s no-audio portrait), notes "Air fryer, 4L basket\nSealed original box\nUsed it for 2 weeks", one run of `run_once` → 3 MP4s in Ready, each 12–25 s, 1080×1920; `plan.json` passes `validate` with zero errors; every non-visual text source is a notes line.
- [ ] **Step 2:** `LYRA_E2E=1 pytest -m e2e -v` → PASS.
- [ ] **Step 3:** Watch the 3 videos; confirm the three hooks differ, the grade is subtle, and text is readable and clear of the bottom-right buttons.
- [ ] **Step 4:** Commit `test(studio): end-to-end check`.
