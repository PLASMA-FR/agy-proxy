# Security

AGY-Proxy runs as a single desktop user. The systemd daemon accepts typed commands on a Unix socket under a private runtime directory. Both sides check Linux peer credentials. The application bounds frame sizes, concurrent connections, report sizes, subprocess duration, account count and event history. The service has an AF_UNIX address-family restriction and inherits a private umask.

## Stored data

The private state directory contains registrations, optional observations, preferences and bounded activity. The application writes a mode-0600 temporary file in the destination directory, syncs it, atomically renames it and syncs the directory. A process lock serializes daemon ownership. An unknown schema, corrupt state, unsafe permissions or a symlinked state file prevents loading. Back up this directory as personal data. Deleting a registration removes its saved observations. Turn off history to clear and stop retaining local events.

The optional status-line reader deserializes an allowlist before IPC. It discards unknown fields including session paths, transcript content and raw source payloads. The journal uses fixed event names. The catalog adapter validates its display fields and suppresses runtime stderr. Local displaying of the native usage report is user initiated and transient. The application has no telemetry transport.

## Trust and limits

Processes running under the same UID can read this user's data, submit observations and operate its socket. A separate Linux login is the isolation boundary for mutually untrusted users. Root and compromised user sessions are outside this boundary. Private permissions provide access control. Full-disk encryption or account-level storage encryption can protect backups and offline media.

Install Google's CLI from its official source. AGY-Proxy resolves an executable owned by the current user or root and checks permissions. These checks establish filesystem trust only. Google manages its signing, keyring, network requests and runtime policies. Optional links open the user's browser on explicit action. Signing in or opting into paid credits occurs in Antigravity.

## Reporting

Use GitHub private vulnerability reporting if available for this repository, or ask the maintainer for a private reporting channel before sharing details. Include the release, distribution, relevant operation and a redacted failure description. Exclude account emails, transcripts, tokens, private paths and credentials. [Repository security](https://github.com/PLASMA-FR/agy-proxy/security)

## Maintainer checks

Run `make lint`, `make test` and `cargo audit --deny warnings`. The scheduled workflow checks the locked dependency set against RustSec. Apply security updates for the distribution's Qt, systemd and C++ runtime through its package manager. Release archives dynamically link the system Qt libraries.
