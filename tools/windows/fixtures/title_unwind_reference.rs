// Included by the Windows test alongside the pinned context and frame walker.
use context::{Context, RBX, RSP};
use unwind::{RuntimeFunction, virtual_unwind};
use checked_unwind::{RegisteredUnwindImage, checked_frame, checked_registered_frame};

#[link(name = "ntdll")]
unsafe extern "system" {
    fn RtlVirtualUnwind(
        kind: u32,
        base: u64,
        pc: u64,
        entry: *const RuntimeFunction,
        context: *mut Context,
        handler_data: *mut usize,
        frame: *mut u64,
        nonvolatile: *mut core::ffi::c_void,
    ) -> usize;
}

fn image_with_frame(version: u8, chained: bool) -> (Vec<u8>, RuntimeFunction) {
    let mut image = vec![0x90; 0x400];
    image[0x100..0x10d].copy_from_slice(
        &[0x53, 0x48, 0x83, 0xec, 0x20, 0x90, 0x90, 0x48, 0x83, 0xc4, 0x20, 0x5b, 0xc3],
    );
    image[0x200..0x208].copy_from_slice(&[version, 5, 2, 0, 5, 0x32, 1, 0x30]);
    let entry = if chained {
        image[0x220..0x224].copy_from_slice(&[0x21, 0, 0, 0]);
        for (index, word) in [0x100u32, 0x10d, 0x200].into_iter().enumerate() {
            let start = 0x224 + index * 4;
            image[start..start + 4].copy_from_slice(&word.to_le_bytes());
        }
        RuntimeFunction { begin: 0x105, end: 0x107, unwind: 0x220 }
    } else {
        RuntimeFunction { begin: 0x100, end: 0x10d, unwind: 0x200 }
    };
    (image, entry)
}

fn context_at(pc: usize, stack: &[u64; 8]) -> Context {
    let mut ctx = Context::zeroed();
    ctx.context_flags = context::CONTEXT_FULL;
    ctx.gpr[RSP] = stack.as_ptr() as u64;
    ctx.rip = pc as u64;
    ctx
}

#[test]
fn checked_registry_walks_across_two_images_and_rejects_foreign_code() {
    let (mut owner, entry) = image_with_frame(1, true);
    let (caller, _) = image_with_frame(2, false);
    for (index, word) in [entry.begin, entry.end, entry.unwind].into_iter().enumerate() {
        let start = 0x300 + index * 4;
        owner[start..start + 4].copy_from_slice(&word.to_le_bytes());
    }
    let executable = [0x100..0x10d];
    let images = [
        RegisteredUnwindImage::new(&owner, &executable, 0x300..0x30c).unwrap(),
        RegisteredUnwindImage::new(&caller, &executable, 0..0).unwrap(),
    ];
    let pc = owner.as_ptr() as usize + 0x105;
    let return_pc = caller.as_ptr() as u64 + 0x105;
    let stack = [0, 0, 0, 0, 0x1234, return_pc, 0, 0];
    let mut context = context_at(pc, &stack);
    assert!(checked_registered_frame(0, &images, &stack, &mut context).is_some());
    assert_eq!((context.rip, context.gpr[RBX]), (return_pc, 0x1234));
    let invalid = [0, 0, 0, 0, 0x1234, caller.as_ptr() as u64 + 0x200, 0, 0];
    let mut context = context_at(pc, &invalid);
    let saved = context;
    assert!(checked_registered_frame(0, &images, &invalid, &mut context).is_none());
    assert_eq!((context.rip, context.gpr), (saved.rip, saved.gpr));
    assert!(RegisteredUnwindImage::new(&owner, &executable, 0x300..0x318).is_none());
}

#[test]
fn checked_leaf_walk_uses_one_owned_stack_slot() {
    let (owner, _) = image_with_frame(1, false);
    let executable = [0x100..0x10d];
    let image = RegisteredUnwindImage::new(&owner, &executable, 0..0).unwrap();
    let images = [image];
    let pc = owner.as_ptr() as usize + 0x105;
    let return_pc = owner.as_ptr() as u64 + 0x108;
    let stack = [return_pc, 0, 0, 0, 0, 0, 0, 0];
    let mut context = context_at(pc, &stack);
    let frame = context.gpr[RSP];
    let result = checked_registered_frame(0, &images, &stack, &mut context).unwrap();
    assert_eq!((result.frame, context.rip, context.gpr[RSP]), (frame, return_pc, frame + 8));
    let mut context = context_at(pc, &stack);
    context.gpr[RSP] += 1;
    assert!(checked_registered_frame(0, &images, &stack, &mut context).is_none());
    assert_eq!((context.rip, context.gpr[RSP]), (pc as u64, frame + 1));
}

#[test]
fn primary_style_chained_frame_matches_native() {
    let (image, entry) = image_with_frame(1, true);
    let base = image.as_ptr() as usize;
    let pc = base + 0x105;
    let stack = [0, 0, 0, 0, 0x12ab, 0x34cd, 0, 0];
    let low = stack.as_ptr() as usize;
    let mut lifted = context_at(pc, &stack);
    let mut native = lifted;
    let result = checked_frame(0, &image, 0x105, &entry, &stack, &mut lifted);
    let mut data = 0;
    let mut frame = 0;
    let handler = unsafe {
        RtlVirtualUnwind(0, base as u64, pc as u64, &entry, &mut native,
                         &mut data, &mut frame, core::ptr::null_mut())
    };
    assert_eq!(handler, 0);
    assert_eq!(result.unwrap().frame, frame);
    assert_eq!((lifted.rip, lifted.gpr[RBX], lifted.gpr[RSP]), (0x34cd, 0x12ab, low as u64 + 48));
    assert_eq!((lifted.rip, lifted.gpr), (native.rip, native.gpr));
}

#[test]
fn dependency_style_v2_record_restores_context_and_checks_stack_range() {
    let (mut image, entry) = image_with_frame(2, false);
    // Code 6 carries a v2 epilogue descriptor. Put it ahead of the actual
    // prologue codes, with a second slot consumed by the pinned walker.
    image[0x202] = 4;
    image[0x204..0x20c].copy_from_slice(&[6, 0x16, 0, 0x06, 5, 0x32, 1, 0x30]);
    let base = image.as_ptr() as usize;
    let stack = [0, 0, 0, 0, 0x1234, 0x5678, 0, 0];
    let low = stack.as_ptr() as usize;
    let pc = base + 0x105;
    let mut context = context_at(pc, &stack);
    assert!(checked_frame(0, &image, 0x105, &entry, &stack, &mut context).is_some());
    assert_eq!((context.rip, context.gpr[RBX], context.gpr[RSP]), (0x5678, 0x1234, low as u64 + 48));
    let mut short = context_at(pc, &stack);
    assert!(unsafe { virtual_unwind(0, base, pc, &entry, &mut short, Some((low, low + 40))) }.is_none());
}

#[test]
fn malformed_metadata_and_partial_stack_reads_preserve_context() {
    let stack = [0, 0, 0, 0, 0x1234, 0x5678, 0, 0];
    for (fault, stack_words) in [
        ("partial stack", 5),
        ("truncated operation", 8),
        ("cyclic chain", 8),
        ("out of range handler", 8),
        ("outside function", 8),
        ("truncated image", 8),
    ] {
        let (mut image, entry) = image_with_frame(1, true);
        let mut pc = 0x105;
        match fault {
            "truncated operation" => {
                image[0x202] = 1;
                image[0x205] = 0x11;
            }
            "cyclic chain" => image[0x22c..0x230].copy_from_slice(&0x220u32.to_le_bytes()),
            "out of range handler" => {
                image[0x200] = 0x09;
                image[0x208..0x20c].copy_from_slice(&0x400u32.to_le_bytes());
            }
            "outside function" => pc = 0x107,
            "truncated image" => image.truncate(0x229),
            _ => {}
        }
        let mut context = context_at(image.as_ptr() as usize + pc, &stack);
        let saved = context;
        assert!(checked_frame(1, &image, pc as u32, &entry, &stack[..stack_words], &mut context).is_none(), "{fault}");
        assert_eq!((context.rip, context.gpr), (saved.rip, saved.gpr), "{fault}");
    }
}
