use agy_proxy::{
    integration::parse_catalog,
    ipc::{self, Request},
    model::{MAX_EVENTS, Report, Settings, State},
    storage,
};
use jiff::Timestamp;
use serde_json::json;
use std::os::unix::fs::{PermissionsExt, symlink};
fn now() -> Timestamp {
    "2026-12-05T12:00:00Z".parse().unwrap()
}
fn report(email: &str, fraction: f64) -> Report {
    serde_json::from_value(json!({"product":"antigravity","email":email,"quota":{"test-weekly":{"remaining_fraction":fraction,"reset_in_seconds":60}}})).unwrap()
}
fn registered() -> State {
    let mut s = State::default();
    s.add("A@example.invalid", "Example").unwrap();
    s
}
#[test]
fn explicit_registration_and_removal() {
    let mut s = registered();
    assert!(s.add("a@example.invalid", "Another").is_err());
    s.observe(report("OTHER@example.invalid", 0.1), now())
        .unwrap();
    assert_eq!(s.last_identity, None);
    assert_eq!(s.accounts.len(), 1);
    s.observe(report("A@example.invalid", 0.1), now()).unwrap();
    assert_eq!(s.last_identity.as_deref(), Some("a@example.invalid"));
    s.remove("a@example.invalid").unwrap();
    assert!(s.accounts.is_empty());
    assert!(s.last_identity.is_none());
}
#[test]
fn deadline_never_replenishes_or_rotates() {
    let mut s = registered();
    s.add("b@example.invalid", "Spare").unwrap();
    let n = now();
    s.observe(report("a@example.invalid", 0.0), n).unwrap();
    let due = Timestamp::from_second(n.as_second() + 61).unwrap();
    assert!(s.due(due));
    assert!(!s.due(due));
    assert_eq!(s.last_identity.as_deref(), Some("a@example.invalid"));
    assert!(s.accounts["b@example.invalid"].last.is_none());
    assert!(
        s.accounts["a@example.invalid"]
            .last
            .as_ref()
            .unwrap()
            .report
            .quota["test-weekly"]
            .exhausted()
    );
    let update = s.observe(report("a@example.invalid", 0.5), due).unwrap();
    assert!(update.replenished);
}
#[test]
fn absolute_deadline_precedes_relative_estimate() {
    let mut r = report("a@example.invalid", 0.7);
    r.quota.get_mut("test-weekly").unwrap().reset_time = Some(now());
    r.validate(now()).unwrap();
    assert_eq!(r.quota["test-weekly"].reset_time, Some(now()));
}
#[test]
fn missing_fields_are_unknown() {
    let mut r: Report =
        serde_json::from_value(json!({"product":"antigravity","quota":{"future":{}}})).unwrap();
    r.validate(now()).unwrap();
    assert!(r.plan_tier.is_none());
    assert!(!r.quota["future"].exhausted());
    assert!(r.quota["future"].reset_time.is_none());
}
#[test]
fn invalid_reports_do_not_mutate_state() {
    let mut s = registered();
    let before = serde_json::to_value(&s).unwrap();
    for f in [-1.0, 1.1] {
        assert!(s.observe(report("a@example.invalid", f), now()).is_err());
    }
    let mut r = report("a@example.invalid", 0.5);
    r.product = "other".into();
    assert!(s.observe(r, now()).is_err());
    assert_eq!(before, serde_json::to_value(&s).unwrap());
}
#[test]
fn payload_projection_discards_source_material() {
    let r:Report=serde_json::from_value(json!({"product":"antigravity","transcript_path":"PRIVATE","cwd":"PRIVATE","session_id":"PRIVATE","token":"PRIVATE","model":{"id":"sample","other":"PRIVATE"}})).unwrap();
    assert!(!serde_json::to_string(&r).unwrap().contains("PRIVATE"));
}
#[test]
fn catalog_accepts_future_models_without_guessing_provider() {
    let list =
        parse_catalog("gemini-test    Gemini Test (High)\nnew-partner-id   A Future Model\n")
            .unwrap();
    assert_eq!(list.len(), 2);
    assert!(list[1].provider.is_none());
    assert_eq!(list[0].provider, Some("Google"));
    assert!(parse_catalog("Please sign in").is_err());
    assert!(parse_catalog("sample name\x1b[0m").is_err());
    assert!(parse_catalog("").is_err());
}
#[test]
fn config_is_closed_to_unknown_behaviors() {
    let mut s = Settings::default();
    for (k, v) in [
        ("failover", "true"),
        ("theme", "night"),
        ("history", "perhaps"),
    ] {
        assert!(s.set(k, v).is_err());
    }
    s.set("theme", "dark").unwrap();
    assert_eq!(s.theme, "dark");
    s.set("tray", "false").unwrap();
    assert!(!s.tray);
    assert!(serde_json::from_value::<Request>(json!({"op":"infer","prompt":"example"})).is_err());
}
#[test]
fn state_storage_is_atomic_and_private() {
    let d = tempfile::tempdir().unwrap();
    storage::save(d.path(), &registered()).unwrap();
    let path = d.path().join("state.json");
    assert_eq!(path.metadata().unwrap().permissions().mode() & 0o777, 0o600);
    assert_eq!(storage::read_state(d.path()).unwrap().accounts.len(), 1);
    let other = d.path().join("other");
    std::fs::rename(&path, &other).unwrap();
    symlink(&other, &path).unwrap();
    assert!(storage::read_state(d.path()).is_err());
}
#[test]
fn schema_and_lock_fail_closed() {
    let d = tempfile::tempdir().unwrap();
    let _lock = storage::lock(d.path()).unwrap();
    assert!(storage::lock(d.path()).is_err());
    let next = State {
        schema: 99,
        ..Default::default()
    };
    storage::save(d.path(), &next).unwrap();
    assert!(storage::read_state(d.path()).is_err());
}
#[test]
fn activity_is_bounded_and_privacy_configurable() {
    let mut s = State::default();
    for _ in 0..150 {
        s.event("Account registered", now());
    }
    assert_eq!(s.events.len(), MAX_EVENTS);
    s.settings.history = false;
    s.event("hidden", now());
    assert!(s.events.iter().all(|e| e.kind != "hidden"));
}
#[tokio::test]
async fn ipc_rejects_oversized_truncated_and_unknown_frames() {
    for wire in [
        b"{\"op\":\"snapshot\"}".as_slice(),
        b"{\"op\":\"infer\"}\n",
        b"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n",
    ] {
        assert!(ipc::frame::<Request>(wire, 32).await.is_err());
    }
    assert!(
        ipc::frame::<Request>(b"{\"op\":\"snapshot\"}\n".as_slice(), 32)
            .await
            .is_ok()
    );
}
#[test]
fn labels_exclude_secret_patterns_and_control_characters() {
    for bad in ["test\nname", "ya29.example", "ghp_example", "<b>name</b>"] {
        assert!(agy_proxy::model::label(bad, 100).is_err());
    }
}
