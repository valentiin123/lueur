/// Average frames per second and worst frame time of a window of frame times.
pub fn summarize(frame_ms: &[f32]) -> (f32, f32) {
    let total: f32 = frame_ms.iter().sum();
    if total <= 0.0 {
        return (0.0, 0.0);
    }
    (
        frame_ms.len() as f32 * 1000.0 / total,
        frame_ms.iter().copied().fold(0.0, f32::max),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn steady_sixty() {
        let (fps, worst) = summarize(&[1000.0 / 60.0; 60]);
        assert!((fps - 60.0).abs() < 0.01 && (worst - 16.67).abs() < 0.01);
    }

    #[test]
    fn empty_window_is_zero() {
        assert_eq!(summarize(&[]), (0.0, 0.0));
    }
}
