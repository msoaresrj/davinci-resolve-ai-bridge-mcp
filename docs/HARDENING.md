# Hardening in this fork

Base: upstream `flamexnreal/davinci-resolve-ai-bridge-mcp` v1.14.5 (`c051865`).
Goal: keep every MCP tool and its behavior, while shrinking what a local
process, a compromised download or a prompt-injected AI can do.

## Threat model

- The MCP server runs as the user over stdio. It opens no port and makes no
  network calls. Resolve is reached through native scripting (Studio, "External
  scripting: Local") or through an HMAC-signed file queue in
  `~/.resolve-ai-bridge`.
- Anyone who can read `token.txt` can sign requests. With Studio external
  scripting set to **Local**, any local process can already drive Resolve with
  no token. That is Resolve's own design. Never set it to **Network**.
- The AI is not fully trusted: content it reads (web pages, media metadata,
  files) can carry prompt injection.

## Changes

| Area | Upstream | This fork |
|---|---|---|
| Install source | `curl \| bash`, `irm \| iex`, `npx`, Smithery, all fetching upstream by a mutable tag with no hash | Removed. Install only from a local clone (`python3 install.py`). |
| Python deps | `pip install "mcp>=1.12,<2"` | `requirements.lock` / `requirements-ffmpeg.lock`: exact versions with SHA-256, installed with `--require-hashes --only-binary=:all: --no-deps` |
| Client configs | Merged into every detected client (Claude Desktop, Cursor, Windsurf, Cline/Roo, Claude Code user scope, Codex) | Untouched by default. `--configure-clients` opts in. |
| Skills / PATH | Skill copied to `~/.claude`, `~/.gemini`, `~/.codex`, `~/.cursor`…; launcher in `~/.local/bin` | Runtime copy only. Opt in with `--configure-clients`. |
| Windows ACL | None (`chmod` skipped) | `icacls`: runtime owner-only (user + SYSTEM, inheritance removed) |
| Paths | Any absolute path for import/append/add_image/render | Optional allowlist `RESOLVE_AI_BRIDGE_ALLOWED_ROOTS` (see below) |
| Lua `Composition.Execute` | Any Lua, with `_G` (os, io, load…) | Only lines in the bridge's generated Fusion vocabulary, run in a minimal environment |
| Lua generic `call` | Any method on any reachable object | Denylist: `Fusion`, `RunScript`, `Execute` (non-comp), `Quit`, project delete/import/export/archive, preset import/export, `Export*`, `Save`/`Load`, `SetPrefs`… |
| Extras | `youtube-video-inspector` skill (manipulative wording, pip-installs yt-dlp, foreign paths), Vite/React website | Removed |
| Line endings | none | `.gitattributes` LF (Windows clones broke `install.sh`/tests) |

## Path allowlist

```text
RESOLVE_AI_BRIDGE_ALLOWED_ROOTS=E:\Projects\Media;D:\Renders   (Windows: ';')
RESOLVE_AI_BRIDGE_ALLOWED_ROOTS=/media/a:/media/b              (POSIX: ':')
```

Set it in the MCP server's `env`. Paths are resolved, including `..` and
symlinks, then compared component by component, so a sibling such as
`Media_evil` does not match `Media`. The check runs in the MCP process for every
transport, before anything is sent. Unset means upstream behavior.

## Lua Fusion grammar

`bridge/operations.py` generates Fusion Lua only through `FusionEdit`
(`bind`, `static`, `static_point`, `connect`, `animate`, `animate_point`,
keys). `agent/lua/rpc.lua:validate_fusion_script` accepts only those line
shapes: identifiers, string literals without escapes, and numbers. The only
method calls it allows are `FindTool`, `ConnectInput`,
`GetConnectedOutput():GetTool()` and `SetData`, so `comp:Execute` cannot be
reached. The environment exposes only `comp`, `BezierSpline`, `XYPath`,
`pcall`, `assert` and `tostring`.

`tests/fusion_fakes.py` runs every script that the Fusion test suite generates
through this validator under LuaJIT 2.1 (37 scripts at the time of writing).
If the bridge starts generating a new line shape, the tests fail until the
grammar is extended on purpose.

## Recommended client setup (Claude Code)

Register at project scope with the allowlist, and keep destructive tools on
"ask" in `.claude/settings.json`:

```json
{ "permissions": { "ask": [
  "mcp__resolve-ai-bridge__delete_clips",
  "mcp__resolve-ai-bridge__render_current_timeline",
  "mcp__resolve-ai-bridge__apply_silence_cuts"
] } }
```

## Not covered

- Live Windows verification is not upstream's. It is recorded per installation.
- A process running as the same user can still read the token, or use Studio's
  local scripting directly. The OS account is the trust boundary.
