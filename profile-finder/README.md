# Profile Finder

A phone app that finds a person's social media accounts. Type a **username** or a **full name**.

<img src="docs/username.png" width="260"> <img src="docs/name.png" width="260">

| Mode | What you get |
|---|---|
| **Username** (e.g. `juandelacruz`, `@juandelacruz`, or a pasted profile link) | Looks on 29 sites. 20 are checked automatically and marked **Found** or **None**: YouTube, Reddit, Telegram, Bluesky, Mastodon, SoundCloud, Vimeo, Linktree, Patreon, Medium, Behance, Dribbble, GitHub, GitLab, DEV, Hacker News, Steam, Chess.com, Lichess, Duolingo. Facebook, Instagram, TikTok, X, LinkedIn, Threads, Snapchat, Pinterest and Twitch block automatic checks, so they're listed under **Check yourself** with a one-tap link to the profile. |
| **Full name** (e.g. `Juan Dela Cruz`) | People-search links for Facebook, Instagram, TikTok, X, LinkedIn, YouTube, Threads, Reddit, Pinterest and GitHub (plus Google `site:` searches), and the usernames this person likely uses (`juandelacruz`, `juan.delacruz`, `jdelacruz`…). Tap one to check it everywhere. |

Results can be shared or copied. Recent searches are kept on the phone only.

## Run it

The checks run on your computer, because a phone browser isn't allowed to ask other websites whether a
profile exists. Your phone just shows the app.

**Windows:** double-click `start_windows.bat`.
**macOS / Linux:**

```bash
cd profile-finder
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

It prints two addresses. Open the **"On your phone"** one on a phone connected to the same Wi-Fi, then use
**Add to Home screen** (Chrome: ⋮ menu; Safari: Share button). It then opens full-screen like a normal app.
If the phone can't connect, allow Python through the computer's firewall.

## Good to know

- A username match means *an* account with that name exists, not that it belongs to the person you mean.
  Open the profile and check before relying on it.
- "Couldn't tell" means the site was slow or rate-limited the check. Tap **Check again** later.
- Only public pages are visited. Nothing is logged in to and nothing about the profiles is stored.
- Use it for finding people you know, checking your own footprint, or vetting someone you're about to deal
  with. Don't use it to track or harass anyone.

## Tests

```bash
pip install pytest httpx
python -m pytest tests
```

The tests fake every website's reply, so they run without internet.
