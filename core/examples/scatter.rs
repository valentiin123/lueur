//! Loading of a packed file the two ways, on real files: equality, time, peak
//! memory. usage: scatter <file.npk> <pieces.txt> check|full|scatter
//! `pieces.txt` (scripts/pieces.py): one "call offset length g|t" line per piece
//! the engine wants; calls are made one after the other; g: written in place,
//! t: handed to a texture.
use lueur_core::pack::{self, Piece};
use std::sync::Mutex;

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let data = std::fs::read(&a[0]).unwrap();
    let lines: Vec<(usize, (usize, usize, bool))> = std::fs::read_to_string(&a[1])
        .unwrap()
        .lines()
        .map(|l| {
            let mut w = l.split(' ');
            let mut n = || w.next().unwrap().parse::<usize>().unwrap();
            let (call, offset, length) = (n(), n(), n());
            (call, (offset, length, w.next() == Some("g")))
        })
        .collect();
    let last = lines.last().unwrap().0;
    let wanted: Vec<(usize, usize, bool)> = lines.iter().filter(|l| l.0 == last).map(|l| l.1).collect();
    // What the GPU keeps, in both ways.
    let gpu: Vec<Mutex<Vec<u8>>> = wanted.iter().map(|w| Mutex::new(vec![1; w.1])).collect();
    let start = std::time::Instant::now();
    if a[2] == "full" {
        // Before: the whole file decoded, then copied.
        let all = pack::load(&data).unwrap();
        // One worker a core, as `concurrentPerform` did.
        let next = std::sync::atomic::AtomicUsize::new(0);
        std::thread::scope(|scope| {
            for _ in 0..std::thread::available_parallelism().map_or(1, |n| n.get()) {
                scope.spawn(|| loop {
                    let i = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    let Some(w) = wanted.get(i) else { break };
                    gpu[i].lock().unwrap().copy_from_slice(&all[w.0..w.0 + w.1]);
                });
            }
        });
    } else {
        // The headers and small sections, as the engine reads them first.
        for call in 0..last {
            let spans: Vec<_> = lines.iter().filter(|l| l.0 == call).map(|l| l.1).collect();
            let mut out: Vec<Vec<u8>> = spans.iter().map(|w| vec![0; w.1]).collect();
            let pieces = out.iter_mut().zip(&spans).map(|(o, w)| Piece { offset: w.0, length: w.1, into: Some(o) });
            assert!(pack::scatter(&data, pieces.collect(), &|_, _| {}));
            if a[2] == "check" {
                let all = pack::load(&data).unwrap();
                assert!(out.iter().zip(&spans).all(|(o, w)| o[..] == all[w.0..w.0 + w.1]), "call {call}");
            }
        }
        // Buffers are written in place; textures are copied by the sink.
        let mut held: Vec<_> = gpu.iter().zip(&wanted).map(|(g, w)| w.2.then(|| g.lock().unwrap())).collect();
        let pieces = held
            .iter_mut()
            .zip(&wanted)
            .map(|(h, w)| Piece { offset: w.0, length: w.1, into: h.as_mut().map(|h| &mut h[..]) })
            .collect();
        let check = a[2] == "check";
        let reference = check.then(|| pack::load(&data).unwrap());
        let seen = Mutex::new(0);
        assert!(pack::scatter(&data, pieces, &|i, bytes| {
            if let Some(r) = &reference {
                assert_eq!(bytes, &r[wanted[i].0..][..wanted[i].1], "texture piece {i}");
                *seen.lock().unwrap() += 1;
            } else {
                // Stands for `replace`, which copies.
                gpu[i].lock().unwrap().copy_from_slice(bytes);
            }
        }));
        if let Some(r) = &reference {
            for (h, w) in held.iter().zip(&wanted).filter(|(_, w)| w.2) {
                assert_eq!(&h.as_ref().unwrap()[..], &r[w.0..][..w.1], "buffer piece at {}", w.0);
            }
            assert_eq!(*seen.lock().unwrap(), wanted.iter().filter(|w| !w.2).count());
            println!("equal: {} pieces", wanted.len());
            return;
        }
    }
    let ms = start.elapsed().as_secs_f64() * 1e3;
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let peak = status.lines().find(|l| l.starts_with("VmHWM")).unwrap_or("");
    println!("{ms:.0} ms {peak}");
}
