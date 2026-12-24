//! World generation on Rust threads. GDScript queues jobs and polls results, so
//! no engine object is ever touched off the main thread.

use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;

use godot::prelude::*;
use lueur_core::world::scatter::{self, Kind, STRIDE};
use lueur_core::world::terrain::World;
use lueur_core::world::tile::{self, Mesh, Tile};

enum Job {
    Tile { id: i64, x: f32, z: f32, size: f32, quads: usize },
    Scatter { id: i64, kind: Kind, x: f32, z: f32, size: f32 },
}

enum Done {
    Tile(i64, Box<Tile>),
    Scatter(i64, Vec<Vec<f32>>),
}

struct Pool {
    jobs: Option<Sender<Job>>,
    done: Receiver<Done>,
    threads: Vec<JoinHandle<()>>,
}

impl Pool {
    fn new(world: World, count: usize) -> Self {
        let (jobs, job_rx) = channel::<Job>();
        let (done_tx, done) = channel::<Done>();
        let job_rx = Arc::new(Mutex::new(job_rx));
        let threads = (0..count)
            .map(|_| {
                let job_rx = Arc::clone(&job_rx);
                let done_tx = done_tx.clone();
                std::thread::spawn(move || {
                    loop {
                        let job = match job_rx.lock() {
                            Ok(rx) => rx.recv(),
                            Err(_) => break,
                        };
                        let Ok(job) = job else { break };
                        let result = match job {
                            Job::Tile { id, x, z, size, quads } => {
                                Done::Tile(id, Box::new(tile::build(&world, x, z, size, quads)))
                            }
                            Job::Scatter { id, kind, x, z, size } => {
                                Done::Scatter(id, scatter::build(&world, kind, x, z, size))
                            }
                        };
                        if done_tx.send(result).is_err() {
                            break;
                        }
                    }
                })
            })
            .collect();
        Self { jobs: Some(jobs), done, threads }
    }
}

impl Drop for Pool {
    fn drop(&mut self) {
        // Closing the queue lets every worker leave its loop.
        self.jobs = None;
        for t in self.threads.drain(..) {
            let _ = t.join();
        }
    }
}

#[derive(GodotClass)]
#[class(init, base=RefCounted)]
struct WorldGen {
    world: Option<World>,
    pool: Option<Pool>,
    base: Base<RefCounted>,
}

fn arrays(mesh: &Mesh) -> VarDictionary {
    let positions: PackedVector3Array = mesh.positions.iter().map(|p| Vector3::new(p[0], p[1], p[2])).collect();
    let normals: PackedVector3Array = mesh.normals.iter().map(|p| Vector3::new(p[0], p[1], p[2])).collect();
    let colors: PackedColorArray = mesh.colors.iter().map(|c| Color::from_rgba(c[0], c[1], c[2], c[3])).collect();
    let indices = PackedInt32Array::from(mesh.indices.as_slice());
    let mut d = VarDictionary::new();
    d.set("positions", &positions);
    d.set("normals", &normals);
    d.set("colors", &colors);
    d.set("indices", &indices);
    d
}

#[godot_api]
impl WorldGen {
    #[func]
    fn start(&mut self, seed: i64, threads: i64) {
        let world = World { seed: seed as u32 };
        self.world = Some(world);
        self.pool = Some(Pool::new(world, threads.clamp(1, 6) as usize));
    }

    #[func]
    fn height(&self, x: f64, z: f64) -> f64 {
        self.world.map_or(0.0, |w| f64::from(w.height(x as f32, z as f32)))
    }

    /// Forest, dry, sand, snow weights under a point.
    #[func]
    fn cover(&self, x: f64, z: f64) -> Color {
        self.world.map_or(Color::from_rgba(0.0, 0.0, 0.0, 0.0), |w| {
            let (x, z) = (x as f32, z as f32);
            let c = w.cover(x, z, w.height(x, z));
            Color::from_rgba(c.forest, c.dry, c.sand, c.snow)
        })
    }

    #[func]
    fn request_tile(&self, id: i64, x: f64, z: f64, size: f64, quads: i64) {
        self.send(Job::Tile { id, x: x as f32, z: z as f32, size: size as f32, quads: quads.clamp(4, 128) as usize });
    }

    #[func]
    fn request_scatter(&self, id: i64, kind: i64, x: f64, z: f64, size: f64) {
        if let Some(kind) = Kind::from_index(kind) {
            self.send(Job::Scatter { id, kind, x: x as f32, z: z as f32, size: size as f32 });
        }
    }

    /// Up to `max` finished jobs.
    #[func]
    fn poll(&mut self, max: i64) -> Array<VarDictionary> {
        let mut out = Array::new();
        let Some(pool) = &self.pool else { return out };
        for _ in 0..max {
            let Ok(done) = pool.done.try_recv() else { break };
            let mut d = VarDictionary::new();
            match done {
                Done::Tile(id, t) => {
                    d.set("id", id);
                    d.set("land", &arrays(&t.land));
                    if !t.water.indices.is_empty() {
                        d.set("water", &arrays(&t.water));
                    }
                    d.set("min_y", f64::from(t.min_y));
                    d.set("max_y", f64::from(t.max_y));
                }
                Done::Scatter(id, species) => {
                    d.set("id", id);
                    let mut list: Array<PackedFloat32Array> = Array::new();
                    for buffer in species {
                        debug_assert_eq!(buffer.len() % STRIDE, 0);
                        list.push(&PackedFloat32Array::from(buffer.as_slice()));
                    }
                    d.set("species", &list);
                }
            }
            out.push(&d);
        }
        out
    }
}

impl WorldGen {
    fn send(&self, job: Job) {
        if let Some(tx) = self.pool.as_ref().and_then(|p| p.jobs.as_ref()) {
            let _ = tx.send(job);
        }
    }
}
