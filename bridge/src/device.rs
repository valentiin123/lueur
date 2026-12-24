//! Device state the engine does not expose: iOS thermal state, power and memory.
//! Every method returns a neutral value off iOS.

use godot::prelude::*;

#[derive(GodotClass)]
#[class(init, base=RefCounted)]
struct DeviceProbe {
    base: Base<RefCounted>,
}

#[godot_api]
impl DeviceProbe {
    /// `NSProcessInfo.thermalState`: 0 nominal, 1 fair, 2 serious, 3 critical; -1 unknown.
    #[func]
    fn thermal_state(&self) -> i64 {
        imp::thermal_state()
    }

    #[func]
    fn low_power_mode(&self) -> bool {
        imp::low_power_mode()
    }

    /// Battery level in 0..=1, or -1 when unknown.
    #[func]
    fn battery_level(&self) -> f64 {
        imp::battery_level()
    }

    #[func]
    fn charging(&self) -> bool {
        imp::charging()
    }

    /// Physical footprint of the process in bytes (what iOS counts), 0 when unknown.
    #[func]
    fn memory_footprint_bytes(&self) -> i64 {
        imp::memory_footprint()
    }
}

#[cfg(target_os = "ios")]
mod imp {
    use std::ffi::{CStr, c_char, c_void};

    type Id = *mut c_void;

    #[link(name = "objc")]
    unsafe extern "C" {
        fn objc_getClass(name: *const c_char) -> Id;
        fn sel_registerName(name: *const c_char) -> Id;
        fn objc_msgSend();
    }

    #[link(name = "Foundation", kind = "framework")]
    unsafe extern "C" {}

    unsafe extern "C" {
        static mach_task_self_: u32;
        fn task_info(task: u32, flavor: u32, info: *mut u64, count: *mut u32) -> i32;
    }

    /// Sends a message without argument. `R` must be the method's return type.
    unsafe fn send<R>(target: Id, selector: &CStr) -> R {
        // SAFETY: on arm64 objc_msgSend is called with the method's own signature.
        unsafe {
            let call: unsafe extern "C" fn(Id, Id) -> R =
                std::mem::transmute(objc_msgSend as unsafe extern "C" fn());
            call(target, sel_registerName(selector.as_ptr()))
        }
    }

    unsafe fn shared(class: &CStr, selector: &CStr) -> Option<Id> {
        // SAFETY: class methods returning a shared object; null checked.
        unsafe {
            let class = objc_getClass(class.as_ptr());
            if class.is_null() {
                return None;
            }
            let object: Id = send(class, selector);
            (!object.is_null()).then_some(object)
        }
    }

    fn process_info() -> Option<Id> {
        // SAFETY: +[NSProcessInfo processInfo].
        unsafe { shared(c"NSProcessInfo", c"processInfo") }
    }

    /// `UIDevice.currentDevice` with battery monitoring on. Main thread only,
    /// which is where Godot runs scripts on iOS.
    fn device() -> Option<Id> {
        // SAFETY: -[UIDevice setBatteryMonitoringEnabled:] takes a BOOL.
        unsafe {
            let device = shared(c"UIDevice", c"currentDevice")?;
            let call: unsafe extern "C" fn(Id, Id, bool) =
                std::mem::transmute(objc_msgSend as unsafe extern "C" fn());
            call(
                device,
                sel_registerName(c"setBatteryMonitoringEnabled:".as_ptr()),
                true,
            );
            Some(device)
        }
    }

    pub fn thermal_state() -> i64 {
        // SAFETY: -[NSProcessInfo thermalState] returns NSInteger.
        process_info().map_or(-1, |p| unsafe { send::<isize>(p, c"thermalState") as i64 })
    }

    pub fn low_power_mode() -> bool {
        // SAFETY: -[NSProcessInfo isLowPowerModeEnabled] returns BOOL.
        process_info().is_some_and(|p| unsafe { send::<bool>(p, c"isLowPowerModeEnabled") })
    }

    pub fn battery_level() -> f64 {
        // SAFETY: -[UIDevice batteryLevel] returns float.
        device().map_or(-1.0, |d| unsafe {
            f64::from(send::<f32>(d, c"batteryLevel"))
        })
    }

    pub fn charging() -> bool {
        // SAFETY: -[UIDevice batteryState] returns NSInteger (2 charging, 3 full).
        device().is_some_and(|d| unsafe { send::<isize>(d, c"batteryState") >= 2 })
    }

    pub fn memory_footprint() -> i64 {
        // TASK_VM_INFO; phys_footprint is the 19th 64-bit word of task_vm_info (rev 1).
        const TASK_VM_INFO: u32 = 22;
        let mut info = [0u64; 19];
        let mut count = (info.len() * 2) as u32;
        // SAFETY: the buffer holds `count` 32-bit words, the size passed to the kernel.
        let status = unsafe {
            task_info(
                mach_task_self_,
                TASK_VM_INFO,
                info.as_mut_ptr(),
                &raw mut count,
            )
        };
        if status == 0 && count >= 38 {
            info[18] as i64
        } else {
            0
        }
    }
}

#[cfg(not(target_os = "ios"))]
mod imp {
    pub fn thermal_state() -> i64 {
        -1
    }
    pub fn low_power_mode() -> bool {
        false
    }
    pub fn battery_level() -> f64 {
        -1.0
    }
    pub fn charging() -> bool {
        false
    }
    pub fn memory_footprint() -> i64 {
        0
    }
}
