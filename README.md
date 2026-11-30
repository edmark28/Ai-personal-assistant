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
| 🛒 Affiliate tracker | Your TikTok Shop product catalog (link, niche, price, commission %), commission logged by voice or imported from TikTok's CSV export, earnings by product and niche, month-over-month change, and a daily check for dead or unavailable product links. Commission also shows up as income in Finance. |
| 🎬 Content pipeline | "Lyra, new video idea: ₱1,899 dash cam vs an ₱8,000 one." She writes three hooks, the script with timestamps, a shot list, on-screen text, the caption with hashtags and an affiliate disclosure, plus niche-specific checks (no medical claims for skincare, no filming while driving for car accessories). She books filming and posting time on your calendar and tracks each video from idea to posted. |
| 📈 Weekly report | Every Monday, a look back at the last 7 days compared with the week before: views, engagement, shares and commission for each video. It ranks the **hooks** you used and the **products** you promoted (including commission per 1,000 views), lists products that got no video, and lists videos stuck in the pipeline. Claude writes the wins, flops, hook lessons, what to do with each product, and three video ideas for next week, which you can add to the pipeline in one click. |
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

**Creator Studio (TikTok affiliate + content):** nothing to connect. Open **Creator studio** on the HUD, or just talk
to Lyra.
1. Add the products you promote under *Products*, or tell her: "Add the Dashcam 4K Pro, car accessories, 1,899 pesos,
   12 percent commission". Paste the TikTok Shop affiliate link in the HUD form, since links are hard to say aloud.
2. Earnings: TikTok doesn't give creators an affiliate-earnings API, so export your orders/commission report as CSV from
   TikTok Shop's affiliate centre. Then use *Earnings → Import TikTok CSV*, or save the file in `data/tiktok_affiliate/` and
   say "import my affiliate CSV". Importing the same file twice never double-counts. You can also say "I earned 340 from
   the dash cam".
3. Set `CONTENT_LANGUAGE=Taglish` (or `Filipino`) if you want scripts in the way you actually talk.
4. Link checks run daily at `LINK_CHECK_TIME`. TikTok sometimes blocks automated visitors, so some links can show
   "unknown". Only "broken" and "maybe unavailable" raise an alert.

**Weekly report:** for the best results, link TikTok (above). When you mark a video as posted, paste its TikTok link and
pick the hook you used; this connects the video's stats to its hook and product. If your TikTok affiliate CSV has a
*Content ID* column, sales are credited to the exact video; otherwise they're counted per product. The report runs at
`WEEKLY_REPORT_DAY` / `WEEKLY_REPORT_TIME`, or open *Creator studio → Insights → Generate report*, or ask "Lyra, how did my
week go?".

Writing a script uses one Claude call (about 20 to 60 seconds). Lyra never makes up prices, discounts, stock or reviews;
check every script before you post.

**News:** set `NEWS_FEEDS` to any RSS URLs. For the Philippines, use
`https://news.google.com/rss?hl=en-PH&gl=PH&ceid=PH:en`.

**A different voice:** try `EDGE_VOICE=en-US-JennyNeural`, `en-GB-SoniaNeural`, `en-AU-NatashaNeural` or
`en-PH-RosaNeural`. For the most lifelike option, set `TTS_ENGINE=elevenlabs` and add an ElevenLabs key.

## Use Lyra on your phone

Lyra still runs on your PC, and your phone opens her over your home Wi-Fi.
1. In `.env`, set `PHONE_ACCESS=true` and `LYRA_PASSWORD=` a password of at least 8 characters. Restart Lyra.
2. Click **Phone** on the HUD and scan the QR code with your phone (or open the address it shows). Log in with
   `LYRA_PASSWORD`.
3. Add her to your home screen: in Chrome, menu ⋮ → *Add to Home screen*; in Safari, share ↑ → *Add to Home Screen*.
4. If the page doesn't load on your phone, Windows Firewall is blocking it. Right-click `scripts\allow_phone_access.bat` →
   *Run as administrator* once. Also make sure Windows calls your Wi-Fi a *Private* network.

How it's protected: the PC itself never needs the password. Every other device must log in, and stays logged in for 30
days. Five wrong passwords lock that device out for 15 minutes, and changing `LYRA_PASSWORD` logs every phone out.
With `PHONE_ACCESS=false` (the default), other devices get nothing at all. Phone access works on your home network only.
Don't forward the port on your router: the connection isn't encrypted (plain `http`).

On the phone you type instead of talking. Phone browsers only allow the microphone on encrypted (HTTPS) pages, so use
your keyboard's 🎤 dictation button. Lyra still speaks her replies out loud. Everything else works: chat, Creator
Studio, the weekly report and your daily briefing. Spotify buttons control the music on your PC.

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
- "Lyra, new video idea for the face wash: 3-step routine for lazy guys." / "Write the script, 30 seconds, funny."
- "Lyra, schedule filming for the dash cam video tomorrow at 3, post it Friday at 7pm."
- "Lyra, what's in my content pipeline?" / "Mark the earbuds video as posted."
- "Lyra, how much commission did I make this month? Which product is winning?"
- "Lyra, give me five video ideas for my car accessories." / "Check my affiliate links."
- "Lyra, mark the dash cam video as posted, I used hook two, here's the link…"
- "Lyra, how did my week go? Which hooks worked?" / "Add your first idea for next week to the pipeline."
- "Lyra, remember that my sister's birthday is March 3."
- "Lyra, call me in case anything urgent comes up." (She does this automatically too.)

## Project layout

```
run.py                  start everything
lyra/brain.py           Claude persona + tool loop, daily report, email triage
lyra/scheduler.py       daily briefing + important-matters watcher (calls you)
lyra/server.py          FastAPI backend for the HUD
lyra/access.py          phone access: password login and sessions
lyra/voice.py           text-to-speech (Edge neural / ElevenLabs / browser)
lyra/tools/             mail, calendar (gcal), music (Spotify), weather, location, news, tasks, finance, pc, social, phone, memory,
                        affiliate (TikTok Shop catalog, earnings, link checks), content (video pipeline + scripts),
                        report (weekly hooks & products performance)
web/                    the HUD (index.html, hud.css, hud.js, studio.js for Creator Studio)
tests/                  pytest tests (pip install pytest, then: python -m pytest tests)
data/                   your local data (gitignored)
```

## Privacy notes

- Everything runs on your own PC. Your data stays in `data/` and is gitignored, as is `.env`.
- Conversations go to the Claude API. Chrome/Edge speech recognition sends your audio to Google/Microsoft.
  The Edge voice sends Lyra's replies to Microsoft for synthesis.
- The server listens only on `127.0.0.1` unless you turn on phone access. Then it also listens on your home network,
  behind `LYRA_PASSWORD`. Never expose it to the internet.

## Ideas for next steps

More social networks (YouTube and Instagram have official APIs), smart-home
control (Home Assistant), offline speech with Whisper, a desktop tray app, and HTTPS (for example
through Tailscale) so the phone can use voice and work away from home.
