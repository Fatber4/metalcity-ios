//! Validate the inputs consumed by the pinned AMD64 frame walker.
use crate::context::{Context, RSP};
use crate::unwind::{RuntimeFunction, Unwound, virtual_unwind};
use std::ops::Range;

fn runtime_function(data: &[u8]) -> RuntimeFunction {
    let word = |offset| u32::from_le_bytes(data[offset..offset + 4].try_into().unwrap());
    RuntimeFunction {
        begin: word(0),
        end: word(4),
        unwind: word(8),
    }
}

fn valid_range(entry: &RuntimeFunction, image: &[u8]) -> bool {
    entry.begin < entry.end && entry.end as usize <= image.len()
}

fn validate_chain(image: &[u8], mut entry: RuntimeFunction) -> Option<()> {
    let mut visited = [0; 32];
    for depth in 0..visited.len() {
        let rva = entry.unwind;
        if rva == 0
            || rva % 4 != 0
            || visited[..depth].contains(&rva)
            || !valid_range(&entry, image)
        {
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
    validate_chain(
        image,
        RuntimeFunction {
            begin: entry.begin,
            end: entry.end,
            unwind: entry.unwind,
        },
    )?;
    let low = stack.as_ptr() as usize;
    let high = low + std::mem::size_of_val(stack);
    if !(low..high).contains(&(context.gpr[RSP] as usize)) {
        return None;
    }
    let base = image.as_ptr() as usize;
    let mut candidate = *context;
    // SAFETY: the complete chain and code read window are in immutable
    // image storage, and the walker bounds each stack load to this slice.
    let result = unsafe {
        virtual_unwind(
            kind,
            base,
            base + pc,
            entry,
            &mut candidate,
            Some((low, high)),
        )
    }?;
    if !(low..=high).contains(&(candidate.gpr[RSP] as usize)) {
        return None;
    }
    *context = candidate;
    Some(result)
}

/// A session-owned PE image and its validated exception directory. The caller
/// lends mapped backing and executable ranges for the entire lookup and unwind.
pub(crate) struct RegisteredUnwindImage<'a> {
    backing: &'a [u8],
    executable: &'a [Range<u32>],
    entries: Vec<RuntimeFunction>,
}

impl<'a> RegisteredUnwindImage<'a> {
    pub(crate) fn new(
        backing: &'a [u8],
        executable: &'a [Range<u32>],
        directory: Range<usize>,
    ) -> Option<Self> {
        let bytes = backing.get(directory.clone())?;
        if directory.start % 4 != 0 || bytes.len() % 12 != 0 || bytes.len() / 12 > 1_000_000 {
            return None;
        }
        let mut entries = Vec::new();
        entries.try_reserve_exact(bytes.len() / 12).ok()?;
        for bytes in bytes.chunks_exact(12) {
            let entry = runtime_function(bytes);
            if !valid_range(&entry, backing)
                || !executable
                    .iter()
                    .any(|r| r.start <= entry.begin && entry.end <= r.end)
                || entries
                    .last()
                    .is_some_and(|last: &RuntimeFunction| last.end > entry.begin)
            {
                return None;
            }
            entries.push(entry);
        }
        Some(Self {
            backing,
            executable,
            entries,
        })
    }

    fn rva(&self, pc: u64) -> Option<u32> {
        let offset = pc.checked_sub(self.backing.as_ptr() as u64)?;
        (offset < self.backing.len() as u64).then_some(())?;
        u32::try_from(offset).ok()
    }

    fn executable_pc(&self, pc: u64) -> bool {
        self.rva(pc)
            .is_some_and(|rva| self.executable.iter().any(|r| r.contains(&rva)))
    }
}

/// Walk one frame from the current registered PC. Both the return PC and any
/// returned language handler must be in the supplied executable ranges. This
/// function leaves language-handler dispatch and continuation to its caller.
pub(crate) fn checked_registered_frame(
    kind: u32,
    images: &[RegisteredUnwindImage<'_>],
    stack: &[u64],
    context: &mut Context,
) -> Option<Unwound> {
    let mut owners = images
        .iter()
        .filter(|image| image.executable_pc(context.rip));
    let image = owners.next()?;
    if owners.next().is_some() {
        return None;
    }
    let rva = image.rva(context.rip)?;
    let index = image.entries.partition_point(|entry| entry.end <= rva);
    let mut candidate = *context;
    let result = if let Some(entry) = image.entries.get(index).filter(|entry| entry.begin <= rva) {
        checked_frame(kind, image.backing, rva, entry, stack, &mut candidate)?
    } else {
        if kind > 2 {
            return None;
        }
        // A registered PE leaf has no RUNTIME_FUNCTION. Recover the caller
        // from one aligned slot in the caller-owned guest stack.
        let frame = candidate.gpr[RSP];
        let offset = usize::try_from(frame.checked_sub(stack.as_ptr() as u64)?).ok()?;
        if offset % 8 != 0 {
            return None;
        }
        candidate.rip = *stack.get(offset / 8)?;
        candidate.gpr[RSP] = frame.checked_add(8)?;
        Unwound {
            frame,
            ..Unwound::default()
        }
    };
    if images
        .iter()
        .filter(|entry| entry.executable_pc(candidate.rip))
        .count()
        != 1
        || (result.handler != 0
            && (!image.executable_pc(result.handler as u64)
                || image.rva(result.handler_data as u64).is_none()))
    {
        return None;
    }
    *context = candidate;
    Some(result)
}
