//! Supply the bounded helpers with Darwin allocation without linking Rust's
//! host thread, panic reporting or unwinder runtime.
use core::alloc::{GlobalAlloc, Layout};
use core::ptr;

unsafe extern "C" {
    fn posix_memalign(slot: *mut *mut u8, alignment: usize, bytes: usize) -> i32;
    fn free(pointer: *mut u8);
    fn abort() -> !;
}

struct NativeAllocator;

unsafe impl GlobalAlloc for NativeAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let mut pointer = ptr::null_mut();
        let alignment = layout.align().max(size_of::<usize>());
        if unsafe { posix_memalign(&mut pointer, alignment, layout.size()) } == 0 {
            pointer
        } else {
            ptr::null_mut()
        }
    }

    unsafe fn dealloc(&self, pointer: *mut u8, _: Layout) {
        unsafe { free(pointer) }
    }
}

#[global_allocator]
static ALLOCATOR: NativeAllocator = NativeAllocator;

// The distributed alloc library contains unwind metadata. This native
// boundary has panic=abort and never admits a foreign native exception.
#[unsafe(no_mangle)]
extern "C" fn rust_eh_personality() -> ! {
    unsafe { abort() }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    // Rust allocation failure or an internal invariant failure. Invalid
    // guest inputs use the normal error returns in the two checked helpers.
    unsafe { abort() }
}
