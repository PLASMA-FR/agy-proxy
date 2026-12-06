# Security

The registry and managed homes are private to your Linux user. The registry stores nicknames, configured program paths and parsed quota observations. Google may store sensitive authentication, conversations and project files inside each managed home. Protect those directories as you would your ordinary home, including in backups. Never publish them or attach them to a bug report.

agyp invokes programs through argument arrays. It launches Antigravity with a private home and D-Bus session and a small environment allowlist. The optional shared project is writable and the official runtime has network and display access. Linux profile isolation is for organizing sign-ins. It is not a security boundary against hostile software running as the same host user. Use executables from Google and keep your Linux packages and Antigravity up to date.

The application has no credential exporter, external telemetry, listening socket or automatic failover. File locks guard launches, selection and per-account refreshes. A bounded, timed quota read discards unfamiliar output and keeps the last successful timestamp. Uninstall retains managed homes to avoid accidental loss of projects.

Report security issues through the repository's private vulnerability reporting channel if enabled, or contact the owner privately first. Supply the affected version and a reproduction with synthetic profiles.
