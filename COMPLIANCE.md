# Antigravity integration review

Verified against public Google documentation on 2026-12-05. AGY-Proxy is an unofficial local companion. Google has not certified this project or guaranteed an absence of suspension risk. A runtime upgrade or change in terms can require another review.

## Runtime and authority

The Antigravity App, CLI and IDE integrations use Google's agent harness. The CLI handles browser sign-in, keyring access, conversation resumption, model selection, permissions, tools, streaming and MCP. The Python SDK supports building agents, including developer and enterprise billing configurations. The CLI exposes headless execution, documented status-line customization and an ACP server for IDEs. None of these requires this companion to implement an inference service. [Getting started](https://antigravity.google/docs/getting-started/) · [Authentication](https://antigravity.google/docs/install/) · [SDK](https://antigravity.google/docs/sdk/) · [ACP](https://antigravity.google/docs/ide/extensions/acp/) · [CLI](https://antigravity.google/docs/cli/reference/)

Section 6 of the Additional Terms permits supported interfaces to the unmodified harness, and restricts direct use of its credentials outside the runtime, repurposing the harness for raw inference, and sharing, pooling or reselling individual entitlements across users. The FAQ describes suspension and appeals. A Google team announcement records actual access restrictions. Enterprise access also depends on the organization's agreement and administrator. [Additional Terms](https://antigravity.google/terms/) · [Google Terms](https://policies.google.com/terms) · [FAQ](https://antigravity.google/docs/faq/) · [Google AI Developers Forum announcement](https://discuss.ai.google.dev/t/update-on-antigravity-tos-ban/131424)

## Plans and account changes

| Account type | Documented entitlement pattern | Account management decision |
| --- | --- | --- |
| Free and Google AI Plus | Baseline models and weekly allowance | Let Google identify the signed-in user |
| Standard or promotional Pro trial | Model access and limits can be lower and capacity-dependent | Never infer paid status from a Pro badge |
| Paid Pro and qualifying device trials | Higher limits with short and weekly windows, additional models | Display reported buckets individually |
| Ultra | Highest individual quotas and wider partner-model access | Report the runtime's current catalog |
| Enterprise, Workspace and pay-as-you-go | Admin assignment, billing project, location and agreement govern access. Workspace alone does not establish a paid entitlement | Leave SSO, ADC, project selection and billing to Google |

The paid Pro and Ultra credit-overage controls belong to Google. Check the native credit balance and purchase settings in the CLI or App. A documented baseline refresh interval does not establish any particular user's reset timestamp. See [plans](https://antigravity.google/docs/plans/), [models](https://antigravity.google/docs/models/), [AI credits](https://antigravity.google/docs/cli/credits/) and [enterprise setup](https://antigravity.google/docs/enterprise/).

We found no published authorization for selecting another account because a quota bucket is empty, on any reviewed plan. All tiers use manual sign-in and sign-out inside Antigravity. No account priorities, automatic failover, background login, paid overage activation or automatic replay. A local registration is a user-chosen email and label. It grants no access. Removing it deletes its local observation. Google's CLI owns reauthentication and logout, including any keyring changes. See [authentication](https://antigravity.google/docs/install/) and [usage](https://antigravity.google/docs/cli/commands/usage/).

## Data contract

* **Installed CLI** — inspect the official executable's version and help. Detect changes locally and require a recognized capability before running a catalog query. A renamed or missing command falls back to the native model picker. Scheduled CI also compares reviewed sections of Google's CLI reference and status-line schema with recorded fingerprints. Changes require human review.
* **Models** — use the current runtime's documented `agy models` command on explicit refresh. The result belongs to the current Google CLI context. Never assign it to every registered account or infer access from a published plan table. Accept the documented identifier and display-name columns. Refuse unknown formats and direct the user to the runtime. Provider labels are a local classification. [Model selection](https://antigravity.google/docs/models/)
* **Account and quota** — an optional user-installed status-line command receives JSON on stdin under Google's extension contract. Project an allowlist of fields locally before IPC. Match reports to explicitly registered emails. The runtime may emit email, plan tier, selected model ID/name/effort, agent state, quota bucket identifiers, fractions or amounts, and reset instants or relative times. The receipt time is local. A bucket deadline passing means a refresh is due. Only a subsequent runtime observation can confirm replenishment. Context-window utilization, estimated cost and quota serve different purposes. [Status-line schema](https://antigravity.google/docs/cli/statusline/)
* **Session ownership** — launch the installed TUI, optionally with its documented continue flag. Google controls the session, approval prompts, quota enforcement, streaming and recovery. No prompts, tools, external agents or requests are routed through the daemon. [CLI reference](https://antigravity.google/docs/cli/reference/) · [Headless interface](https://antigravity.google/docs/cli/headless/)
* **Missing fields** — no supported structured export was verified here for identity photos, profile names, paid/trial verification, global account inventory, complete unavailable-model lists, per-request history, or billed balance and overage settings in this adapter. Use the native UI for credits and usage. Display “Unavailable — not exposed by Google” for missing data. A local nickname, an observed model, a system clock and a transport error are never evidence of a Google entitlement.
* **Trust boundary** — the status-line payload is an observation from a local process, without Google attestation. The companion trusts the current Linux user. It ignores paths, transcripts, conversation content and credentials. No protected file, keyring, internal service, private endpoint or network listener is part of the integration.

## Review on change

Check the [changelog](https://antigravity.google/docs/changelog/), terms, FAQ, CLI help, status-line schema, plans and enterprise agreement before extending the adapter. Exercise format drift, missing fields and exhausted quotas using synthetic data. Re-evaluate each proposed automatic account action for its exact account type, purpose and explicit authorization. Ambiguous entitlements stay unavailable.


## Verification on Linux

The official Google installer retrieved CLI 1.5.25 and verified its published SHA-512 digest in a disposable Debian home. Both version and command-help probes ran on the original binary. Its help additionally advertises the standalone `agy usage` command with text and JSON output. AGY-Proxy checks this installed capability before requesting a bounded native text report. It keeps the report transient and scoped to the current sign-in. In this signed-out test both catalog and usage commands requested sign-in. No Google account, inference request or trial was used. Source for the installation and version command: [Google CLI quickstart](https://antigravity.google/docs/cli/tutorial/).

The weekly CI documentation check fingerprints the normalized text of two public interface sections. A change makes the job request review. Maintainers inspect the source before updating `docs/interfaces.json` with `python3 scripts/check-interfaces.py --print`. This checks for changes to the reviewed text. It cannot certify an account, new plan, or future interpretation of the terms.
