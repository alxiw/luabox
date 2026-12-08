<div align="center">

# 🌑 LuaBox

**A stateful, container-isolated interactive Lua 5.4 REPL sandbox for Telegram.**

[![Try on Telegram](https://img.shields.io/badge/Telegram-@luaboxbot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/luaboxbot)
[![Lua 5.4](https://img.shields.io/badge/Lua-5.4-2C2D72?style=for-the-badge&logo=lua&logoColor=white)](https://www.lua.org/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://github.com/alxiw/luabox/pkgs/container/luabox-bot)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

[![Build & Deploy LuaBox](https://github.com/alxiw/luabox/actions/workflows/build-bot.yml/badge.svg)](https://github.com/alxiw/luabox/actions/workflows/build-bot.yml)
[![Build & Push Sandbox Image](https://github.com/alxiw/luabox/actions/workflows/build-sandbox.yml/badge.svg)](https://github.com/alxiw/luabox/actions/workflows/build-sandbox.yml)

<br />

[Try Live Bot](https://t.me/luaboxbot) •
[Features](#-features) •
[Architecture](#-architecture) •
[Security](#-security--isolation) •
[Local Setup](#-local-development) •
[Server Deployment (GHCR)](#-production-deployment-with-ghcr) •
[Configuration](#-configuration)

</div>

---

## 📖 About

**LuaBox** turns a Telegram chat into a live, persistent **Lua 5.4** REPL environment. Every user gets a dedicated, network-isolated Alpine Linux Docker container running a stateful Lua daemon — so variables, tables, functions, and coroutines persist seamlessly across messages while untrusted code remains strictly sandboxed.

> [!TIP]
> **Try it right now without installing anything!**
> The public instance is live on Telegram at [**`@luaboxbot`**](https://t.me/luaboxbot).

### 💬 What a Session Looks Like

```lua
-- You:
function fib(n) return n < 2 and n or fib(n - 1) + fib(n - 2) end
-- @luaboxbot reacts with 👌 (silent success)

-- You:
fib(10)
-- @luaboxbot replies:
55

-- You:
for i = 1, 5 do print(i, fib(i)) end
-- @luaboxbot replies:
1	1
2	1
3	2
4	3
5	5

-- You:
while true do end
-- @luaboxbot replies:
[Error] Execution timeout: instruction limit exceeded

-- You:
/reset
-- @luaboxbot replies:
🔄 Session environment reset. All variables and tables cleared.
```

---

## ✨ Features

- **Stateful Per-User REPL** — Variables, functions, tables, and coroutines stay alive across messages inside each user's dedicated sandbox container (`lua_user_<chat_id>`).
- **Expression & Statement Auto-Detection** — Just like the native Lua CLI, input is evaluated as an expression (`return <code>`) first and automatically falls back to a full statement block.
- **Syntax-Highlighted, Auto-Chunked Output** — Output is HTML-escaped and formatted in Lua code blocks. Long outputs are automatically split into `3800`-character chunks with `[Part X/Y]` headers to respect Telegram's 4096-character limit.
- **Clean UX Feedback** — Displays typing indicators while running; silent successful statements receive an `👌` reaction instead of noisy replies; blank output lines are explicitly indicated (`-- (empty line)`).
- **Two-Layer Defense-in-Depth** — Combines Docker container isolation (no network, strict RAM/swap cap, non-root user) with an in-VM Lua sandbox (whitelisted globals, text-only chunk loading, instruction-count hook).
- **Instant Soft Reset & Full Teardown** — `/reset` wipes the Lua environment and triggers garbage collection in milliseconds without restarting the container; `/stop` forcefully removes the container.
- **Automatic Idle TTL Cleanup** — A background async pruner automatically tears down inactive user containers after a configurable TTL (default: `15 min`).
- **Concurrency Protection** — Per-user `asyncio.Lock` serializes concurrent messages safely so a user cannot race their own REPL session.
- **Zero-Touch Image Provisioning** — Automatically builds `./sandbox` locally when using a local tag, or pulls from a container registry (such as GHCR) when a registry image path is configured.
- **Multi-Arch Docker Images & CI/CD** — Pre-built `linux/amd64` and `linux/arm64` images published to GitHub Container Registry with automated SSH deployment on tagged releases.

---

## 🤖 Bot Commands

| Command / Input | Description |
| :--- | :--- |
| `<Lua code>` | Evaluates any Lua 5.4 expression or multi-line statement in your persistent session |
| `/start` | Displays welcome message, usage instructions, and sandbox quotas |
| `/reset` | Clears all variables, functions, and tables inside your active session without destroying the container |
| `/stop` | Forcefully stops and removes your dedicated sandbox container |

---

## 🏗 Architecture

LuaBox uses a **host-Docker sibling container pattern**: the bot container mounts `/var/run/docker.sock` and orchestrates lightweight per-user Alpine containers directly through the host Docker daemon.

```mermaid
flowchart LR
    User(["Telegram User"]) <-->|"Messages & Replies"| Bot["bot.py (aiogram 3)"]

    subgraph Host["Host / VPS Docker Engine"]
        Bot -->|"Format & Chunk"| Formatter["formatter.py"]
        Bot <-->|"Per-chat asyncio.Lock"| Manager["LuaContainerManager"]
        Pruner["Background TTL Pruner"] -.->|"Removes idle containers"| DockerSock[("/var/run/docker.sock")]
        Manager <-->|"Docker SDK (run / exec / rm)"| DockerSock

        subgraph Sandbox["Isolated Container: lua_user_CHAT_ID (Alpine 3.20, network: none, user: luabox)"]
            Client["repl_client.lua (docker exec)"] <-->|"Loopback TCP 127.0.0.1:6000"| Daemon["repl_daemon.lua (Lua 5.4 VM)"]
            Daemon --> Env["Sandboxed session_env + 500k instruction hook"]
        end

        DockerSock -->|"Hex-encoded payload"| Client
    end
```

### Execution Lifecycle

1. **Message Ingestion** — `bot.py` receives a message via `aiogram 3` long polling, sends a `typing` chat action, and delegates to `LuaContainerManager.execute_lua()`.
2. **Serialization & Container Provisioning** — A per-chat `asyncio.Lock` prevents overlapping executions. `ensure_container()` reuses the user's running `lua_user_<chat_id>` container or spawns a new one on demand.
3. **Safe Payload Transport** — User code is hex-encoded in Python and passed to `repl_client.lua` via `docker exec`, eliminating shell escaping and command injection vectors.
4. **Stateful Daemon Execution** — `repl_client.lua` forwards the decoded snippet over loopback TCP (`127.0.0.1:6000`) to the persistent `repl_daemon.lua`. The daemon compiles it in text-only mode (`"t"`) inside `session_env`, enforces a `debug.sethook` instruction guard, captures `print()` output and return values, and returns the result.
5. **Formatting & Delivery** — `formatter.py` escapes HTML, splits long outputs cleanly on line boundaries, wraps each part in `<pre><code class="language-lua">`, and sends them back to Telegram.
6. **Lifecycle Management** — A background `_prune_loop` checks `last_activity` every `CLEANUP_INTERVAL_SECONDS` and removes containers idle longer than `CONTAINER_TTL_MINUTES`.

### Project Structure

```text
luabox/
├── bot.py                        # Telegram bot entrypoint, handlers & startup/shutdown hooks
├── container_manager.py          # Docker lifecycle manager, per-user locks & TTL pruner
├── formatter.py                  # HTML escaping, Lua code block formatting & message chunking
├── config.py                     # Pydantic Settings configuration loader (.env)
├── Dockerfile                    # Bot container image (python:3.12-slim)
├── docker-compose.yml            # Local & production Compose blueprint
├── monitor.sh                    # CLI dashboard for bot & active sandbox stats
├── pyproject.toml                # Project metadata & dependencies (aiogram, docker, pydantic-settings)
├── uv.lock                       # Locked reproducible dependency tree
├── .env.example                  # Environment variables template
├── sandbox/
│   ├── Dockerfile                # Minimal sandbox image (alpine:3.20 + lua5.4 + luasocket)
│   ├── repl_daemon.lua           # Persistent sandboxed Lua 5.4 TCP REPL daemon
│   └── repl_client.lua           # Ephemeral hex-decoding TCP client invoked by docker exec
└── .github/workflows/
    ├── build-bot.yml             # Multi-arch bot build, GHCR push & automated VPS deploy
    └── build-sandbox.yml         # Multi-arch sandbox build & GHCR push
```

---

## 🔒 Security & Isolation

Executing arbitrary user code safely requires defense-in-depth at both the OS/container boundary and the Lua VM layer.

| Layer | Protection Mechanism | Details |
| :--- | :--- | :--- |
| **Container** | **Zero Network Access** | Launched with `network_mode="none"` — no outbound or inter-container traffic |
| **Container** | **Hard Memory & Swap Cap** | `mem_limit` and `memswap_limit` set identically (`CONTAINER_MEM_LIMIT`); OOM kills (`exit 137`) are caught, cleaned up, and reported |
| **Container** | **Least-Privilege Filesystem** | Runs as unprivileged system user `luabox`; daemon & client scripts are `root:root` with `555` (read/exec only) permissions |
| **Container** | **No Restart Loops** | `restart_policy={"Name": "no"}` prevents crash-looping containers |
| **Lua VM** | **Whitelisted Environment** | Shallow-copied safe libraries only; `_G` points back to `session_env` |
| **Lua VM** | **Bytecode Injection Blocked** | `load(..., "chunk", "t", session_env)` permits text chunks only (no binary Lua bytecode) |
| **Lua VM** | **Instruction Limit Hook** | `debug.sethook` checks every `1,000` instructions and aborts at `500,000` instructions to stop infinite loops |
| **Lua VM** | **Unforgeable Reset Signal** | `os.exit()` raises a private table marker (`EXIT_SIGNAL = {}`) that user code cannot forge or spoof |
| **Lua VM** | **Soft Memory Warning** | Warns users when Lua GC memory exceeds `16 MB` before hitting the hard container OOM limit |

<details>
<summary><strong>Allowed vs. Blocked Lua Globals</strong></summary>

- **Allowed globals & libraries:** `assert`, `error`, `ipairs`, `next`, `pairs`, `pcall`, `print`, `select`, `tonumber`, `tostring`, `type`, `unpack`, `_VERSION`, `xpcall`, `math`, `string`, `table`, `utf8`, `coroutine`, `_G` (self-referential sandbox table).
- **Safe `os` subset:** `os.clock`, `os.date`, `os.difftime`, `os.time`, and sandboxed `os.exit` (triggers session reset). `os.execute` explicitly raises an error.
- **Removed / Blocked:** `io`, `debug`, `package` (`require`), `dofile`, `loadfile`, `load`, and all unsafe `os` functions (`os.getenv`, `os.remove`, `os.rename`, `os.tmpname`, etc.).

</details>

---

## 🚀 Local Development

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose v2
- A Telegram bot token from [@BotFather](https://t.me/BotFather)

### Option 1: Docker Compose (Recommended)

```bash
# 1. Clone the repository
git clone https://github.com/alxiw/luabox.git
cd luabox

# 2. Configure environment variables
cp .env.example .env
# Edit .env and set BOT_TOKEN=<your_token>

# 3. Build and start the bot
docker compose up --build -d
```

> [!NOTE]
> By default, `.env.example` sets `SANDBOX_IMAGE=luabox-sandbox:latest`. On startup, `bot.py` automatically detects that it is a local tag (no `/` in the name) and builds `./sandbox` for you if the image does not exist yet.
>
> You can also pre-build the sandbox image manually at any time:
> ```bash
> docker build -t luabox-sandbox:latest ./sandbox
> ```

View logs:

```bash
docker compose logs -f luaboxbot
```

### Option 2: Run Bot Directly with Python (`uv`)

Useful when iterating quickly on Python code while still delegating sandboxes to your local Docker daemon (requires [uv](https://docs.astral.sh/uv/) and Python 3.12+):

```bash
uv sync --locked

cp .env.example .env
# Set BOT_TOKEN in .env

uv run python bot.py
```

---

## 🌐 Production Deployment with GHCR

Pre-built multi-architecture Docker images (`linux/amd64` and `linux/arm64`) are automatically published to **GitHub Container Registry**:

| Component | Image |
| :--- | :--- |
| **Bot** | `ghcr.io/alxiw/luabox-bot:latest` (and release tags e.g. `1.0.0`) |
| **Sandbox** | `ghcr.io/alxiw/luabox-sandbox:latest` (and release tags e.g. `1.0.0`) |

### Manual Server Setup (VPS)

1. Create a deployment directory on your server (e.g., `/opt/luabox`):

   ```bash
   mkdir -p /opt/luabox && cd /opt/luabox
   ```

2. Create a production `docker-compose.yml` using the GHCR images:

   ```yaml
   services:
     luaboxbot:
       image: ghcr.io/alxiw/luabox-bot:${BOT_TAG:-latest}
       container_name: luaboxbot
       restart: unless-stopped
       env_file:
         - .env
       environment:
         SANDBOX_IMAGE: ghcr.io/alxiw/luabox-sandbox:${BOT_TAG:-latest}
       volumes:
         - /var/run/docker.sock:/var/run/docker.sock
       logging:
         driver: "json-file"
         options:
           max-size: "10m"
           max-file: "3"
   ```

3. Create your `.env` file:

   ```env
   BOT_TOKEN=your_telegram_bot_token_here
   BOT_TAG=latest
   CONTAINER_MEM_LIMIT=24m
   CONTAINER_TTL_MINUTES=15
   CLEANUP_INTERVAL_SECONDS=60
   EXEC_TIMEOUT_SECONDS=10.0
   ```

4. *(If your GHCR packages are private)* Authenticate with GitHub Container Registry:

   ```bash
   echo "$GHCR_TOKEN" | docker login ghcr.io -u <github_username> --password-stdin
   ```

5. Pull both images and start the service:

   ```bash
   docker compose pull
   docker pull ghcr.io/alxiw/luabox-sandbox:latest
   docker compose up -d
   ```

> [!IMPORTANT]
> When upgrading the sandbox image on a running server, remove existing `lua_user_*` containers so active users seamlessly pick up the new sandbox image on their next message:
> ```bash
> docker ps -aq --filter "name=^lua_user_" | xargs -r docker rm -f
> ```

### Automated CI/CD Deployment (GitHub Actions)

This repository includes ready-to-use GitHub Actions workflows:

- **`.github/workflows/build-bot.yml`** — Builds & pushes `luabox-bot` on push to `main`/`master`, on version tags (`v*`), or via manual `workflow_dispatch`. On `v*` tags (or manual dispatch with `deploy: true`), it also triggers the sandbox build and deploys to your VPS over SSH (updating `BOT_TAG` in `.env`, pulling both images, recycling `lua_user_*` containers, restarting Compose, and pruning dangling images).
- **`.github/workflows/build-sandbox.yml`** — Builds & pushes `luabox-sandbox` automatically whenever files under `sandbox/` change, on published releases, or when called by `build-bot.yml`.

To enable automated VPS deployment on your fork, configure the following **GitHub Repository Secrets**:

| Secret | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `VPS_HOST` | Yes | — | Server IP address or hostname |
| `VPS_USER` | Yes | — | SSH username with Docker permissions |
| `VPS_SSH_KEY` | Yes | — | Private SSH key for deployment |
| `VPS_PORT` | No | `22` | Custom SSH port |
| `VPS_DEPLOY_DIR` | No | `/opt/luabox` | Directory on the VPS containing `docker-compose.yml` & `.env` |
| `GHCR_TOKEN` | No | — | GitHub PAT (`read:packages`) if GHCR images are private |

---

## 🔧 Configuration

All settings are managed via `.env` (loaded by [`config.py`](config.py) using `pydantic-settings`):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `BOT_TOKEN` | *(required)* | Telegram bot token obtained from `@BotFather` |
| `SANDBOX_IMAGE` | `luabox-sandbox:latest` | Docker image for user sandboxes. Local tags (no `/`) auto-build from `./sandbox`; registry images (with `/`) auto-pull |
| `CONTAINER_MEM_LIMIT` | `64m` | Hard memory & swap limit per user container (e.g., `24m`, `64m`) |
| `CONTAINER_TTL_MINUTES` | `15` | Inactivity timeout in minutes before an idle sandbox container is destroyed |
| `CLEANUP_INTERVAL_SECONDS` | `60` | Interval in seconds between background TTL cleanup sweeps |
| `EXEC_TIMEOUT_SECONDS` | `10.0` | Timeout in seconds for waiting on a Lua command execution |

---

## 📊 Monitoring

Use the included [`monitor.sh`](monitor.sh) script on the host to inspect the bot status, active user sandboxes, and real-time RAM/CPU usage:

```bash
chmod +x monitor.sh
./monitor.sh
```

It prints:
- Main `luaboxbot` container status & size
- All active `lua_user_*` sandbox containers
- Live memory & CPU usage (`docker stats --no-stream`)
- Total count of active user sessions

---

## 📄 License

This project is licensed under the **[MIT](LICENSE)** © [alxiw](https://github.com/alxiw)
