# Sidecar commands (Rigel and OSA)

Two Python sidecars run on this Mac. Both run as **launchd jobs**: they start
at login and launchd restarts them if they crash. Control them with the shell
commands below, not `pkill` or `kill`. launchd restarts a killed sidecar, so
killing it never keeps it down.

| Sidecar | Folder | Process | Port | launchd job | Log |
|---|---|---|---|---|---|
| Rigel | `~/Codehome/rigel` | `python -m sidecar` | 5140 | `com.rigel.sidecar` | `~/Codehome/rigel/logs/sidecar.log` |
| OSA / AgenticOS | `~/Codehome/AgenticOS` | `python -m gui.sidecar` | 5130 | `com.agenticos.sidecar` | `~/Codehome/AgenticOS/data/logs/sidecar.log` |

Job files live in `~/Library/LaunchAgents/<job>.plist`.

## See them all

```bash
sidecars   # state, pid, port, health, uptime for every sidecar; exit 1 if any is down
```

`sidecars` lists every sidecar with its launchd state, pid, port, health and
uptime. It exits 1 if any sidecar is stopped or failing.

It finds sidecars by convention, with nothing to register: **a sidecar is any
`~/Library/LaunchAgents/*.sidecar.plist`**. It follows the job's
`WorkingDirectory` to the app's `app.json`, which supplies:

| `app.json` key | Use | Default |
|---|---|---|
| `web.port` | port for the health check | required |
| `web.sidecar_name` | display name | `id` |
| `web.health` | health path | `/api/health` |

To add a sidecar, create `com.<app>.sidecar.plist` and it shows up automatically.

## Commands

They're defined in `~/.config/shell/zsh/30-functions.zsh` (the shared helper `_sc`)
and `40-aliases.zsh`.

```bash
rigel-start    / osa-start     # load the job, wait for the health check
rigel-stop     / osa-stop      # unload the job; stays down until -start or next login
rigel-restart  / osa-restart   # launchctl kickstart -k, then health check
rigel-status   / osa-status    # launchd state, pid, last exit + health endpoint
rigel-pids     / osa-pids      # running process
rigel-log      / osa-log       # tail -f the log
rigel-port                     # who is listening on :5140
osa-on, osa-off                # aliases for osa-start / osa-stop
```

Health endpoints: Rigel `GET /api/rigel/health`, OSA `GET /api/health`.

## Running a sidecar by hand (debugging)

Stop the launchd job first, or the two copies fight over the port:

```bash
rigel-stop
cd ~/Codehome/rigel && .venv/bin/python -m sidecar   # Ctrl-C when done
rigel-start
```

## Notes

- After editing a job's plist, run `rigel-stop && rigel-start` (or the `osa-` pair).
  `restart` alone doesn't reload the plist.
- Both jobs have `ExitTimeOut` 15. A sidecar that hangs on shutdown is
  force-killed after 15 seconds. OSA takes several seconds to shut down, and
  `osa-stop` waits for it.
- The OSA job sets `OLLAMA_HOST=0.0.0.0:12434` and `PATH`. Secrets come from
  `~/.agentic-os/.env`, which the sidecar loads itself.
- The AgenticOS desktop app only spawns a sidecar when :5130 is down, so it
  works alongside the launchd job.
