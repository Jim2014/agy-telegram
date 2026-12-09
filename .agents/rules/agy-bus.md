# agy-telegram Control Plane & Bus Integration

- **Registered Project Name:** `agy-telegram`
- **Bus CLI Command:** `agy-bus` (fallback executable: `./agy-bus`)
- **Capabilities:** Report live state/heartbeats, send user notifications/alerts, and manage this project's own scheduled/heartbeat tasks.
- **Always Query Live Usage:** Before calling `agy-bus` or whenever a command fails, run `agy-bus --help` and `agy-bus <subcommand> --help` to inspect the latest arguments and options.
