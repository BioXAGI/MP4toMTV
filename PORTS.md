# MP4MTV local ports

`ports.json` is the authoritative registry.

| Service | Port | URL | Purpose |
| --- | ---: | --- | --- |
| Web UI | 3002 | http://127.0.0.1:3002/ | Main MP4MTV interface |
| Bridge | 8788 | http://127.0.0.1:8788/ | Recording, projects, subtitles, AI jobs, rendering, camera proof, YouTube |

Port 8787 is retired because Windows may allocate it as an outbound ephemeral socket. Camera proof and the standalone subtitle editor are routes on the bridge; they do not need separate ports.

Run `start_all.ps1` or double-click `start_web_ui.bat`. The launcher reuses healthy services, rejects conflicting listeners, starts missing services, and verifies both health endpoints.
