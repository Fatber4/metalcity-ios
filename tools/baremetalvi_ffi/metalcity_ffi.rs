//! Narrow C ABI for the pinned BareMetalVI shader compiler.
//!
//! The first supported metadata contract is a compute shader whose input is
//! little-endian GFX10 instruction words, with root constants described by
//! `user_sgprs`. This is not an Xbox container parser and does not perform
//! Metal conversion.

use std::panic::{AssertUnwindSafe, catch_unwind};
use std::ptr;

const MAX_INPUT_BYTES: usize = 16 * 1024 * 1024;
pub const METALCITY_SHADER_OK: i32 = 0;
pub const METALCITY_SHADER_INVALID_ARGUMENT: i32 = 1;
pub const METALCITY_SHADER_INVALID_INPUT: i32 = 2;
pub const METALCITY_SHADER_TRANSLATION_FAILED: i32 = 3;
pub const METALCITY_SHADER_PANIC_CAUGHT: i32 = 4;
pub const METALCITY_SHADER_STRUCTURE_FAILED: i32 = 5;
pub const METALCITY_SHADER_RESOURCE_FAILED: i32 = 6;
pub const METALCITY_SHADER_IO_FAILED: i32 = 7;
pub const METALCITY_SHADER_EMISSION_FAILED: i32 = 8;
pub const METALCITY_SHADER_CONTAINER_FAILED: i32 = 9;

struct CompilerFailure {
    status: i32,
    message: String,
}

impl CompilerFailure {
    fn new(status: i32, message: String) -> Self {
        Self { status, message }
    }
}

/// A Rust-owned byte buffer returned to C. Do not modify its fields; release
/// it exactly once with `metalcity_shader_buffer_release`.
#[repr(C)]
pub struct MetalCityShaderBuffer {
    pub bytes: *mut u8,
    pub length: usize,
    pub capacity: usize,
}

impl Default for MetalCityShaderBuffer {
    fn default() -> Self {
        Self {
            bytes: ptr::null_mut(),
            length: 0,
            capacity: 0,
        }
    }
}

fn write_error(destination: *mut std::ffi::c_char, capacity: usize, message: &str) {
    if destination.is_null() || capacity == 0 {
        return;
    }
    let bytes = message.as_bytes();
    let copied = bytes.len().min(capacity - 1);
    // SAFETY: the C contract requires a writable error buffer of `capacity`
    // bytes whenever a non-null pointer is supplied.
    unsafe {
        ptr::copy_nonoverlapping(bytes.as_ptr(), destination.cast::<u8>(), copied);
        *destination.add(copied) = 0;
    }
}

/// Translate raw little-endian GFX10 compute instruction words to DXIL.
///
/// Metadata describes the synthetic/compute `NativeProgram`: user SGPR count,
/// resource register bits, workgroup thread count, and wave size. The output
/// is a compiler-owned allocation and must be released with the matching
/// release function. No Rust panic is allowed to unwind through this ABI.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn metalcity_translate_gfx10_compute(
    input: *const u8,
    input_length: usize,
    user_sgprs: u32,
    rsrc2: u32,
    thread_count_x: u32,
    wave64: u8,
    output: *mut MetalCityShaderBuffer,
    error_message: *mut std::ffi::c_char,
    error_capacity: usize,
) -> i32 {
    if output.is_null() {
        write_error(
            error_message,
            error_capacity,
            "output descriptor pointer is null",
        );
        return METALCITY_SHADER_INVALID_ARGUMENT;
    }
    // SAFETY: output was checked non-null and is writable by the C ABI contract.
    unsafe { *output = MetalCityShaderBuffer::default() };

    if input_length == 0 {
        write_error(error_message, error_capacity, "input is empty");
        return METALCITY_SHADER_INVALID_INPUT;
    }
    if input.is_null() {
        write_error(error_message, error_capacity, "input pointer is null");
        return METALCITY_SHADER_INVALID_ARGUMENT;
    }
    if input_length > MAX_INPUT_BYTES {
        write_error(
            error_message,
            error_capacity,
            "input exceeds the 16 MiB compiler bound",
        );
        return METALCITY_SHADER_INVALID_INPUT;
    }
    if input_length % 4 != 0 {
        write_error(
            error_message,
            error_capacity,
            "GFX10 input length must be a multiple of four bytes",
        );
        return METALCITY_SHADER_INVALID_INPUT;
    }
    if user_sgprs > 32 || !(1..=1024).contains(&thread_count_x) || wave64 > 1 {
        write_error(
            error_message,
            error_capacity,
            "compute metadata is outside the supported bounds",
        );
        return METALCITY_SHADER_INVALID_ARGUMENT;
    }

    // SAFETY: the caller guarantees `input` points to `input_length` readable
    // bytes for the duration of this call. The length was bounded above.
    let input_bytes = unsafe { std::slice::from_raw_parts(input, input_length) };
    let translated = catch_unwind(AssertUnwindSafe(|| {
        translate_compute(input_bytes, user_sgprs, rsrc2, thread_count_x, wave64 != 0)
    }));

    match translated {
        Ok(Ok(mut bytes)) => {
            let result = MetalCityShaderBuffer {
                bytes: bytes.as_mut_ptr(),
                length: bytes.len(),
                capacity: bytes.capacity(),
            };
            std::mem::forget(bytes);
            // SAFETY: output was checked and initialized above.
            unsafe { *output = result };
            write_error(error_message, error_capacity, "");
            METALCITY_SHADER_OK
        }
        Ok(Err(error)) => {
            write_error(error_message, error_capacity, &error.message);
            error.status
        }
        Err(_) => {
            write_error(
                error_message,
                error_capacity,
                "compiler panic caught at the C ABI boundary",
            );
            METALCITY_SHADER_PANIC_CAUGHT
        }
    }
}

/// Release a buffer returned by `metalcity_translate_gfx10_compute` and reset
/// its descriptor to an empty state. Null descriptors are ignored.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn metalcity_shader_buffer_release(buffer: *mut MetalCityShaderBuffer) {
    if buffer.is_null() {
        return;
    }
    // SAFETY: buffer is non-null and owned by the caller under the ABI contract.
    let owned = unsafe { ptr::replace(buffer, MetalCityShaderBuffer::default()) };
    if !owned.bytes.is_null() && owned.capacity > 0 && owned.length <= owned.capacity {
        // SAFETY: this exact Vec allocation was transferred by the translation
        // function and has not yet been released or modified by the caller.
        unsafe {
            drop(Vec::from_raw_parts(
                owned.bytes,
                owned.length,
                owned.capacity,
            ))
        };
    }
}

fn translate_compute(
    code: &[u8],
    user_sgprs: u32,
    rsrc2: u32,
    thread_count_x: u32,
    wave64: bool,
) -> Result<Vec<u8>, CompilerFailure> {
    use crate::emit::{self, Options};
    use crate::native::{ComputeIo, HwStage, NativeProgram, RootParam, RootType, StageIo};

    let native = NativeProgram {
        stage: HwStage::Cs,
        wave64,
        vgprs: 16,
        layout: vec![RootParam {
            root: RootType::Constants,
            table_offset_dwords: 0,
            sgprs: user_sgprs,
            base_register: 0,
            user_data: 0,
            slot: 0,
        }],
        used: vec![],
        io: StageIo::Cs(ComputeIo {
            rsrc2: (user_sgprs << 1) | rsrc2,
            threads: [thread_count_x, 1, 1],
        }),
        code: code.to_vec(),
    };
    let options = Options {
        wave32_host: true,
        zero_copy_memory: true,
        ..Options::default()
    };

    let mut program =
        crate::ir::build(&native.code, native.wave64, native.vgprs).map_err(|error| {
            CompilerFailure::new(
                METALCITY_SHADER_TRANSLATION_FAILED,
                format!("GFX10 decode/IR failed: {error:?}"),
            )
        })?;
    program.thread_counts = options.thread_counts;
    let structured = crate::structure::structure(&program).map_err(|error| {
        CompilerFailure::new(
            METALCITY_SHADER_STRUCTURE_FAILED,
            format!("control-flow structuring failed: {error:?}"),
        )
    })?;
    let resources =
        crate::resource::track(&program, &native.layout, native.stage, Some(&structured)).map_err(
            |error| {
                CompilerFailure::new(
                    METALCITY_SHADER_RESOURCE_FAILED,
                    format!("resource analysis failed: {error:?}"),
                )
            },
        )?;
    let raised_io = crate::io::raise(&program, &native).map_err(|error| {
        CompilerFailure::new(
            METALCITY_SHADER_IO_FAILED,
            format!("stage I/O lowering failed: {error:?}"),
        )
    })?;

    // Match BareMetalVI's synthetic fixture helper: a DXBC container with no
    // container parts is the metadata carrier for raw machine-code input.
    let mut empty_container = b"DXBC".to_vec();
    empty_container.extend([0; 16]);
    empty_container.extend([1, 0, 0, 0]);
    empty_container.extend(32u32.to_le_bytes());
    empty_container.extend(0u32.to_le_bytes());
    let container = crate::Container::parse(&empty_container).map_err(|error| {
        CompilerFailure::new(
            METALCITY_SHADER_CONTAINER_FAILED,
            format!("synthetic metadata container rejected: {error:?}"),
        )
    })?;
    let host_shader = emit::emit_with(
        &container,
        &native,
        &program,
        &structured,
        &raised_io,
        &resources,
        options,
    )
    .map_err(|error| {
        CompilerFailure::new(
            METALCITY_SHADER_EMISSION_FAILED,
            format!("DXIL emission refused: {error:?}"),
        )
    })?;
    if host_shader.dxil.is_empty() {
        return Err(CompilerFailure::new(
            METALCITY_SHADER_EMISSION_FAILED,
            "compiler returned empty DXIL".to_owned(),
        ));
    }
    Ok(host_shader.dxil)
}

#[cfg(test)]
mod tests {
    use super::*;

    const FIXTURE: [u8; 28] = [
        0x01, 0x02, 0x04, 0x7e, 0x02, 0x00, 0x62, 0xd7, 0x00, 0x04, 0x02, 0x00, 0x82, 0x00, 0x02,
        0x34, 0x00, 0x80, 0x70, 0xdc, 0x01, 0x02, 0x02, 0x00, 0x00, 0x00, 0x81, 0xbf,
    ];

    fn translate(
        input: *const u8,
        length: usize,
        output: &mut MetalCityShaderBuffer,
        error: &mut [i8],
    ) -> i32 {
        // SAFETY: tests pass valid input/output/error storage to the public C ABI.
        unsafe {
            metalcity_translate_gfx10_compute(
                input,
                length,
                5,
                0,
                64,
                1,
                output,
                error.as_mut_ptr().cast(),
                error.len(),
            )
        }
    }

    unsafe fn release(output: &mut MetalCityShaderBuffer) {
        // SAFETY: output is initialized by this module's C ABI call.
        unsafe { metalcity_shader_buffer_release(output) };
    }

    #[test]
    fn valid_fixture_emits_repeatable_dxil_and_release_resets_buffer() {
        let mut first = MetalCityShaderBuffer::default();
        let mut second = MetalCityShaderBuffer::default();
        let mut error = [0i8; 512];
        assert_eq!(
            translate(FIXTURE.as_ptr(), FIXTURE.len(), &mut first, &mut error),
            METALCITY_SHADER_OK
        );
        assert_eq!(
            translate(FIXTURE.as_ptr(), FIXTURE.len(), &mut second, &mut error),
            METALCITY_SHADER_OK
        );

        // SAFETY: successful calls return valid Rust-owned buffers.
        let first_bytes = unsafe { std::slice::from_raw_parts(first.bytes, first.length) };
        // SAFETY: successful calls return valid Rust-owned buffers.
        let second_bytes = unsafe { std::slice::from_raw_parts(second.bytes, second.length) };
        assert!(first_bytes.starts_with(b"DXBC"));
        assert!(first_bytes.windows(4).any(|window| window == b"DXIL"));
        assert_eq!(first_bytes, second_bytes);

        // SAFETY: both descriptors were returned by the ABI and have not yet been released.
        unsafe { release(&mut first) };
        // SAFETY: both descriptors were returned by the ABI and have not yet been released.
        unsafe { release(&mut second) };
        assert!(first.bytes.is_null());
        assert_eq!(first.length, 0);
        assert_eq!(first.capacity, 0);
    }

    #[test]
    fn rejects_empty_null_and_misaligned_input() {
        let mut output = MetalCityShaderBuffer::default();
        let mut error = [0i8; 128];
        assert_eq!(
            translate(ptr::null(), 0, &mut output, &mut error),
            METALCITY_SHADER_INVALID_INPUT
        );
        assert_eq!(
            translate(ptr::null(), 4, &mut output, &mut error),
            METALCITY_SHADER_INVALID_ARGUMENT
        );
        assert_eq!(
            translate(FIXTURE.as_ptr(), FIXTURE.len() - 1, &mut output, &mut error),
            METALCITY_SHADER_INVALID_INPUT
        );
        assert!(output.bytes.is_null());
    }

    #[test]
    fn rejects_null_output_descriptor() {
        // SAFETY: null output is intentionally checked before any dereference.
        let status = unsafe {
            metalcity_translate_gfx10_compute(
                FIXTURE.as_ptr(),
                FIXTURE.len(),
                5,
                0,
                64,
                1,
                ptr::null_mut(),
                ptr::null_mut(),
                0,
            )
        };
        assert_eq!(status, METALCITY_SHADER_INVALID_ARGUMENT);
    }

    #[test]
    fn rejects_invalid_opcode_and_metadata() {
        let invalid = [0xffu8; 8];
        let mut output = MetalCityShaderBuffer::default();
        let mut error = [0i8; 128];
        let status = translate(invalid.as_ptr(), invalid.len(), &mut output, &mut error);
        assert_ne!(status, METALCITY_SHADER_OK);
        assert!(output.bytes.is_null());

        // SAFETY: all pointers refer to valid storage and metadata is rejected.
        let status = unsafe {
            metalcity_translate_gfx10_compute(
                FIXTURE.as_ptr(),
                FIXTURE.len(),
                33,
                0,
                64,
                1,
                &mut output,
                error.as_mut_ptr().cast(),
                error.len(),
            )
        };
        assert_eq!(status, METALCITY_SHADER_INVALID_ARGUMENT);
    }
}
