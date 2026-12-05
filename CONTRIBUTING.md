# Contributing

Build with a stable Rust toolchain, a C++17 compiler and Qt 6 Widgets. Use clang-format 19.1.7, rustfmt and Clippy. Run `make lint`, `make test` and `cargo audit --deny warnings` before a pull request. Test service changes in a disposable login session with `scripts/test-service.sh` after installation.

Changes to Google integration need an official source, a verification date and an update to COMPLIANCE.md. Prefer capabilities advertised by the installed CLI. Test unsupported formats, missing identity and permission failures. Use synthetic accounts and keep live credentials and user state outside the repository. Avoid tests that send model prompts or consume quota.

Use conventional commit subjects. Describe the change, verification platform and any remaining test gaps. The repository was empty at initial inspection, with no existing license. The project uses the MIT license. Qt and Google Antigravity retain their respective licenses.
