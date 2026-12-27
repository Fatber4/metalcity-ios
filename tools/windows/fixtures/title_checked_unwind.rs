//! Validate the inputs consumed by the pinned AMD64 frame walker.
use crate::context::{Context, RSP};
use crate::unwind::{RuntimeFunction, Unwound, virtual_unwind};

fn runtime_function(data: &[u8]) -> RuntimeFunction {
    let word = |offset| u32::from_le_bytes(data[offset..offset + 4].try_into().unwrap());
    RuntimeFunction { begin: word(0), end: word(4), unwind: word(8) }
}

fn valid_range(entry: &RuntimeFunction, image: &[u8]) -> bool {
    entry.begin < entry.end && entry.end as usize <= image.len()
}

fn validate_chain(image: &[u8], mut entry: RuntimeFunction) -> Option<()> {
    let mut visited = [0; 32];
    for depth in 0..visited.len() {
        let rva = entry.unwind;
        if rva == 0 || rva % 4 != 0 || visited[..depth].contains(&rva) || !valid_range(&entry, image) {
            return None;
        }
        visited[depth] = rva;
        let record = image.get(rva as usize..)?;
        let [tag, _, count, frame] = *record.first_chunk::<4>()?;
        let version = tag & 7;
        let flags = tag >> 3;
        if !matches!(version, 1 | 2) || flags > 4 || (frame & 15 == 0 && frame >> 4 != 0) {
            return None;
        }
        let codes = record.get(4..4 + usize::from(count) * 2)?;
        let mut slot = 0;
        while slot < codes.len() {
            let operation = codes[slot + 1];
            let operand = operation >> 4;
            let slots = match operation & 15 {
                0 | 2 => 1,
                1 if operand < 2 => 2 + usize::from(operand),
                3 if operand == 0 && frame & 15 != 0 => 1,
                4 | 8 => 2,
                5 | 9 => 3,
                6 if version == 2 => 2,
                10 if operand <= 1 => 1,
                _ => return None,
            };
            slot += slots * 2;
        }
        if slot != codes.len() {
            return None;
        }
        let trailer = record.get(4 + usize::from(count).next_multiple_of(2) * 2..)?;
        if flags == 4 {
            entry = runtime_function(trailer.get(..12)?);
            continue;
        }
        if flags != 0 {
            let handler = u32::from_le_bytes(*trailer.first_chunk::<4>()?) as usize;
            if handler == 0 || handler >= image.len() {
                return None;
            }
        }
        return Some(());
    }
    None
}

/// This prototype takes owned image and stack slices from its caller.
/// A future guest import adapter must derive these from the active registry
/// and validate the Win64 CONTEXT and output pointers independently.
pub(crate) fn checked_frame(
    kind: u32,
    image: &[u8],
    pc_rva: u32,
    entry: &RuntimeFunction,
    stack: &[u64],
    context: &mut Context,
) -> Option<Unwound> {
    if kind > 2 || !valid_range(entry, image) || !(entry.begin..entry.end).contains(&pc_rva) {
        return None;
    }
    // The pinned epilogue scanner examines at most 12 instructions with a
    // maximum lookahead of seven bytes each. Require space in the image.
    let pc = pc_rva as usize;
    if image.len() - pc < 12 * 7 {
        return None;
    }
    validate_chain(image, RuntimeFunction {
        begin: entry.begin, end: entry.end, unwind: entry.unwind,
    })?;
    let low = stack.as_ptr() as usize;
    let high = low + std::mem::size_of_val(stack);
    if !(low..high).contains(&(context.gpr[RSP] as usize)) {
        return None;
    }
    let base = image.as_ptr() as usize;
    let mut candidate = *context;
    // SAFETY: the complete chain and code read window are in immutable
    // image storage, and the walker bounds each stack load to this slice.
    let result = unsafe { virtual_unwind(kind, base, base + pc, entry, &mut candidate, Some((low, high))) }?;
    if !(low..=high).contains(&(candidate.gpr[RSP] as usize)) {
        return None;
    }
    *context = candidate;
    Some(result)
}
