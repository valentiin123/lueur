//! Courses, set-aside items and journal on the device. No key, ever.

use std::collections::BTreeSet;
use std::fs::{self, File};
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

use crate::contract::Analysis;
use crate::fnv1a;
use crate::memory::Entry;
use crate::round::{Item, items};
use crate::schema::{Notion, normalize};

pub const SAVE_VERSION: u32 = 1;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Course {
    pub id: String,
    pub title: String,
    pub source: String,
    pub notions: Vec<Notion>,
}

impl Course {
    pub fn new(source: &str, analysis: Analysis) -> Self {
        Self {
            id: format!("{:016x}", fnv1a(&normalize(source))),
            title: analysis.title,
            source: source.into(),
            notions: analysis.notions,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Save {
    pub version: u32,
    pub learning_enabled: bool,
    pub courses: Vec<Course>,
    /// Items the player marked wrong or unclear: out of the game.
    pub set_aside: BTreeSet<String>,
    pub journal: Vec<Entry>,
}

impl Default for Save {
    fn default() -> Self {
        Self {
            version: SAVE_VERSION,
            learning_enabled: false,
            courses: Vec::new(),
            set_aside: BTreeSet::new(),
            journal: Vec::new(),
        }
    }
}

impl Save {
    /// Importing the same text again replaces its notions; identical items keep
    /// their memory.
    pub fn add_course(&mut self, course: Course) {
        self.courses.retain(|c| c.id != course.id);
        self.courses.push(course);
    }

    /// Items allowed to drive progress, recomputed from the source each time.
    pub fn playable(&self) -> Vec<(&Course, &Notion, Item)> {
        let mut out = Vec::new();
        for course in &self.courses {
            let source = normalize(&course.source);
            for notion in &course.notions {
                if notion.check_structure().is_ok() && notion.grounding_problems(&source).is_empty() {
                    for item in items(&course.id, notion) {
                        if !self.set_aside.contains(&item.key) {
                            out.push((course, notion, item));
                        }
                    }
                }
            }
        }
        out
    }
}

#[derive(Debug)]
pub enum LoadError {
    Io(io::Error),
    Corrupt,
    /// Written by a newer game: must not be overwritten.
    Newer(u32),
}

#[derive(Debug)]
pub struct Loaded {
    pub save: Save,
    /// The main file was unreadable and the previous one was used.
    pub recovered: bool,
}

fn sibling(path: &Path, suffix: &str) -> PathBuf {
    let mut name = path.as_os_str().to_owned();
    name.push(suffix);
    name.into()
}

fn read(path: &Path) -> Result<Save, LoadError> {
    let bytes = fs::read(path).map_err(LoadError::Io)?;
    #[derive(Deserialize)]
    struct Header {
        version: u32,
    }
    let header: Header = serde_json::from_slice(&bytes).map_err(|_| LoadError::Corrupt)?;
    if header.version > SAVE_VERSION {
        return Err(LoadError::Newer(header.version));
    }
    serde_json::from_slice(&bytes).map_err(|_| LoadError::Corrupt)
}

pub fn load(path: &Path) -> Result<Loaded, LoadError> {
    let fresh = |save| Loaded { save, recovered: false };
    let error = match read(path) {
        Ok(save) => return Ok(fresh(save)),
        Err(LoadError::Newer(v)) => return Err(LoadError::Newer(v)),
        Err(e) => e,
    };
    let missing = matches!(&error, LoadError::Io(e) if e.kind() == io::ErrorKind::NotFound);
    match read(&sibling(path, ".bak")) {
        Ok(save) => Ok(Loaded { save, recovered: true }),
        Err(LoadError::Io(e)) if missing && e.kind() == io::ErrorKind::NotFound => {
            Ok(fresh(Save::default()))
        }
        Err(_) => Err(error),
    }
}

/// Atomic replace; the previous readable file is kept as `.bak`.
pub fn store(path: &Path, save: &Save) -> io::Result<()> {
    let tmp = sibling(path, ".tmp");
    let mut file = File::create(&tmp)?;
    file.write_all(&serde_json::to_vec(save)?)?;
    file.sync_all()?;
    if read(path).is_ok() {
        fs::rename(path, sibling(path, ".bak"))?;
    }
    fs::rename(&tmp, path)
}
