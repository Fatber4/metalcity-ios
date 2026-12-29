//! Native ABI for the checked runtime helpers. Guest addresses enter through
//! the C session registry. Rust never holds a writable borrow of guest memory.
use crate::checked_printf::{MAX_RESULT, SecureFormatError, buffer_delivery, checked_units, secure_printf};
use crate::checked_unwind::checked_frame;
use crate::context::Context;
use crate::unwind::RuntimeFunction;
use std::slice;

type ReadGuest = unsafe extern "C" fn(u64, *mut u8, u32) -> i32;

#[unsafe(no_mangle)]
unsafe extern "C" fn metalcity_secure_format(
    options: u64,
    format: u64,
    locale: u64,
    slots: u64,
    output: *mut u8,
    capacity: u32,
    read: ReadGuest,
) -> i32 {
    // The adapter lends its private output buffer and a synchronous reader.
    let output = unsafe { slice::from_raw_parts_mut(output, capacity as usize) };
    match secure_printf(options, output, format, locale, slots, |address, out| {
        unsafe { read(address, out.as_mut_ptr(), out.len() as u32) != 0 }
    }) {
        Ok(length) => length as i32,
        Err(SecureFormatError::InvalidParameter) => -22,
        Err(SecureFormatError::Range) => -34,
    }
}

#[repr(C)]
struct FormatResult {
    written: u32,
    result: i32,
    error: u32,
}

#[unsafe(no_mangle)]
unsafe extern "C" fn metalcity_buffer_format(
    options: u64,
    format: u64,
    locale: u64,
    slots: u64,
    capacity: u64,
    maximum: u64,
    mode: u32,
    wide: u32,
    output: *mut u16,
    result: *mut FormatResult,
    read: ReadGuest,
) {
    let failed = FormatResult { written: 0, result: -1, error: 22 };
    // Both output records are owned C locals. The guest sees them only after
    // the C adapter validates a destination and commits the private result.
    unsafe { result.write(failed) };
    if mode > 2 || wide > 1 { return; }
    if mode == 1 && capacity == 0 && maximum == 0 {
        unsafe { result.write(FormatResult { written: 0, result: 0, error: 0 }) };
        return;
    }
    let Some(units) = checked_units(options, format, locale, slots, wide != 0, |address, out| {
        unsafe { read(address, out.as_mut_ptr(), out.len() as u32) != 0 }
    }) else { return; };
    let out = unsafe { slice::from_raw_parts_mut(output, MAX_RESULT + 1) };
    if mode == 2 {
        for (word, &unit) in out.iter_mut().zip(&units) { *word = unit as u16; }
        let length = units.len() as u32;
        unsafe { result.write(FormatResult { written: length, result: length as i32, error: 0 }) };
        return;
    }
    let delivery = buffer_delivery(units.len(), capacity, options, (mode == 1).then_some(maximum));
    for (word, &unit) in out.iter_mut().zip(&units[..delivery.text]) { *word = unit as u16; }
    if delivery.terminated { out[delivery.text] = 0; }
    unsafe {
        result.write(FormatResult {
            written: delivery.text as u32 + u32::from(delivery.terminated),
            result: delivery.result,
            error: delivery.error,
        })
    };
}

#[repr(C)]
struct FrameResult {
    handler: u64,
    handler_data: u64,
    frame: u64,
}

#[unsafe(no_mangle)]
unsafe extern "C" fn metalcity_virtual_unwind(
    kind: u32,
    image: *const u8,
    image_bytes: u32,
    pc: u32,
    entry: *const RuntimeFunction,
    stack: *const u64,
    stack_words: u32,
    context: *mut Context,
    result: *mut FrameResult,
) -> i32 {
    // The session supplies registered backing, a disjoint owned guest stack,
    // and aligned native copies of the input and output records.
    let image = unsafe { slice::from_raw_parts(image, image_bytes as usize) };
    let stack = unsafe { slice::from_raw_parts(stack, stack_words as usize) };
    let mut candidate = unsafe { context.read() };
    let Some(frame) = checked_frame(kind, image, pc, unsafe { &*entry }, stack, &mut candidate)
    else {
        return 0;
    };
    unsafe {
        context.write(candidate);
        result.write(FrameResult {
            handler: frame.handler as u64,
            handler_data: frame.handler_data as u64,
            frame: frame.frame,
        });
    }
    1
}

#[cfg(test)]
mod tests {
    use super::*;

    unsafe extern "C" fn read_fixture(address: u64, output: *mut u8, size: u32) -> i32 {
        let args = [0xabcdef01fffffff9u64, 0x4004000000000000, 0x3000].map(u64::to_le_bytes);
        let args = args.as_flattened();
        let regions: [(u64, &[u8]); 5] = [
            (0x1000, b"%ld %.1f %s\0"),
            (0x2000, args),
            (0x3000, b"guest\0"),
            (0x4000, b"%n\0"),
            (0x5000, b"%\0l\0d\0\0\0"),
        ];
        for (start, bytes) in regions {
            let Some(offset) = address.checked_sub(start).map(|value| value as usize) else {
                continue;
            };
            if let Some(data) = offset.checked_add(size as usize).and_then(|end| bytes.get(offset..end)) {
                unsafe { core::ptr::copy_nonoverlapping(data.as_ptr(), output, data.len()) };
                return 1;
            }
        }
        0
    }

    #[test]
    fn secure_format_ffi_uses_the_checked_reader() {
        for (format, capacity, expected) in [(0x1000, 32, 12), (0x1000, 4, -34), (0x4000, 32, -22),
                                             (u64::MAX, 32, -22)] {
            let mut output = [0xa5; 32];
            let result = unsafe {
                metalcity_secure_format(0, format, 0, 0x2000, output.as_mut_ptr(), capacity, read_fixture)
            };
            assert_eq!(result, expected);
            if expected > 0 {
                assert_eq!(&output[..13], b"-7 2.5 guest\0");
            } else {
                assert_eq!(output[0], 0);
                assert_eq!(output[1..], [0xa5; 31]);
            }
        }
    }

    #[test]
    fn buffer_format_ffi_handles_wide_output_and_secure_limit() {
        let mut output = [0xaaaa; MAX_RESULT + 1];
        let mut result = FormatResult { written: 77, result: 77, error: 77 };
        unsafe {
            metalcity_buffer_format(0, 0x5000, 0, 0x2000, 3, 0, 0, 1,
                                    output.as_mut_ptr(), &mut result, read_fixture);
        }
        assert_eq!((result.written, result.result, result.error), (3, 2, 0));
        assert_eq!(output[..4], [b'-' as u16, b'7' as u16, 0, 0xaaaa]);
        unsafe {
            metalcity_buffer_format(0, 0x1000, 0, 0x2000, 5, 3, 1, 0,
                                    output.as_mut_ptr(), &mut result, read_fixture);
        }
        assert_eq!((result.written, result.result, result.error), (4, -1, 0));
        assert_eq!(output[..4], [b'-' as u16, b'7' as u16, b' ' as u16, 0]);
    }

    #[test]
    fn virtual_unwind_ffi_rejects_bad_metadata_without_writing_outputs() {
        let mut image = [0u8; 256];
        let entry = RuntimeFunction { begin: 16, end: 32, unwind: 128 };
        image[128..136].copy_from_slice(&[1, 4, 1, 0, 4, 0x32, 0, 0]);
        let stack = [0, 0, 0, 0, image.as_ptr() as u64 + 48, 0, 0, 0];
        for version in [1, 2, 3] {
            image[128] = version;
            let mut context = Context::zeroed();
            context.gpr[4] = stack.as_ptr() as u64;
            context.rip = image.as_ptr() as u64 + 24;
            let mut result = FrameResult { frame: 17, handler: 18, handler_data: 19 };
            let status = unsafe {
                metalcity_virtual_unwind(0, image.as_ptr(), 256, 24, &entry,
                    stack.as_ptr(), 8, &mut context, &mut result)
            };
            if version == 3 {
                assert_eq!(status, 0);
                assert_eq!(context.rip, image.as_ptr() as u64 + 24);
                assert_eq!((result.frame, result.handler, result.handler_data), (17, 18, 19));
            } else {
                assert_eq!(status, 1);
                assert_eq!(context.rip, stack[4]);
                assert_eq!(context.gpr[4], stack.as_ptr() as u64 + 40);
                assert_eq!((result.frame, result.handler, result.handler_data), (stack.as_ptr() as u64, 0, 0));
            }
        }
    }
}
