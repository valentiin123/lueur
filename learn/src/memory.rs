//! Spaced recall. The journal of attempts is the only truth: the memory state
//! is replayed from it, so the rules or the model can change later.

use std::collections::BTreeMap;

use fsrs::{FSRS, FSRS6_DEFAULT_DECAY, FSRS6_DEFAULT_PARAMETERS, MemoryState, current_retrievability};
use serde::{Deserialize, Serialize};

pub const DESIRED_RETENTION: f32 = 0.9;
/// A recall counts only after doing something else (design setting, untested).
pub const MIN_GAP_S: i64 = 120;
/// An item not yet due counts at most once per this delay (design setting).
pub const EARLY_GAP_S: i64 = 12 * 3600;
const DAY_S: f32 = 86_400.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Event {
    /// The answer was displayed (worked example, correction, source opened).
    Shown,
    /// The player answered. `hint` covers any help.
    Tried { correct: bool, hint: bool },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Entry {
    pub item: String,
    /// Unix seconds.
    pub at: i64,
    pub event: Event,
}

#[derive(Debug, Clone, Copy)]
pub struct ItemMemory {
    /// `None` until a first graded recall.
    pub state: Option<MemoryState>,
    pub last_graded: i64,
    pub last_exposure: i64,
    pub last_counted: Option<i64>,
}

impl ItemMemory {
    /// Predicted probability of recall.
    pub fn retrievability(&self, now: i64) -> Option<f32> {
        let days = (now - self.last_graded).max(0) as f32 / DAY_S;
        self.state
            .map(|s| current_retrievability(s, days, FSRS6_DEFAULT_DECAY))
    }

    pub fn is_due(&self, now: i64) -> bool {
        self.retrievability(now).is_none_or(|r| r <= DESIRED_RETENTION)
    }
}

/// What an attempt is worth for the game.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Verdict {
    /// First contact: a guess, never counted nor graded.
    Discovery,
    /// Correct, unaided, spaced: opens progress.
    Counted,
    /// Correct but aided or too soon.
    NotCounted,
    Missed,
}

#[derive(Debug, Default)]
pub struct Tracker {
    items: BTreeMap<String, ItemMemory>,
    journal: Vec<Entry>,
}

impl Tracker {
    pub fn replay(journal: Vec<Entry>) -> Self {
        let mut tracker = Self::default();
        for entry in journal {
            tracker.record(&entry.item, entry.at, entry.event);
        }
        tracker
    }

    pub fn journal(&self) -> &[Entry] {
        &self.journal
    }

    pub fn item(&self, key: &str) -> Option<&ItemMemory> {
        self.items.get(key)
    }

    /// Appends the event and returns its verdict (`NotCounted` for `Shown`).
    pub fn record(&mut self, key: &str, at: i64, event: Event) -> Verdict {
        self.journal.push(Entry { item: key.into(), at, event });
        let known = self.items.contains_key(key);
        let memory = self.items.entry(key.into()).or_insert(ItemMemory {
            state: None,
            last_graded: at,
            last_exposure: at,
            last_counted: None,
        });
        let Event::Tried { correct, hint } = event else {
            memory.last_exposure = at;
            return Verdict::NotCounted;
        };
        if !known {
            return Verdict::Discovery;
        }
        let success = correct && !hint;
        // A device clock moved backwards reads as "no time elapsed".
        let spaced = at - memory.last_exposure >= MIN_GAP_S;
        let allowed = match memory.last_counted {
            Some(last) => memory.is_due(at) || at - last >= EARLY_GAP_S,
            None => true,
        };
        let verdict = match (success, spaced && allowed) {
            (false, _) => Verdict::Missed,
            (true, true) => Verdict::Counted,
            (true, false) => Verdict::NotCounted,
        };
        // An immediate success says nothing about memory: do not grade it.
        if !success || spaced {
            let days = (at - memory.last_graded).max(0) as f32 / DAY_S;
            let model = FSRS::new(&FSRS6_DEFAULT_PARAMETERS).expect("default parameters");
            if let Ok(next) = model.next_states_with_elapsed_days(memory.state, DESIRED_RETENTION, days) {
                let chosen = if success { next.good } else { next.again };
                memory.state = Some(chosen.memory);
                memory.last_graded = at;
            }
        }
        if verdict == Verdict::Counted {
            memory.last_counted = Some(at);
        }
        memory.last_exposure = at;
        verdict
    }

    /// What to place on the player's way, most fragile first: due items, then up
    /// to `max_new` unseen ones, and only if nothing else, early recalls.
    pub fn plan<'a>(&self, keys: &[&'a str], now: i64, max: usize, max_new: usize) -> Vec<&'a str> {
        let mut due = Vec::new();
        let mut fresh = Vec::new();
        let mut early = Vec::new();
        for &key in keys {
            let Some(m) = self.items.get(key) else {
                fresh.push(key);
                continue;
            };
            if now - m.last_exposure < MIN_GAP_S {
                continue;
            }
            let r = m.retrievability(now).unwrap_or(0.0);
            if m.is_due(now) {
                due.push((r, key));
            } else if m.last_counted.is_none_or(|t| now - t >= EARLY_GAP_S) {
                early.push((r, key));
            }
        }
        due.sort_by(|a, b| a.0.total_cmp(&b.0));
        early.sort_by(|a, b| a.0.total_cmp(&b.0));
        let mut out: Vec<&str> = due.into_iter().map(|(_, k)| k).take(max).collect();
        let room = (max - out.len()).min(max_new);
        out.extend(fresh.into_iter().take(room));
        if out.is_empty() {
            out.extend(early.into_iter().map(|(_, k)| k).take(max));
        }
        out
    }
}
