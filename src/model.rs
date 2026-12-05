use anyhow::{Result, ensure};
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

pub const MAX_ACCOUNTS: usize = 32;
pub const MAX_EVENTS: usize = 120;

pub fn label(s: &str, limit: usize) -> Result<()> {
    ensure!(
        !s.trim().is_empty()
            && ![
                "ya29.",
                "AIza",
                "Bearer ",
                "-----BEGIN",
                "ghp_",
                "github_pat_"
            ]
            .iter()
            .any(|prefix| s.contains(prefix))
            && s.len() <= limit
            && s.chars().all(|c| c.is_ascii_alphanumeric()
                || " _.@+-()/:[%]".contains(c)
                || (c.is_alphabetic() && !c.is_ascii())),
        "invalid label"
    );
    Ok(())
}

pub fn email_key(s: &str) -> Result<String> {
    label(s, 254)?;
    let (local, domain) = s
        .split_once('@')
        .ok_or_else(|| anyhow::anyhow!("enter a valid email address"))?;
    ensure!(
        !local.is_empty()
            && !domain.is_empty()
            && !domain.contains('@')
            && s.bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"._@+-".contains(&b)),
        "invalid email address"
    );
    Ok(s.to_ascii_lowercase())
}

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct SelectedModel {
    pub id: String,
    pub display_name: Option<String>,
    pub effort: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct Bucket {
    pub remaining_fraction: Option<f64>,
    pub remaining_amount: Option<f64>,
    pub reset_time: Option<Timestamp>,
    pub reset_in_seconds: Option<i64>,
    pub disabled: Option<bool>,
}
impl Bucket {
    pub fn exhausted(&self) -> bool {
        self.remaining_fraction == Some(0.0) || self.remaining_amount == Some(0.0)
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Report {
    pub product: String,
    pub email: Option<String>,
    pub plan_tier: Option<String>,
    pub version: Option<String>,
    pub model: Option<SelectedModel>,
    pub agent_state: Option<String>,
    #[serde(default)]
    pub quota: BTreeMap<String, Bucket>,
}

impl Report {
    pub fn validate(&mut self, now: Timestamp) -> Result<()> {
        ensure!(self.product == "antigravity", "unexpected product");
        if let Some(email) = &mut self.email {
            *email = email_key(email)?;
        }
        for s in [&self.plan_tier, &self.version, &self.agent_state]
            .into_iter()
            .flatten()
        {
            label(s, 96)?;
        }
        if let Some(m) = &self.model {
            label(&m.id, 160)?;
            for s in [&m.display_name, &m.effort].into_iter().flatten() {
                label(s, 160)?;
            }
        }
        ensure!(self.quota.len() <= 64, "too many quota buckets");
        for (key, b) in &mut self.quota {
            label(key, 128)?;
            ensure!(
                b.remaining_fraction
                    .is_none_or(|v| (0.0..=1.0).contains(&v))
                    && b.remaining_amount.is_none_or(|v| v.is_finite() && v >= 0.0),
                "invalid quota"
            );
            if let Some(seconds) = b.reset_in_seconds.take() {
                ensure!(
                    (0..=366 * 86400).contains(&seconds),
                    "invalid reset interval"
                );
                if b.reset_time.is_none() {
                    b.reset_time = Some(Timestamp::from_second(now.as_second() + seconds)?);
                }
            }
        }
        Ok(())
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Observation {
    pub at: Timestamp,
    pub report: Report,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Account {
    pub label: String,
    pub last: Option<Observation>,
    #[serde(default)]
    pub notified: BTreeMap<String, Timestamp>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Event {
    pub at: Timestamp,
    pub kind: String,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Settings {
    pub theme: String,
    pub notifications: bool,
    pub tray: bool,
    pub history: bool,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            theme: "system".into(),
            notifications: true,
            tray: true,
            history: true,
        }
    }
}
impl Settings {
    pub fn set(&mut self, key: &str, value: &str) -> Result<()> {
        match key {
            "theme" if ["system", "light", "dark"].contains(&value) => self.theme = value.into(),
            "notifications" => self.notifications = value.parse()?,
            "tray" => self.tray = value.parse()?,
            "history" => self.history = value.parse()?,
            _ => anyhow::bail!("unknown setting or invalid value"),
        }
        Ok(())
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct State {
    pub schema: u32,
    pub accounts: BTreeMap<String, Account>,
    pub last_identity: Option<String>,
    pub events: Vec<Event>,
    pub settings: Settings,
}
impl Default for State {
    fn default() -> Self {
        Self {
            schema: 1,
            accounts: BTreeMap::new(),
            last_identity: None,
            events: vec![],
            settings: Settings::default(),
        }
    }
}
#[derive(Clone, Copy, Default)]
pub struct Update {
    pub changed: bool,
    pub replenished: bool,
}
impl State {
    pub fn event(&mut self, kind: &str, at: Timestamp) {
        if self.settings.history {
            if self.events.len() >= MAX_EVENTS {
                self.events.remove(0);
            }
            self.events.push(Event {
                at,
                kind: kind.into(),
            });
        }
    }
    pub fn add(&mut self, email: &str, nickname: &str) -> Result<()> {
        let key = email_key(email)?;
        label(nickname, 96)?;
        ensure!(!self.accounts.contains_key(&key), "already registered");
        ensure!(
            self.accounts.len() < MAX_ACCOUNTS,
            "registration limit reached"
        );
        self.accounts.insert(
            key,
            Account {
                label: nickname.into(),
                last: None,
                notified: BTreeMap::new(),
            },
        );
        self.event("Account registered", Timestamp::now());
        Ok(())
    }
    pub fn remove(&mut self, email: &str) -> Result<()> {
        let key = email_key(email)?;
        ensure!(self.accounts.remove(&key).is_some(), "unknown account");
        if self.last_identity.as_ref() == Some(&key) {
            self.last_identity = None;
        }
        self.event("Registration removed", Timestamp::now());
        Ok(())
    }
    pub fn observe(&mut self, mut report: Report, now: Timestamp) -> Result<Update> {
        report.validate(now)?;
        let registered = report
            .email
            .as_ref()
            .filter(|k| self.accounts.contains_key(*k))
            .cloned();
        let changed = self.last_identity != registered;
        self.last_identity = registered.clone();
        let Some(account) = registered.and_then(|k| self.accounts.get_mut(&k)) else {
            return Ok(Update {
                changed,
                replenished: false,
            });
        };
        let previous = account.last.as_ref();
        if previous.is_some_and(|o| o.report == report && (now.as_second() - o.at.as_second()) < 30)
        {
            return Ok(Update {
                changed,
                replenished: false,
            });
        }
        let mut events = vec![];
        if changed {
            events.push("Registered identity observed");
        }
        for (key, b) in &report.quota {
            let old = previous.and_then(|p| p.report.quota.get(key));
            if b.exhausted() && !old.is_some_and(Bucket::exhausted) {
                events.push("Quota exhausted");
            }
            if old.is_some_and(Bucket::exhausted)
                && !b.exhausted()
                && (b.remaining_fraction.is_some_and(|v| v > 0.0)
                    || b.remaining_amount.is_some_and(|v| v > 0.0))
            {
                events.push("Quota replenished");
            }
        }
        if report.agent_state.as_deref() == Some("error")
            && previous.and_then(|p| p.report.agent_state.as_deref()) != Some("error")
        {
            events.push("Runtime reported error");
        }
        account.notified.retain(|k, t| {
            report
                .quota
                .get(k)
                .is_some_and(|b| b.exhausted() && b.reset_time == Some(*t))
        });
        account.last = Some(Observation { at: now, report });
        events.dedup();
        let replenished = events.contains(&"Quota replenished");
        for e in events {
            self.event(e, now);
        }
        Ok(Update {
            changed: true,
            replenished,
        })
    }
    pub fn due(&mut self, now: Timestamp) -> bool {
        let mut due = false;
        for a in self.accounts.values_mut() {
            if let Some(last) = &a.last {
                for (k, b) in &last.report.quota {
                    if let Some(reset) = b
                        .reset_time
                        .filter(|t| b.exhausted() && *t <= now && a.notified.get(k) != Some(t))
                    {
                        a.notified.insert(k.clone(), reset);
                        due = true;
                    }
                }
            }
        }
        if due {
            self.event("Reported quota reset time reached", now);
        }
        due
    }
}
