//! What the model may produce, and the checks it must pass.
//!
//! The model output is untrusted. A structurally wrong notion is rejected. A
//! well-formed one whose quotes are not in the course is kept read-only: it is
//! shown in the notebook and never drives progress. A quote found in the course
//! does not prove the answer is right, so the player can always open the source.

use std::collections::HashSet;

use serde::{Deserialize, Serialize};

pub const SCHEMA_VERSION: u32 = 1;
pub const MAX_NOTIONS: usize = 60;
const MIN_QUOTE: usize = 12;
const MAX_QUOTE: usize = 600;
const MAX_TEXT: usize = 160;
const MAX_EXPLANATION: usize = 500;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Notion {
    pub id: String,
    pub label: String,
    /// Passage of the course that states the notion.
    pub excerpt: String,
    /// Shown after the answer: why it is so.
    pub explanation: String,
    pub content: Content,
}

/// The structure of the knowledge is the rule of the game mechanic.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum Content {
    /// Ordered steps: process, cause chain, procedure, reasoning.
    Sequence { steps: Vec<Step> },
    /// Dated events.
    Timeline { events: Vec<Event> },
    /// Confusable categories and cases to tell apart.
    Sort { categories: Vec<String>, cases: Vec<Case> },
    /// Term and meaning: fallback that fits any subject.
    Pairs { pairs: Vec<Pair> },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Step {
    pub text: String,
    pub quote: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Event {
    pub text: String,
    pub year: i32,
    pub quote: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Case {
    pub text: String,
    /// Index into `categories`.
    pub category: usize,
    /// Course passage that justifies the category.
    pub quote: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Pair {
    pub term: String,
    pub meaning: String,
    pub quote: String,
}

/// Lowercase, single spaces, plain apostrophes, line-break hyphens joined.
pub fn normalize(text: &str) -> String {
    let joined = text
        .replace('\u{ad}', "")
        .replace("-\r\n", "")
        .replace("-\n", "");
    let folded: String = joined
        .chars()
        .map(|c| if c == '\u{2019}' { '\'' } else { c })
        .flat_map(char::to_lowercase)
        .collect();
    folded.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn text_ok(name: &str, value: &str, max: usize) -> Result<(), String> {
    let hidden = |c: char| {
        c.is_control() || matches!(c, '\u{200b}'..='\u{200f}' | '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}')
    };
    // Quotes may span lines; displayed strings may not carry hidden characters.
    let bad = value.chars().any(|c| hidden(c) && !(max == MAX_QUOTE && c.is_whitespace()));
    if value.trim().is_empty() || value.chars().count() > max || bad {
        return Err(format!("{name}: empty, too long or hidden characters"));
    }
    Ok(())
}

fn distinct<'a>(name: &str, values: impl Iterator<Item = &'a str>) -> Result<(), String> {
    let mut seen = HashSet::new();
    for v in values {
        if !seen.insert(normalize(v)) {
            return Err(format!("{name}: duplicate"));
        }
    }
    Ok(())
}

fn count(name: &str, n: usize, min: usize, max: usize) -> Result<(), String> {
    if (min..=max).contains(&n) {
        Ok(())
    } else {
        Err(format!("{name}: {n} elements, expected {min} to {max}"))
    }
}

impl Notion {
    /// Structural rules. Minimum sizes keep blind guessing unlikely.
    pub fn check_structure(&self) -> Result<(), String> {
        let id_ok = (1..=32).contains(&self.id.len())
            && self.id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-');
        if !id_ok {
            return Err("id: ascii letters, digits, - and _ only".into());
        }
        text_ok("label", &self.label, MAX_TEXT)?;
        text_ok("excerpt", &self.excerpt, MAX_QUOTE)?;
        text_ok("explanation", &self.explanation, MAX_EXPLANATION)?;
        for quote in self.quotes() {
            text_ok("quote", quote, MAX_QUOTE)?;
        }
        match &self.content {
            Content::Sequence { steps } => {
                count("steps", steps.len(), 4, 7)?;
                for s in steps {
                    text_ok("step", &s.text, MAX_TEXT)?;
                }
                distinct("steps", steps.iter().map(|s| s.text.as_str()))
            }
            Content::Timeline { events } => {
                count("events", events.len(), 4, 7)?;
                let mut years = HashSet::new();
                for e in events {
                    text_ok("event", &e.text, MAX_TEXT)?;
                    if e.year == 0 || e.year.unsigned_abs() > 100_000 || !years.insert(e.year) {
                        return Err("year: zero, out of range or duplicate".into());
                    }
                    if has_number(&e.text, e.year.unsigned_abs()) {
                        return Err("event: the text gives its own date away".into());
                    }
                }
                distinct("events", events.iter().map(|e| e.text.as_str()))
            }
            Content::Sort { categories, cases } => {
                count("categories", categories.len(), 2, 3)?;
                count("cases", cases.len(), 4, 12)?;
                for c in categories {
                    text_ok("category", c, MAX_TEXT)?;
                }
                for c in cases {
                    text_ok("case", &c.text, MAX_TEXT)?;
                    if c.category >= categories.len() {
                        return Err("case: unknown category".into());
                    }
                }
                if (0..categories.len()).any(|i| cases.iter().filter(|c| c.category == i).count() < 2) {
                    return Err("cases: at least two per category".into());
                }
                distinct("categories", categories.iter().map(String::as_str))?;
                distinct("cases", cases.iter().map(|c| c.text.as_str()))
            }
            Content::Pairs { pairs } => {
                count("pairs", pairs.len(), 4, 12)?;
                for p in pairs {
                    text_ok("term", &p.term, MAX_TEXT)?;
                    text_ok("meaning", &p.meaning, MAX_TEXT)?;
                }
                distinct("terms", pairs.iter().map(|p| p.term.as_str()))?;
                distinct("meanings", pairs.iter().map(|p| p.meaning.as_str()))
            }
        }
    }

    fn quotes(&self) -> Vec<&str> {
        match &self.content {
            Content::Sequence { steps } => steps.iter().map(|s| s.quote.as_str()).collect(),
            Content::Timeline { events } => events.iter().map(|e| e.quote.as_str()).collect(),
            Content::Sort { cases, .. } => cases.iter().map(|c| c.quote.as_str()).collect(),
            Content::Pairs { pairs } => pairs.iter().map(|p| p.quote.as_str()).collect(),
        }
    }

    /// Reasons why the notion may not drive progress; empty means playable.
    /// `source` must already be [`normalize`]d.
    pub fn grounding_problems(&self, source: &str) -> Vec<String> {
        let mut problems = Vec::new();
        for quote in std::iter::once(self.excerpt.as_str()).chain(self.quotes()) {
            let q = normalize(quote);
            if q.chars().count() < MIN_QUOTE || !source.contains(&q) {
                problems.push(format!("quote not found in the course: {quote}"));
            }
        }
        match &self.content {
            Content::Timeline { events } => {
                for e in events {
                    if !has_number(&e.quote, e.year.unsigned_abs()) {
                        problems.push(format!("year {} absent from its quote", e.year));
                    }
                }
            }
            Content::Pairs { pairs } => {
                for p in pairs {
                    if !normalize(&p.quote).contains(&normalize(&p.term)) {
                        problems.push(format!("term {} absent from its quote", p.term));
                    }
                }
            }
            Content::Sequence { .. } | Content::Sort { .. } => {}
        }
        problems
    }
}

/// Whole-number match, so that 789 is not found inside 1789.
fn has_number(text: &str, n: u32) -> bool {
    let wanted = n.to_string();
    text.split(|c: char| !c.is_ascii_digit()).any(|run| run == wanted)
}
