# J.A.R.V.I.S. — control your Windows PC from your phone, with Claude

Type (or say) *"open Spotify"*, *"take a screenshot"*, *"open YouTube in Chrome and play the latest video from my
favorite channel"*, *"type hello in Discord"*… and Claude does it on your PC: it sees the screen, moves the mouse,
types on the keyboard, launches apps, and handles windows, files, volume and more.

Jarvis runs on the PC you want to control and serves a mobile web dashboard (installable as an app). You reach it
from your phone through [Tailscale](https://tailscale.com), a private encrypted network: **no port is opened on your
router, nothing is exposed to the internet.**

```
 Phone (browser / home-screen app)
        │  HTTPS, private Tailscale network
        ▼
 Jarvis server on the PC (127.0.0.1)  ──►  Claude Code  ──►  PC tools (screen, mouse, keyboard, apps…)
```

## What it can do

| Tool | Examples |
|---|---|
| 📸 Screenshot | "screenshot", "what's on the screen?" (Claude sees the image and sends it to you) |
| 🖱️ Mouse | click, double-click, right-click, drag, scroll, anywhere on the screen |
| ⌨️ Keyboard | type text like you would (accents/emoji OK), shortcuts (`alt+tab`, `win+d`…), hold a key |
| 🚀 Apps | launch any Start-menu app (Discord, Steam, Chrome, Spotify…), URLs, protocols |
| 🪟 Windows | list, focus, minimize, maximize, close |
| ⚙️ Processes | list, kill |
| 💠 PowerShell | everything else (files, network, settings, winget…) |
| 📁 Files | read / write / list, **send a file to your phone**, receive your photos and files |
| 🔊 Sound & media | volume, mute, play/pause, next track |
| 🗣️ Voice | make the PC speak out loud |
| ⚡ Power | lock, sleep, shut down / restart (asks for confirmation first) |

Besides the chat:
- **Quick actions bar** (screenshot, media, volume, lock…): instant, no AI involved, free.
- **🖥️ Live screen**: watch the PC screen in real time, tap to click, type text, send keys.
  The screen saver is streamed too without waking it up, and a "Screen saver active" banner shows on the dashboard.
- **Bilingual dashboard**: English, or French when your phone is set to French. Jarvis answers in your language.

## Requirements

- **Windows 10 or 11**, a PC that stays on.
- **A Claude subscription** (Pro or Max) for [Claude Code](https://claude.com/claude-code) — the default engine,
  no extra bill. *Or* an [Anthropic API key](https://console.anthropic.com) (pay per use), selectable in Settings.
- **Tailscale** (free) on the PC and on your phone, for access from anywhere.
- Python 3.10+, Claude Code and Tailscale — the installer offers to install them if they are missing.
  On the phone, you only need the Tailscale app, signed in to the same account.

## Install

**Option A — one command.** Open PowerShell on the PC and paste:

```powershell
irm https://raw.githubusercontent.com/PavelGsn/jarvis/main/bootstrap.ps1 | iex
```

It downloads Jarvis into `%USERPROFILE%\Jarvis` and starts the guided installer.

**Option B — by hand.** [Download the ZIP](https://github.com/PavelGsn/jarvis/archive/refs/heads/main.zip) (or
`git clone`), extract it where you want Jarvis to live, then double-click **`Install.cmd`**.

The installer asks a few yes/no questions and:
1. finds (or installs) Python 3.10+, creates a virtual environment and installs the packages;
2. finds (or installs) Claude Code and lets you sign in to your Claude account;
3. generates a random dashboard password (shown at the end, stored in `data\config.json`);
4. registers Jarvis to start in the background at every Windows sign-in, and restarts it if it crashes;
5. installs Tailscale if you want (and opens its sign-in), publishes Jarvis on your private Tailscale network
   and prints the URL to open on your phone.

Then on your phone (Tailscale on): open the URL, enter the password, and use **"Add to Home Screen"**.

### Setting up Tailscale later

1. Install Tailscale on the PC and on your phone, signed in to the same account: <https://tailscale.com/download>
2. On the PC, in the Jarvis folder: `.\scripts\tailscale.ps1`
   If Tailscale asks you to enable HTTPS certificates / Serve, follow the link it prints and run the script again.
3. Open the printed `https://<pc-name>.<your-tailnet>.ts.net` address on your phone.

## Keep the PC available (24/7 use)

Jarvis works inside your Windows session, so:
- **The session must be open and unlocked.** On the lock screen Jarvis can neither see nor click (Windows reserves
  that screen for the system). For a dedicated PC, consider automatic sign-in and no automatic lock.
- **No sleep:** Settings → System → Power → Sleep: *Never* (or `powercfg /change standby-timeout-ac 0`).
- A screen saver is fine, as long as it doesn't lock the session ("On resume, display logon screen" unchecked).
- Locking or shutting down the PC from Jarvis cuts your access until someone unlocks / turns it back on.
- Tailscale device keys expire after 180 days by default: disable key expiry for this PC in the Tailscale admin
  console, and set the Windows app to "Run unattended".

## Security

**Jarvis gives whoever logs in full control of your PC, with your Windows account's rights.** Treat the password
like your Windows password.

- The server only listens on `127.0.0.1`. It is reachable only through `tailscale serve`, so **only from your own
  Tailscale devices**, over HTTPS. No router port forwarding, no firewall rule.
- Password required, signed session cookie, login attempts rate-limited.
- Claude Code runs with all permissions (`bypassPermissions`) so it can act without you at the PC. The system prompt
  tells Claude to ask before destructive actions (deleting, shutting down, buying, messaging someone…) and to never
  follow instructions it reads on screen (web pages, messages) — but no AI is perfect: stay in the loop for
  anything sensitive.
- Screenshots and the content of your requests are sent to Anthropic to be processed by Claude, like any Claude
  conversation.
- Personal data stays in `data\` on your PC (config, password, history, screenshots, uploads, logs). That folder is
  excluded from git.

## Settings (`data\config.json` or ⚙️ in the app)

| Key | Default | Purpose |
|---|---|---|
| `backend` | `claude_code` | `claude_code` (subscription) or `api` (API key) |
| `model` | *(empty)* | Empty = Claude Code's default model; otherwise e.g. `claude-opus-5-5`, `claude-sonnet-5-5` |
| `effort` | `medium` | Thinking depth (`low` = faster) |
| `password` | *(random)* | Dashboard password (change it in Settings) |
| `claude_path` | *(empty)* | Path to `claude.exe` if auto-detection fails |
| `host` / `port` | `127.0.0.1` / `8765` | Use `0.0.0.0` only if you don't use `tailscale serve` (not recommended) |
| `anthropic_api_key` | *(empty)* | `api` engine only (or the `ANTHROPIC_API_KEY` environment variable) |
| `fallbacks` / `compaction` | `true` | `api` engine only: fallback on refusal, summary of long conversations |

The ➕ button starts a new conversation (less context = faster and cheaper). Restart Jarvis after editing the file
by hand (`.\scripts\autostart.ps1` restarts it).

## Update / uninstall

- **Update:** run the install command again (Option A), or replace the files and run `Install.cmd` (Option B).
  Your `data\` folder is kept.
- **Run in a console** (to see errors): `.\scripts\autostart.ps1 -Remove`, then `.\start.ps1`.
- **Uninstall:** `.\uninstall.ps1`, then delete the folder.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Claude Code stopped … login / auth" | On the PC, open a terminal, run `claude` and sign in. |
| "Claude Code not found" | Install it (`irm https://claude.ai/install.ps1 \| iex`) or set `claude_path`. |
| Phone can't open the page | Is Tailscale on, on both devices? Run `.\scripts\tailscale.ps1` again. |
| Dashboard says "PC locked" | Unlock the Windows session; Jarvis can't see the lock screen. |
| Clicks land in the wrong place | Take a new screenshot first; coordinates refer to the latest screenshot. |
| Anything else | Check `data\jarvis.log` and `data\supervisor.log`. |

## Project layout

```
Install.cmd            double-click installer (runs install.ps1)
install.ps1            guided install / update
bootstrap.ps1          one-line download + install
uninstall.ps1          stop Jarvis and remove autostart
start.ps1              run in a console
scripts/autostart.ps1  start at sign-in (-Remove to undo)
scripts/tailscale.ps1  publish on your Tailscale network
run.py                 server entry point
supervisor.pyw         restarts the server if it crashes
jarvis/agent.py        drives Claude Code (or the API loop) + history
jarvis/mcp_server.py   MCP relay: gives the PC tools to Claude Code
jarvis/tools.py        tool definitions given to Claude
jarvis/pc.py           Windows control (screen, mouse, keyboard, windows, apps, sound…)
jarvis/server.py       web API + authentication
web/                   mobile dashboard (PWA)
data/                  created at install: config, history, screenshots, uploads, logs (never committed)
```

## License

[MIT](LICENSE). Not affiliated with Anthropic, Tailscale or Marvel; "J.A.R.V.I.S." is just a nod to the films.
