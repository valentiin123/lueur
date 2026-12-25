//! One recall as the world presents it: shuffled objects, and the check.

use crate::fnv1a;
use crate::schema::{Content, Notion};

const SORT_CASES: usize = 6;

/// A schedulable piece of knowledge.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Item {
    /// Changes when the knowledge changes: a corrected item starts afresh.
    pub key: String,
    /// Pair index for `Pairs`, 0 otherwise.
    pub part: usize,
}

pub fn items(course_id: &str, notion: &Notion) -> Vec<Item> {
    let key = |text: String| format!("{course_id}/{:016x}", fnv1a(&text));
    match &notion.content {
        Content::Pairs { pairs } => pairs
            .iter()
            .enumerate()
            .map(|(part, p)| Item { key: key(format!("{}\u{1}{}", p.term, p.meaning)), part })
            .collect(),
        content => vec![Item {
            key: key(serde_json::to_string(content).expect("plain data")),
            part: 0,
        }],
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Round {
    /// Fixed supports: category names, or the term asked for.
    pub anchors: Vec<String>,
    /// Movable objects, shuffled.
    pub pieces: Vec<String>,
    solution: Vec<usize>,
}

impl Round {
    /// The answer is, for sequence and timeline, the piece indices in order;
    /// for sort, the category of each piece; for pairs, the chosen piece.
    pub fn check(&self, answer: &[usize]) -> bool {
        answer == self.solution
    }

    pub fn solution(&self) -> &[usize] {
        &self.solution
    }
}

struct Rng(u64);

impl Rng {
    fn below(&mut self, n: usize) -> usize {
        // SplitMix64.
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((z ^ (z >> 31)) % n as u64) as usize
    }

    fn shuffled(&mut self, n: usize) -> Vec<usize> {
        let mut v: Vec<usize> = (0..n).collect();
        for i in (1..n).rev() {
            v.swap(i, self.below(i + 1));
        }
        v
    }
}

/// `seed` must change at each presentation so positions are not memorised.
/// `notion` must have passed `check_structure`, `part` come from [`items`].
pub fn round(notion: &Notion, part: usize, seed: u64) -> Round {
    let mut rng = Rng(seed);
    match &notion.content {
        Content::Sequence { steps } => ordering(&mut rng, steps.iter().map(|s| &s.text).collect()),
        Content::Timeline { events } => {
            let mut sorted: Vec<_> = events.iter().collect();
            sorted.sort_by_key(|e| e.year);
            ordering(&mut rng, sorted.into_iter().map(|e| &e.text).collect())
        }
        Content::Sort { categories, cases } => {
            // Two of each category first, then fill up to the round size.
            let order = rng.shuffled(cases.len());
            let mut picked = Vec::new();
            for c in 0..categories.len() {
                picked.extend(order.iter().copied().filter(|&i| cases[i].category == c).take(2));
            }
            for &i in &order {
                if picked.len() < SORT_CASES && !picked.contains(&i) {
                    picked.push(i);
                }
            }
            let mixed: Vec<usize> = rng.shuffled(picked.len()).into_iter().map(|i| picked[i]).collect();
            Round {
                anchors: categories.clone(),
                pieces: mixed.iter().map(|&i| cases[i].text.clone()).collect(),
                solution: mixed.iter().map(|&i| cases[i].category).collect(),
            }
        }
        Content::Pairs { pairs } => {
            let others: Vec<usize> = (0..pairs.len()).filter(|&i| i != part).collect();
            let mut shown: Vec<usize> = rng.shuffled(others.len()).into_iter().take(3).map(|i| others[i]).collect();
            let at = rng.below(shown.len() + 1);
            shown.insert(at, part);
            Round {
                anchors: vec![pairs[part].term.clone()],
                pieces: shown.iter().map(|&i| pairs[i].meaning.clone()).collect(),
                solution: vec![at],
            }
        }
    }
}

fn ordering(rng: &mut Rng, right: Vec<&String>) -> Round {
    let mut shown = rng.shuffled(right.len());
    // Never present the answer ready-made.
    if shown.iter().enumerate().all(|(i, &v)| i == v) {
        shown.rotate_left(1);
    }
    let mut solution = vec![0; right.len()];
    for (position, &rank) in shown.iter().enumerate() {
        solution[rank] = position;
    }
    Round {
        anchors: Vec::new(),
        pieces: shown.iter().map(|&i| right[i].clone()).collect(),
        solution,
    }
}
