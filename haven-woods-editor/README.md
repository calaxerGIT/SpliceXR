# Haven Woods Pipeline Editor

Standalone local-first test editor. It does not modify Splice XR runtime code and never generates or dispatches music automatically.

## Windows

1. Install Node.js 18+ and Microsoft Edge.
2. Open Command Prompt in this folder and run `npm install`.
3. Run `npm run build` and `npm test`.
4. Double-click `start-haven.bat` (or run it from Command Prompt).
5. It starts the daemon on `127.0.0.1:8790`, the UI on `127.0.0.1:5173`, then opens `msedge --app=http://127.0.0.1:5173`.

Drop human-provided WAV/MP3/media into `01_intake/`. The dry run reports processing and queued Stage 4 telemetry. Dispatch remains blocked until a human approval record exists for the exact current file hash; `autoApprove` is always false.

The editor supports node add/delete/drag/rename, save to `pipeline.json`, reload, live WebSocket status, and offline reconnect. Social posting is dry-run only and no credentials are stored.
