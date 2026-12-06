# Antigravity integration

Reviewed on 2026-12-06 for agyp 0.2.0. This is a community integration. Google has provided no guarantee against suspension and has not certified this Linux profile arrangement.

| Source | Finding and implementation decision |
| --- | --- |
| [Google Antigravity terms, section 6](https://antigravity.google/terms/) | Google prohibits direct use of service credentials in third-party software outside its runtime, repurposing its harness as a raw model proxy, and sharing individual entitlements across users. Section 6 permits operating the unmodified runtime through supported interfaces and describes possible suspension of Antigravity access. |
| [Authentication](https://antigravity.google/docs/install/) | Google documents shared local authentication between App, CLI and IDE surfaces, browser OAuth, local keyrings, and sign-out via the CLI. Each managed Linux home starts its own unmodified Google runtime. Google handles the credentials. |
| [CLI reference](https://antigravity.google/docs/cli/reference/) and [usage](https://antigravity.google/docs/) | The official CLI reports quota. The released Linux CLI 1.5.25 advertises and accepts `agy usage --json`. agyp displays recognized fields from that command and timestamps the observation. An unrecognized report produces a visible refresh failure. |
| [Plans](https://antigravity.google/docs/plans/) and [FAQ](https://antigravity.google/docs/faq/) | Limits and availability depend on the account and its plan. agyp does not derive plan, model access, reset times or credit balances from a nickname or pricing table. |
| [Upstream switcher v1.8.13](https://github.com/ismaelsoilet/antigravity-account-switcher/tree/3737165d5ab888382ef852c9e2c194bb4fc2bbaf) | The upstream implementation saves and restores token material, refreshes credentials and queries inactive accounts directly. This fork adapts its quota-report handling. Selection uses Linux profile isolation instead of transferring an OAuth session. Preserve the upstream MIT notice when redistributing. |

## Limits

A nickname selects a local runtime home. It is not a Google identity assertion. Google does not document a consumer switch-by-nickname interface, endorse agyp's namespaces or promise that a profile's keyring will stay unlocked. Live identity and session state belong to the Google runtime.

Switching is manual. A quota observation cannot select a different account or retry a model request. Use the tool for accounts you own and respect each account's limits and any administrator or enterprise terms. A single device does not create an exemption. Personal testing here used no Google accounts, attempted no real quota exhaustion, and confirms no enforcement outcome.
