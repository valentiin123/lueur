use noolum_learn::contract::*;
use noolum_learn::memory::*;
use noolum_learn::round::{items, round};
use noolum_learn::save::{Course, LoadError, Save, load, store};
use serde_json::{Value, json};

const COURSE: &str = include_str!("fixtures/course.txt");
const PACK: &str = include_str!("fixtures/pack.json");
const OK: Event = Event::Tried { correct: true, hint: false };
const KO: Event = Event::Tried { correct: false, hint: false };
const DAY: i64 = 86_400;

fn pack() -> Value {
    serde_json::from_str(PACK).unwrap()
}

fn parse(value: &Value) -> Result<Analysis, ImportError> {
    let body = json!({"choices":[{"message":{"content":value.to_string()},"finish_reason":"stop"}]});
    parse_analysis(200, body.to_string().as_bytes())
}

#[test]
fn malformed_notions_are_rejected_one_by_one() {
    let edits: [(usize, &str, Value); 8] = [
        (0, "/id", json!("../x")),
        (0, "/label", json!("a\u{202e}b")),
        (0, "/content/steps", json!([])),
        (0, "/content/kind", json!("quiz")),
        (1, "/content/cases/0/category", json!(9)),
        (1, "/content/cases/0/category", json!(-1)),
        (2, "/content/events/0/year", json!(1789)),
        (2, "/content/events/0/text", json!("Sacre de 1804")),
    ];
    for (notion, pointer, bad) in edits {
        let mut p = pack();
        *p["notions"][notion].pointer_mut(pointer).unwrap() = bad;
        let a = parse(&p).unwrap();
        assert_eq!((a.notions.len(), a.rejected.len()), (2, 1), "{pointer}");
    }
    for pointer in ["", "/content", "/content/steps/0"] {
        let mut p = pack();
        p["notions"][0].pointer_mut(pointer).unwrap()["extra"] = json!(1);
        assert_eq!(parse(&p).unwrap().rejected.len(), 1, "unknown field in {pointer:?}");
    }
    let mut p = pack();
    p["extra"] = json!(1);
    assert!(parse(&p).is_err());
    p = pack();
    p["schema"] = json!(2);
    assert!(parse(&p).is_err());
    p = pack();
    p["notions"] = json!([]);
    assert_eq!(parse(&p).unwrap_err(), ImportError::NothingUsable);
}

#[test]
fn ungrounded_notions_are_kept_but_never_played() {
    for (pointer, bad) in [
        ("/notions/0/content/steps/0/quote", json!("L'eau gèle sur la Lune.")),
        ("/notions/2/content/events/0/year", json!(1805)),
        ("/notions/1/excerpt", json!("le")),
    ] {
        let mut p = pack();
        *p.pointer_mut(pointer).unwrap() = bad;
        let mut save = Save::default();
        save.add_course(Course::new(COURSE, parse(&p).unwrap()));
        assert_eq!(save.courses[0].notions.len(), 3);
        assert_eq!(save.playable().len(), 2, "{pointer}");
    }
}

#[test]
fn pairs_give_one_item_each() {
    let text = "Un nom désigne. Un verbe conjugue. Un adjectif qualifie. Un adverbe modifie.";
    let pair = |t: &str, m: &str, q: &str| json!({"term":t,"meaning":m,"quote":q});
    let notion: noolum_learn::schema::Notion = serde_json::from_value(json!({
        "id":"n","label":"Classes","excerpt":"Un nom désigne.","explanation":"x",
        "content":{"kind":"pairs","pairs":[
            pair("nom","désigne","Un nom désigne."), pair("verbe","se conjugue","Un verbe conjugue."),
            pair("adjectif","qualifie","Un adjectif qualifie."), pair("adverbe","modifie","Un adverbe modifie.")]}
    })).unwrap();
    notion.check_structure().unwrap();
    assert!(notion.grounding_problems(&noolum_learn::schema::normalize(text)).is_empty());
    let list = items("c", &notion);
    assert_eq!(list.len(), 4);
    for item in list {
        let r = round(&notion, item.part, 3);
        assert_eq!(r.pieces.len(), 4);
        assert!(r.check(r.solution()));
    }
}

#[test]
fn ordering_is_never_shown_solved_and_dates_decide_history() {
    let a = parse(&pack()).unwrap();
    for seed in 0..500 {
        let r = round(&a.notions[2], 0, seed);
        assert_ne!(r.solution(), [0, 1, 2, 3]);
        let order: Vec<&str> = r.solution().iter().map(|&i| r.pieces[i].as_str()).collect();
        assert_eq!(order[0], "Prise de la Bastille");
        assert_eq!(order[3], "Napoléon devient empereur");
        let sort = round(&a.notions[1], 0, seed);
        assert_eq!(sort.solution().iter().filter(|&&c| c == 0).count(), 2);
    }
}

#[test]
fn only_spaced_unaided_recall_counts() {
    let mut t = Tracker::default();
    assert_eq!(t.record("a", 0, OK), Verdict::Discovery);
    assert!(t.item("a").unwrap().state.is_none());
    assert_eq!(t.record("a", 10, OK), Verdict::NotCounted);
    assert_eq!(t.record("a", 600, Event::Tried { correct: true, hint: true }), Verdict::Missed);
    t.record("a", 700, Event::Shown);
    assert_eq!(t.record("a", 750, OK), Verdict::NotCounted);
    assert_eq!(t.record("a", 2000, OK), Verdict::Counted);
    // Not due and under 12 h: no farming.
    assert_eq!(t.record("a", 2600, OK), Verdict::NotCounted);
    assert_eq!(t.record("a", 2000 + EARLY_GAP_S + 600, OK), Verdict::Counted);
    // Clock moved backwards.
    assert_eq!(t.record("a", 0, OK), Verdict::NotCounted);
}

#[test]
fn intervals_grow_with_success_and_shrink_with_failure() {
    let mut t = Tracker::default();
    t.record("a", 0, OK);
    let stability = |t: &Tracker| t.item("a").unwrap().state.unwrap().stability;
    let mut at = 0;
    let mut previous = 0.0;
    for _ in 0..4 {
        at += (previous as i64 + 1) * DAY;
        assert_eq!(t.record("a", at, OK), Verdict::Counted);
        assert!(stability(&t) > previous);
        previous = stability(&t);
    }
    assert!(!t.item("a").unwrap().is_due(at + DAY));
    assert!(t.item("a").unwrap().is_due(at + 2 * previous as i64 * DAY + DAY));
    t.record("a", at + DAY, KO);
    assert!(stability(&t) < previous);
    let replayed = Tracker::replay(t.journal().to_vec());
    assert_eq!(replayed.item("a").unwrap().state, t.item("a").unwrap().state);
}

#[test]
fn plan_serves_due_then_new_then_early() {
    let mut t = Tracker::default();
    for key in ["old", "fresh_done"] {
        t.record(key, 0, OK);
    }
    t.record("old", 600, KO);
    t.record("fresh_done", 30 * DAY, OK);
    let now = 30 * DAY + 3600;
    assert_eq!(t.plan(&["fresh_done", "n1", "old", "n2"], now, 4, 1), ["old", "n1"]);
    assert!(t.plan(&["fresh_done"], now, 4, 3).is_empty());
    assert_eq!(t.plan(&["fresh_done"], now + EARLY_GAP_S, 4, 3), ["fresh_done"]);
}

#[test]
fn set_aside_and_reimport() {
    let mut save = Save::default();
    save.add_course(Course::new(COURSE, parse(&pack()).unwrap()));
    let keys: Vec<String> = save.playable().iter().map(|(_, _, i)| i.key.clone()).collect();
    save.add_course(Course::new(COURSE, parse(&pack()).unwrap()));
    assert_eq!(save.courses.len(), 1);
    assert_eq!(keys, save.playable().iter().map(|(_, _, i)| i.key.clone()).collect::<Vec<_>>());
    save.set_aside.insert(keys[0].clone());
    assert_eq!(save.playable().len(), 2);
}

#[test]
fn damaged_and_newer_saves() {
    let dir = std::env::temp_dir().join(format!("noolum-rules-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("learning.json");
    assert_eq!(load(&path).unwrap().save, Save::default());
    let mut save = Save::default();
    store(&path, &save).unwrap();
    save.learning_enabled = true;
    store(&path, &save).unwrap();
    std::fs::write(&path, "{cut").unwrap();
    let loaded = load(&path).unwrap();
    assert!(loaded.recovered && !loaded.save.learning_enabled);
    // A damaged main file must not replace the good backup.
    store(&path, &save).unwrap();
    assert!(load(&path).unwrap().save.learning_enabled);
    std::fs::write(&path, "{\"version\":99}").unwrap();
    assert!(matches!(load(&path), Err(LoadError::Newer(99))));
    std::fs::remove_dir_all(dir).unwrap();
}

#[test]
fn address_and_inputs() {
    let full = "https://omni.example/v1/chat/completions";
    assert_eq!(endpoint("https://omni.example/v1/").unwrap(), full);
    assert_eq!(endpoint(" https://omni.example ").unwrap(), full);
    for bad in ["http://omni.example", "ftp://x", "https://", "https://u@h", "https://h?k=1", "http://127.0.0.1.evil.example"] {
        assert_eq!(endpoint(bad), Err(ImportError::BadAddress), "{bad}");
    }
    assert_eq!(analysis_body("m", "  "), Err(ImportError::EmptyCourse));
    assert_eq!(analysis_body("m", &"é".repeat(MAX_SOURCE_CHARS + 1)), Err(ImportError::TooLong));
    let body = transcription_body("m", "image/png", b"Ma").unwrap();
    assert!(body.contains("data:image/png;base64,TWE="));
    assert_eq!(transcription_body("m", "text/html", b"x"), Err(ImportError::ImageType));
}
