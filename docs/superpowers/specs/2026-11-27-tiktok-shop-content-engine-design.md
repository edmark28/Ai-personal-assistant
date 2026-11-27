# Lyra Studio: TikTok Shop content engine (design)

Date: 2026-11-27 · Status: draft, awaiting owner approval

## Intent and the why

The owner is a TikTok Shop affiliate marketer. Viewers buy through the **yellow basket** (an affiliate
product link attached to each video) inside TikTok. Commissions scale with **how many good product videos
get posted**. The owner has a full-time job and only works on videos around 8 pm, all on their phone:
film the product → edit → schedule. **Filming and editing are the bottleneck; editing is the biggest one.**

The one recurring thing viewers say is "is this legit?" plus their own experiences. **Trust is what
converts.**

The goal: a system that runs mostly on its own and turns one short filming session into many finished,
ready-to-post videos, so the owner posts more often with less time. The owner should never need to sit at
the PC.

## Goals

- One ~1-hour filming session per week produces at least a week of posts (target: 3 finished video
  variants per product, ~5–7 products per session).
- The owner's phone time per video drops to roughly: upload clips once, then ~1–2 minutes to save the
  finished video, attach the yellow basket and schedule it in TikTok.
- Every video answers "is this legit?" with real proof from the owner's own footage (unboxing, product
  in use, close-ups, the owner talking).
- Runs unattended on the owner's Windows PC, which is on in the evenings, as part of Lyra.

## Non-goals (v1)

- Auto-posting to TikTok. The yellow basket can only be attached in the TikTok app, so posting stays
  manual by design.
- Product research / picking winning products (TikTok Shop has no affiliate API we can use; possible v2).
- Performance analytics loop (Lyra already reads video stats via `lyra/tools/social.py`; possible v2).
- Background music. Trending sounds are added in the TikTok app, which also avoids licensing issues.
- A cloud server. The PC does the work; revisit only if the PC stops being on at night.

## Anti-goals (a failure even if it "works")

- Fully AI-generated product videos, AI avatars, or synthetic footage. These risk TikTok Shop penalties and
  destroy the trust viewers are asking for.
- Invented claims: fake reviews, made-up stats, "sold 10,000 today", fake scarcity. On-screen text may
  only state what is in the owner's own footage, the owner's spoken words, or the owner's product notes.
- Anything that requires the owner to use the PC day to day.
- Videos that all look identical (same hook, same cut). Variants must differ in hook and structure.

## Constraints

- Owner works only on a phone (filming, Drive app, TikTok app).
- Must fit Lyra's existing architecture: Python, FastAPI server, APScheduler background jobs
  (`lyra/scheduler.py`), Claude via `lyra/brain.py`, Google OAuth token in `data/` (`lyra/tools/gcal.py`),
  JSON storage via `lyra/store.py`, HUD alerts via `push_alert`, Twilio texts via `lyra/tools/phone.py`.
- Windows PC; heavy dependencies must be installable by the existing setup flow
  (`scripts/check_setup.py`, `install_windows_startup.bat`).
- Keep Claude API cost per video low (a few frames per clip, not full video).

## Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | **Batch film once; the PC auto-edits several variants per product**; phone ↔ PC through Google Drive folders | Biggest build; auto-edits look more templated than hand edits | **Chosen.** It attacks editing, the main time sink |
| B | Planning helper only: daily product pick, shot list, hook, script, caption | Small build, keeps the owner's style, but barely touches editing | Rejected as a standalone; its script/caption writing is folded into A |
| C | Fully AI-generated videos, no filming | Zero filming time, but platform penalties and no trust | Rejected (anti-goal) |
| — | Cloud server instead of the PC | Works when the PC is off; small monthly cost | Not needed: the owner confirmed the PC is on at night |

## How it works (owner's view)

1. **Film** on the phone as usual. One folder per product.
2. In the **Google Drive app**, upload the clips into `Lyra Studio/Inbox/<Product name>/`. Optionally add
   a short `notes.txt` (price, key features, why it's legit, anything to say or avoid). Saying notes
   aloud in a talking clip works too.
3. Within ~15 minutes, Lyra on the PC picks the folder up, edits **3 variants**, and puts them in
   `Lyra Studio/Ready/<Product name>/` with a `caption.txt` (post caption + hashtags) for each.
4. The owner gets a **text** (Twilio, if configured) and a HUD alert: "3 videos ready for <Product>".
5. On the phone: open Drive → save the video → TikTok → add trending sound, attach the yellow basket,
   paste the caption, schedule.

## How it works (system view)

New module `lyra/studio/` (kept separate from the chat tools because it's a pipeline, not a chat tool):

- **`drive.py`**: Google Drive client. Reuses the existing Google OAuth client file; adds the Drive scope
  and stores its own token (`data/google_drive_token.json`) so Calendar keeps working. Creates the
  `Lyra Studio/Inbox` and `Lyra Studio/Ready` folders on first run. Uses the full `drive` scope because
  files the owner uploads from the phone app are not visible under the narrower `drive.file` scope.
- **`watcher.py`**: APScheduler job every 10 minutes. A product folder is "ready" when its newest file is
  older than 10 minutes (the upload has settled). Tracks processed folders in `store` (`studio_state`)
  so nothing is processed twice; a `redo.txt` dropped in a folder forces a re-run.
- **`analyze.py`**: downloads clips to `data/studio/work/<product>/`; uses ffmpeg to read duration,
  extract ~1 keyframe per 2 s (max ~8 per clip), and pull audio; transcribes speech locally with
  `faster-whisper` (small model, CPU) with word timestamps.
- **`plan.py`**: one Claude call with the frames, transcripts and notes returns a structured edit plan for
  N variants (JSON via tool use): hook line, ordered segments (clip, in/out seconds), on-screen text per
  segment, subtitle source, post caption, hashtags. The system prompt enforces the honesty rules
  (anti-goals above) and the TikTok Shop style: hook in the first 1–2 s, product visible early, "legit"
  proof (unboxing/close-up/in use), end with a nudge to tap the yellow basket. Each variant uses a
  different hook angle (e.g. problem → solution, "is it legit? let's test it", quick unboxing reveal).
- **`render.py`**: ffmpeg only. Normalizes to 1080×1920 30 fps (blur-pad if not vertical), trims and
  concatenates segments, keeps original audio, burns in the hook text and word-level subtitles (ASS
  file), target length 15–35 s. Exports H.264/AAC MP4.
- **`deliver.py`**: uploads the MP4 and `caption.txt` to `Ready/<product>/`, calls `push_alert`, sends
  one Twilio text per product, and deletes local work files older than 7 days.
- **Lyra voice/chat hooks** (small): tools `studio_status` ("Lyra, any videos ready?") and
  `studio_redo` ("redo the shorter version of the blender").
- **Setup**: `scripts/drive_auth.py` (one-time Drive link), `check_setup.py` checks for ffmpeg and
  `faster-whisper`; README section "Lyra Studio".

Failures (bad clip, Claude error, ffmpeg error) produce a HUD alert and a text naming the product, and the
folder is retried once on the next run.

## Visual style: cinematic, modern, clean (owner's direction)

The owner asked for edits that look **cinematic, modern, but clean**. Every effect must make the product
look better; none may draw attention to itself. All of it is done with ffmpeg in `render.py`.

**Use:**
- **Color grade:** one subtle house look (slight contrast lift, gentle warmth, softened highlights,
  light sharpening and denoise). Applied the same way to every clip so the videos look consistent.
- **Stabilization** of handheld phone shots (ffmpeg `vidstab`, two passes).
- **Slow push-ins** (a 3–6% zoom over the shot) on static product and close-up shots, so nothing sits
  still for long.
- **Slow motion** for "hero" moments (pour, reveal, product in use) when the clip was filmed at 60 fps.
- **Transitions:** mostly hard cuts on the rhythm of the speech; at most one or two short (0.2–0.3 s)
  dissolves or soft zoom-through cuts per video.
- **Typography:** one modern bold sans-serif (bundled free font, e.g. Inter or Montserrat), white with a
  soft shadow, generous margins, placed in TikTok's safe area (clear of the caption, buttons and basket).
  The hook appears as a clean title card over the first shot. Subtitles show 2–4 words at a time and
  highlight the word being spoken.
- **Ending:** a clean final shot of the product with a short line pointing to the yellow basket.

**Avoid:** stickers, emojis on video, glitch/shake effects, flashy spinning transitions, colored
outlines, busy multi-color text, letterbox bars, and anything that hides the product.

**Filming tips Lyra sends with the first run** (to give the edit good material): film at 60 fps when the
phone allows, near a window or in soft light, against a plain background, holding each shot 3–5 seconds,
and include one close-up, one in-use shot and one unboxing or reveal per product.

## Decided by the owner

- Product-focused system for their TikTok Shop affiliate business; built once, runs mostly on its own.
- Approach A (batch film, auto-edit) with B's scripting folded in.
- Edit style: cinematic, modern, clean (see Visual style).
- Owner stays on the phone; the PC (on at night) does the processing.

## My calls (owner, please check these)

- **3 variants per product** by default (configurable as `STUDIO_VARIANTS` in `.env`).
- **Language of on-screen text and captions:** follows the language the owner speaks in their clips and
  notes; default set by `STUDIO_LANGUAGE` in `.env` (e.g. English or Taglish).
- **Delivery through Google Drive folders** rather than a custom phone app, because the owner already
  has Drive and it needs nothing new on the phone.
- **No music**; add a trending sound in TikTok.
- Clips go into a Drive folder by hand from the phone (about 30 seconds per product), because Android
  and iOS can't auto-sync camera clips into a specific Drive folder.

## Left to the builder

- Exact Claude prompts, JSON schema of the edit plan, subtitle styling, font choice (bundle a free font).
- Whisper model size vs speed on the owner's PC.
- Test strategy: unit tests for plan validation and ffmpeg command building; one end-to-end test on short
  sample clips with Drive and Claude mocked.

## Success check

After two weeks of use: the owner posts noticeably more product videos per week than before while
spending less evening time, and no video contains a claim that isn't backed by their footage or notes.
