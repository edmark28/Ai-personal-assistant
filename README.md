# LYRA: your personal AI assistant

**Lyra** is a voice-first personal assistant with a futuristic HUD. You talk to her like a real person.
She checks your mail, location, weather, news, to-dos, finances, PC health and TikTok. She gives you a
daily briefing, and she **phones you** when something important comes up.

> Why "Lyra"? It's the constellation that holds Vega, one of the brightest stars in the night sky. It's short,
> elegant, and easy for speech recognition to pick up as a wake word. Prefer another name? Set
> `ASSISTANT_NAME` in `.env`. Other good picks: **Nova**, **Aria**, **Seren**, **Iris**, **Elara**.

![Lyra HUD](docs/hud-preview.png)

## What she can do

| Feature | How it works |
|---|---|
| 🧠 Conversation | Claude (`claude-opus-5-5`) with a warm, natural persona tuned for speech. Remembers facts about you between conversations. Can search the web for anything else. |
| 🎙️ Push-to-talk | Hold **Space** (or the mic button), speak, release. |
| 🗣️ Wake word | Just say **"Lyra, what's the weather?"**, or "Lyra" and then your question after the chime. |
| 🔊 Her voice | Free, very natural Microsoft neural voice by default (`en-US-AvaMultilingualNeural`). Optional ElevenLabs for an even more human voice. |
| ✉️ Mail | Any IMAP inbox (Gmail, Outlook, Yahoo…): read, summarize, and send (only after you confirm). |
| 📍 Location & ⛅ weather | Device GPS through the browser, with an IP fallback. Forecast from Open-Meteo (no key needed). |
| 📰 News | Any RSS feeds, plus on-demand topics ("Lyra, any news about the PBA?"). |
| ✅ Tasks | A voice-managed to-do list. Click a task in the HUD to complete it. |
| 💰 Finance | Monthly spending, income, budget and categories from a CSV. Log expenses by voice ("I spent 250 on lunch"). |
| 🖥️ PC status | CPU, RAM, disk, GPU, temperatures, battery, network, and top processes. |
| 📅 Google Calendar | "What's my day look like?", "Am I free Thursday at 3?", "Book lunch with Anna tomorrow at 12:30", "Move my dentist to 5pm". The Schedule panel shows a live timeline, and she gives you a spoken heads-up 10 minutes before each event. |
| 🎵 Spotify | "Play Midnight City", "Play my Chill playlist", "Pause", "Skip", "Volume 40", "Queue some Taylor Swift", "Like this song". The HUD has a Now Playing bar with controls, and the music **automatically gets quieter while Lyra talks or while you hold push-to-talk**. |
| 📱 TikTok | Followers (with daily change), likes, and views/likes/comments/shares on recent videos. |
| 🎬 Lyra Studio | Film a product on your phone, drop the clips in Google Drive, and Lyra edits 3 cinematic TikTok Shop videos with on-screen text and captions, then texts you when they're ready. See [Lyra Studio](#lyra-studio-tiktok-shop-video-editor). |
| 📋 Daily briefing | Generated every morning at `DAILY_REPORT_TIME`. Shown in the HUD, readable aloud, and optionally delivered by phone call. |
| 📞 Calls you | Every 10 min she checks for important email (Claude triage plus your VIP senders/keywords), PC trouble and budget overruns. Truly important items get a **phone call** through Twilio. Quiet hours and a cooldown prevent spam. |

## Quick start (Windows / macOS / Linux)

```bash
git clone <this repo> && cd Ai-personal-assistant
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env      # macOS/Linux: cp .env.example .env
# edit .env: at minimum set ANTHROPIC_API_KEY (from https://platform.claude.com)
python run.py
```

The HUD opens at **http://127.0.0.1:8765**. Use **Chrome or Edge**, because voice recognition depends on their
built-in speech engine. Click **"Tap to wake her up"** and allow the microphone and location.

## Start Lyra automatically with Windows

Double-click **`scripts\install_windows_startup.bat`**. It:

- sets up the Python environment if you haven't yet,
- adds a **Startup** shortcut, so Lyra starts quietly in the background whenever you log in. She waits for
  your internet connection, then opens the HUD as a clean full-screen window,
- adds a **"Lyra" icon to your desktop**. Double-click it to open her any time; if she's already running,
  it just brings up the HUD.

| To… | Do this |
|---|---|
| Stop Lyra | double-click `scripts\stop_lyra.bat` |
| Stop her from starting at login | double-click `scripts\uninstall_windows_startup.bat` |
| See what she's doing / errors | open `data\lyra.log` |
| Run in the background without opening the HUD at login | set `OPEN_HUD_ON_START=false` in `.env` |

Browsers only allow microphone and sound after a click, so after login you need one tap on **"Tap to wake her up"**.
Daily briefings, reminders and phone calls work even if you never open the HUD.

## Connecting your accounts (all optional)

**Email (Gmail):** turn on 2-Step Verification, create an app password at
https://myaccount.google.com/apppasswords, then set `MAIL_USER` and `MAIL_PASSWORD`. Lyra opens your
inbox read-only, so checking mail never marks anything as read.

**Phone calls and SMS:** create a Twilio account, buy a number (or use the trial number, which can only call
verified numbers), then set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` and
`MY_PHONE_NUMBER` (E.164 format, e.g. `+639171234567`). Ask "Lyra, call me" to test it.

**Google Calendar:**
1. In the [Google Cloud Console](https://console.cloud.google.com), create a project and enable the **Google Calendar API**.
2. Under *OAuth consent screen*, choose **External** and add your own Gmail address as a **test user**.
3. Under *Credentials*, choose **Create credentials → OAuth client ID → Desktop app**, download the JSON and save it as
   `data/google_credentials.json`.
4. Run `python scripts/google_auth.py` and approve access in the browser.

To get a phone call for events as well as the spoken reminder, set `CALL_FOR_EVENTS=true`. `EVENT_REMINDER_MIN` sets
how many minutes ahead she warns you.

**Spotify:**
1. Create an app at the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) and select *Web API*.
2. In the app settings, add the redirect URI `http://127.0.0.1:8888/callback` exactly as written.
3. Put `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` in `.env`, then run `python scripts/spotify_auth.py`.

Spotify only allows playback control (play/pause/skip/volume) on **Premium** accounts. Keep the Spotify app open on
your PC or phone. If nothing is playing, Lyra wakes up your PC's Spotify first.

**TikTok:** create an app at https://developers.tiktok.com, add *Login Kit* with the scopes
`user.info.basic`, `user.info.stats` and `video.list`, set the three `TIKTOK_*` values, then run
`python scripts/tiktok_auth.py` once. Note that TikTok's official API exposes your profile and video stats only.
It does not expose DMs, comments' text or your feed.

**Finances:** export transactions from your bank as CSV with the columns `date,description,category,amount`
(spending is negative) into `data/transactions.csv`. See `data/transactions.sample.csv`. Set `CURRENCY` (e.g. `₱`)
and `MONTHLY_BUDGET`.

**News:** set `NEWS_FEEDS` to any RSS URLs. For the Philippines, use
`https://news.google.com/rss?hl=en-PH&gl=PH&ceid=PH:en`.

**A different voice:** try `EDGE_VOICE=en-US-JennyNeural`, `en-GB-SoniaNeural`, `en-AU-NatashaNeural` or
`en-PH-RosaNeural`. For the most lifelike option, set `TTS_ENGINE=elevenlabs` and add an ElevenLabs key.

## Lyra Studio (TikTok Shop video editor)

You film a product on your phone and upload the clips. Lyra edits **3 different short videos** for it (cinematic
cuts, on-screen text, no speech), writes a caption for each, and texts you when they're ready. All you do is post.

### One-time setup (on your PC, about 10 minutes)

1. Install the video tool: open a terminal and run `winget install Gyan.FFmpeg`, then close and reopen the terminal.
2. In the same [Google Cloud](https://console.cloud.google.com) project you used for Calendar, enable the **Google Drive API**.
3. Run `python scripts/drive_auth.py` and approve access in the browser. It creates the `Lyra Studio` folders in your Drive.
   **Keep the link from expiring:** while your OAuth consent screen is in *Testing* mode, Google expires the Drive
   link after 7 days. In Google Cloud go to *OAuth consent screen* (or *Google Auth Platform → Audience*) and click
   **Publish app** so it shows *In production*. An unverified app just for you is fine: when you link, click
   *Advanced → Go to (app name)*. Then run `python scripts/drive_auth.py` once more.
   If the link ever breaks, Lyra texts you "Lyra Studio lost access to Google Drive" (once a day); run
   `python scripts/drive_auth.py` again on the PC to fix it.
4. Run `python scripts/check_setup.py` to confirm everything says `[ OK ]`.

After that, you only need your phone.

### Your day-to-day (phone only)

1. **Film** the product (tips below).
2. **Upload** the clips to `Lyra Studio/Inbox/<Product name>/` in the Google Drive app, together with a notes file.
3. **Wait** about 15 minutes. Lyra texts you when the videos are ready.
4. **Save** the videos from `Lyra Studio/Ready/<Product name>/` to your phone. Each folder also has the captions.
5. **Post** in TikTok: pick a trending sound, add the yellow basket (your TikTok Shop product), and paste the caption.

### Writing the notes file

A plain text file (or Google Doc) in the product's folder. Include:
- what the product is,
- 2 to 4 features,
- the price or any promo,
- why it's legit (why you'd recommend it).

Copying the bullets from your TikTok Shop listing is fine. Without notes, Lyra only writes about what she can
actually see in the clips, so the on-screen text will be more general.

### Filming tips

- Film at **60 fps** if your phone allows it (it unlocks slow motion).
- Soft light and a plain background.
- Hold each shot steady for **3 to 5 seconds**.
- Get three kinds of shots: a **close-up**, the product **in use**, and an **unboxing**.

### Not happy with a video? Ask for a redo

Say **"Lyra, redo the air fryer, make it shorter"**, or drop a file called `redo.txt` into the product's Inbox
folder with your feedback (e.g. "more focus on the price"). Lyra re-edits it and puts the new videos in Ready.

Forgot a clip, or Lyra said she couldn't finish? Just upload more clips (or a better notes file) to the same Inbox
folder. About 10 minutes after the last upload, Lyra edits the product again with everything in the folder.

### Settings (optional, in `.env`)

| Key | What it does | Default |
|---|---|---|
| `STUDIO_VARIANTS` | How many videos per product | `3` |
| `STUDIO_LANGUAGE` | Language of the on-screen text and captions | `English` |
| `STUDIO_POLL_MIN` | Minutes between checks of your Drive Inbox | `10` |
| `STUDIO_SETTLE_MIN` | Minutes a folder must stay unchanged before Lyra starts (so she doesn't edit mid-upload) | `10` |
| `FFMPEG` / `FFPROBE` | Paths to the tools, only if they're not on your PATH | `ffmpeg` / `ffprobe` |

## Something not working?

Double-click **`scripts\check_setup.bat`** (or run `python scripts/check_setup.py`). It checks your `.env`, tests your
API key against Anthropic for free, and tells you exactly what to fix. Remember that Lyra reads `.env` only when
she starts, so after editing it run `scripts\stop_lyra.bat` and start her again.

## Things to try saying

- "Lyra, good morning, what's my day look like?"
- "Lyra, read me the email from Anna." / "Reply that 3pm works."
- "Lyra, remind me to pay the electric bill on Friday, high priority."
- "Lyra, I spent 450 pesos on groceries."  / "How much have I spent this month?"
- "Lyra, how's my PC doing? Anything eating my RAM?"
- "Lyra, what's on my calendar tomorrow?" / "Add a meeting with Mark on Friday at 2 for an hour."
- "Lyra, play some lofi beats." / "Play my workout playlist." / "Skip this." / "Turn it down to 30."
- "Lyra, how did my last TikTok do?"
- "Lyra, remember that my sister's birthday is March 3."
- "Lyra, call me in case anything urgent comes up." (She does this automatically too.)

## Project layout

```
run.py                  start everything
lyra/brain.py           Claude persona + tool loop, daily report, email triage
lyra/scheduler.py       daily briefing + important-matters watcher (calls you)
lyra/server.py          FastAPI backend for the HUD
lyra/voice.py           text-to-speech (Edge neural / ElevenLabs / browser)
lyra/studio/            Lyra Studio: Drive inbox watcher, auto-editor, captions
lyra/tools/             mail, calendar (gcal), music (Spotify), weather, location, news, tasks, finance, pc, social, phone, memory
web/                    the HUD (index.html, hud.css, hud.js)
data/                   your local data (gitignored)
```

## Privacy notes

- Everything runs on your own PC. Your data stays in `data/` and is gitignored, as is `.env`.
- Conversations go to the Claude API. Chrome/Edge speech recognition sends your audio to Google/Microsoft.
  The Edge voice sends Lyra's replies to Microsoft for synthesis.
- The server listens only on `127.0.0.1`. Don't expose it to the internet without adding authentication.

## Ideas for next steps

More social networks (YouTube and Instagram have official APIs), smart-home
control (Home Assistant), offline speech with Whisper, a desktop tray app, and a phone PWA.
