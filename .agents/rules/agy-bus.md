# agy-telegram Control Plane & Bus Integration

- **Registered Project Name:** `agy-telegram`
- **Bus CLI Command:** `agy-bus`
- **Capabilities:** Report live state/heartbeats, send user notifications/alerts, query active gateway network host (`agy-bus host`), and manage this project's own scheduled/heartbeat tasks.
- **Phone-Reachable Service Links:** When starting a local web server or returning a clickable URL for the user's phone, bind the server to `0.0.0.0:<port>` (never `127.0.0.1` only), register the port with `agy-bus service --port <port> --desc "<short app summary>"` so it appears in `/web` and the Web UI header, run `agy-bus host --json` (or read `AGY_PUBLIC_HOST` / `AGY_HOST_MODE` if `agy-bus` is unavailable) to get the gateway's active `lan` or `tailscale` IP, and format the result as a **clickable Markdown link** such as `[Open Service](http://<host>:<port>)` or a bare `http://<host>:<port>` URL — **never** wrap the final URL in backticks or a code block, and never return `localhost` or `127.0.0.1`.
- **Always Query Live Usage:** Before calling `agy-bus` or whenever a command fails, run `agy-bus --help` and `agy-bus <subcommand> --help` to inspect the latest arguments and options.
