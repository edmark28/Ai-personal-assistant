# Lyra for Android

Lyra lives on your phone: a voice-first assistant with a simple, futuristic HUD. Hold the mic and talk, or just say
**"Lyra, …"**. She reads your email, knows where you are, checks live traffic and the fastest route, starts turn-by-turn
driving directions, tells you the weather, plays music, opens any app, calls you when something important comes up,
reminds you of your tasks, and answers anything else (she can search the web).

| Idle | Listening | Speaking | Driving |
|---|---|---|---|
| ![](../docs/android/hud-idle.png) | ![](../docs/android/hud-listening.png) | ![](../docs/android/hud-speaking.png) | ![](../docs/android/hud-driving.png) |

The orb is her face: **cyan** when she's on standby, **green** and reacting to your voice while she listens,
**violet** while she thinks, and **pink** while she talks.

## Install

**Easiest:** open the repo's **Actions** tab on GitHub, open the latest *Build Android APK* run, download the
`lyra-apk` artifact, unzip it and open `app-debug.apk` on your phone (allow "install unknown apps" when asked).

**Or build it yourself:** open the `android/` folder in Android Studio and press Run, or from a terminal:

```bash
cd android
./gradlew assembleDebug      # APK lands in app/build/outputs/apk/debug/app-debug.apk
```

Requires Android 8.0 or newer.

## First-time setup (2 minutes)

1. Open Lyra and allow the microphone, location, notifications, calendar, contacts and phone permissions.
2. Tap **SETUP** (bottom right) and paste your **Anthropic API key** (from https://platform.claude.com). That's
   the only required step. Pick a cheaper model there if you like.
3. Fill in your name and your **home** and **work** addresses so "take me home" works.
4. Under *Phone permissions*, tap **Allow full-screen calls** (Android 14+) and **Let her run in the background**.
   Without those she can't ring you when your phone is locked.
5. Optional: tap **Make her your default assistant** so long-pressing the home button opens her.

## Talking to her

| How | What happens |
|---|---|
| **Hold the mic button** | Push-to-talk: speak, then release. |
| **Tap the mic button** | Hands-free: she stops listening when you pause. |
| **Say "Lyra, …"** | Turn on **WAKE** first. She listens for her name in the background (a small notification shows while she does). "Lyra" on its own gets a beep, then you talk. |
| **Tap the orb** | Stops her mid-sentence. |
| **TYPE** | Type instead of talking. |

When she asks you a question and you're in drive or wake mode, she keeps listening for your answer, so you never
have to touch the phone while driving. Music automatically gets quieter while she talks.

## Things to try

- "Lyra, good morning, what's my day look like?"
- "How's traffic to work? What's the fastest way?"
- "Take me home." / "Navigate to SM Megamall using Waze."
- "Any important emails?" / "Read me the one from Anna." / "Reply that 3pm works."
- "What's the weather this weekend?"
- "Play some lofi beats." / "Skip." / "Pause." / "Volume to 40."
- "Open GCash." / "Open the camera."
- "Remind me to pay the electric bill Friday at 6pm, high priority." (High priority = she calls you.)
- "Call me in 20 minutes to remind me to leave." / "Text me the address."
- "Call Mom." / "Text Mark that I'm running late."
- "Wake me up at 6:30." / "Set a timer for 10 minutes."
- "Add a dentist appointment Thursday at 2:30."
- "Remember that my sister's birthday is March 3."
- "Who won the game last night?" (She searches the web.)

## How she calls you

Lyra can phone your **actual number**, so the call reaches you even when the app is closed. Without Twilio she
rings inside the app instead: a full-screen incoming call over the lock screen that rings until you answer.

She calls when:

- a task you marked **high priority** or **call me** comes due,
- you asked her to ("call me at 5 to remind me to leave"),
- your **morning briefing** time arrives (set it under *Calls & briefings*),
- an **important email** arrives. About every 15 minutes she checks your inbox. If an email is from one of your VIP
  senders, contains an urgent keyword, or Claude judges it genuinely urgent (bills due, security alerts, a real person
  waiting on you), she calls. She never auto-calls during quiet hours (default 11pm to 7am) or more than once every 30 minutes.

### Setting up real phone calls (Twilio)

1. Sign up at https://www.twilio.com. The free trial includes credit, but it can only call numbers you verify.
   To verify yours, go to *Phone Numbers → Verified Caller IDs*.
2. Get a Twilio phone number (*Phone Numbers → Buy a number*; the trial gives you one).
3. If you're outside the US, go to *Voice → Settings → Geo permissions* and enable your country (e.g. the Philippines).
4. In Lyra's settings, under **Real phone calls (Twilio)**, enter the **Account SID** and **Auth Token** from the
   Twilio console home page, the Twilio number, and **your number** in international format (e.g. `+639171234567`).
5. Tap **Test: call my phone now**. Your phone should ring within a few seconds. If something's wrong, she says what
   (wrong token, unverified number, country blocked…).

On the call, she greets you, says the message twice (briefings once), and hangs up. Twilio can't connect the call back
to the app, so it's one-way. Open the app afterwards if you want to talk it through.

| Setting | What it does |
|---|---|
| How she calls you | Your real number (default), real number plus the in-app ring, or the app only. If a Twilio call fails, she falls back to the in-app ring and shows a notification with the reason. |
| Her voice on calls | Female neural voices: Joanna, Salli, Kendra, Ruth (US), Amy (British), Olivia (Australian), Google Neural F. |
| Text me if I miss the call | When the call goes unanswered, busy or fails, she texts you the message instead (on by default). |
| Always text me a copy | Texts every call's message, so you can read it later. |

You can also ask her to text you things: "Lyra, text me the address" or "send me that list".

Each call and text costs a little Twilio credit (calls are billed per minute and hers last under a minute). Upgrading
from the trial removes the "trial account" announcement at the start of calls and lets her call unverified numbers.

## Accounts (all optional)

**Email (Gmail):** turn on 2-Step Verification, create an app password at
https://myaccount.google.com/apppasswords, and enter your address and that password in settings. Lyra opens your inbox
read-only, so checking mail never marks anything as read. For Outlook or Yahoo, change the IMAP and SMTP servers.

**Live traffic:** without a key she still navigates with Google Maps (which has live traffic itself) and gives
typical drive times. For live traffic in her answers ("forty minutes, twelve more than usual, take C5 instead"),
create a Google Maps Platform key with the **Routes API** enabled and paste it in settings. Normal personal use
stays within Google's free monthly credit.

**Music:** works with Spotify, YouTube Music, YouTube, Apple Music, Deezer and Amazon Music. Choose your default in
settings. Playback controls work with whatever app is playing.

**Calendar:** uses the calendars already on your phone, including Google Calendar. No extra setup.

**Her voice:** settings lists the female voices on your phone. Tap one to hear it. For the most natural voices,
install the Google "Speech Services" voice data in Android's text-to-speech settings.

## Privacy

- Your settings, API key and email password are stored **encrypted** on the phone. Tasks and memories stay in the
  app's private storage.
- What you say is turned into text by your phone's speech recognizer. The wake-word listener uses **on-device**
  recognition where available (Android 13+). Your requests go to the Claude API to be answered.
- Call and text messages go through Twilio when you set it up.
- Routes go to Google (with a Maps key) or OSRM/OpenStreetMap (without one). Weather comes from Open-Meteo.

## Code map

```
app/src/main/java/com/lyra/assistant/
  core/Assistant.kt        the coordinator: listen → think → speak, HUD state
  core/Brain.kt            Claude (Anthropic Java SDK) with her persona and tool loop
  core/Tools.kt            every tool she can use and what it does on the phone
  core/Settings.kt         encrypted settings
  voice/                   text-to-speech, speech recognition, wake-word service
  services/Twilio.kt       real phone calls and texts to your number
  services/                email, location, weather, navigation/traffic, apps/music/calls, calendar, tasks
  alerts/                  reminders, "Lyra is calling" screen, Twilio phone calls, email watcher, morning briefing
  ui/                      the HUD, the orb animation, settings
```

`./gradlew :app:recordPaparazziDebug` re-renders the HUD screenshots above without a phone.
