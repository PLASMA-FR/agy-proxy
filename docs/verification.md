# Release verification

Checked 2026-12-05 for the initial 0.1.0 implementation.

| Check | Environment and result |
| --- | --- |
| Native build | Debian 13 x86-64, Rust 1.100.1, GCC 14 and Qt 6.8.2. Both Rust executables and the Qt dashboard built in release mode. |
| Policy and storage | 13 Rust tests passed, including simulated exhaustion, confirmed replenishment, schema drift, permission checks, registration boundaries and bounded IPC. |
| Process and desktop integration | Eight Python end-to-end scenarios passed. They used real executables, isolated homes, synthetic accounts, an isolated notification bus, and a simulated CLI for authenticated data. |
| GUI | The dashboard and installed launcher ran on Qt offscreen. The GUI interaction test also passed on an X11 test server and a headless Wayland compositor. The tests exercised all five pages and verified catalog filtering and a reported quota fraction. |
| Google runtime | The actual unmodified Linux CLI 1.5.25 passed version and capability detection. Signed-out model and usage queries required authentication. Authenticated Google account data, paid billing and real account exhaustion were not tested. |
| Installation | Source installation, release-archive installation, idempotent reinstallation, fast-forward update, uninstall, data preservation and explicit purge were exercised. |
| User service | A Debian 13 virtual machine booted systemd. A non-root user installed the release archive, enabled and started the unit, registered a synthetic account, reloaded and restarted the service, and verified automatic recovery after a killed daemon. A second UID was denied socket access. Status, journal access, disable/stop and uninstall with purge completed. |
| Security and tooling | Rustfmt, Clippy with warnings denied, clang-format, actionlint, desktop-entry validation and the strict RustSec audit passed. Gitleaks scanned the source tree before publication. AddressSanitizer helped diagnose a Qt shutdown issue during GUI testing. |
| Interfaces | The public documentation fingerprint check matched the reviewed CLI subcommand and status-line schema sections. |

KDE Plasma and GNOME shell extensions, every supported distribution, and every plan and billing variant require separate acceptance on those deployments. The repository workflow builds both x86-64 and ARM64. See its run status for hosted results.
