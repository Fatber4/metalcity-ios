//! Checked Win64 argument and guest-memory access for the pinned printf engine.
use crate::printf_engine::printf;

pub(super) const MAX_FIELD: usize = 4096;
pub(super) const MAX_RESULT: usize = 16384;
const MAX_SLOTS: usize = 256;

pub(super) trait Args {
    fn u64(&mut self) -> Option<u64>;
    fn read_string(&self, address: u64, wide: bool, precision: Option<usize>) -> Option<Vec<u32>>;
}

pub(crate) struct ReadableRegion<'a> {
    pub address: u64,
    pub contents: &'a [u8],
}

struct CheckedArgs<R> {
    read: R,
    next: u64,
    consumed: usize,
}

impl<R: Fn(u64, &mut [u8]) -> bool> CheckedArgs<R> {
    fn units(&self, address: u64, wide: bool, precision: Option<usize>) -> Option<Vec<u32>> {
        let step = if wide { 2 } else { 1 };
        let max = precision.unwrap_or(MAX_FIELD);
        if max > MAX_FIELD {
            return None;
        }
        let mut output = Vec::new();
        for index in 0..max {
            let mut bytes = [0; 2];
            if !(self.read)(address.checked_add((index * step) as u64)?, &mut bytes[..step]) {
                return None;
            }
            let unit = if wide {
                u32::from(u16::from_le_bytes(bytes))
            } else {
                u32::from(bytes[0])
            };
            if unit == 0 {
                return Some(output);
            }
            // The local narrow adapter models the default C locale and limits
            // conversions of guest wide strings to its ASCII subset.
            if wide && unit > 0x7f {
                return None;
            }
            output.push(unit);
        }
        if precision.is_some() {
            return Some(output);
        }
        let mut end = [0; 2];
        ((self.read)(address.checked_add((max * step) as u64)?, &mut end[..step])
            && end == [0; 2]).then_some(output)
    }
}

impl<R: Fn(u64, &mut [u8]) -> bool> Args for CheckedArgs<R> {
    fn u64(&mut self) -> Option<u64> {
        if self.next % 8 != 0 || self.consumed == MAX_SLOTS {
            return None;
        }
        let mut bytes = [0; 8];
        if !(self.read)(self.next, &mut bytes) {
            return None;
        }
        self.next = self.next.checked_add(8)?;
        self.consumed += 1;
        Some(u64::from_le_bytes(bytes))
    }

    fn read_string(&self, address: u64, wide: bool, precision: Option<usize>) -> Option<Vec<u32>> {
        self.units(address, wide, precision)
    }
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum SecureFormatError {
    InvalidParameter,
    Range,
}

/// Formats into an owned writable slice. The caller implements guest errno,
/// invalid-parameter policy and pointer ownership at the actual import boundary.
pub(crate) fn secure_printf(
    options: u64,
    destination: &mut [u8],
    format: u64,
    locale: u64,
    slots: u64,
    read: impl Fn(u64, &mut [u8]) -> bool,
) -> Result<usize, SecureFormatError> {
    use SecureFormatError::{InvalidParameter, Range};
    let first = destination.first_mut().ok_or(InvalidParameter)?;
    *first = 0;
    if options != 0 || locale != 0 || format == 0 {
        return Err(InvalidParameter);
    }
    let mut args = CheckedArgs {
        read,
        next: slots,
        consumed: 0,
    };
    let format = args.units(format, false, None).ok_or(InvalidParameter)?;
    let units = printf(&format, false, options, &mut args).ok_or(InvalidParameter)?;
    if units.len() >= destination.len() {
        return Err(Range);
    }
    for (out, unit) in destination.iter_mut().zip(&units) {
        *out = *unit as u8;
    }
    destination[units.len()] = 0;
    Ok(units.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(
        spec: &[u8],
        slots: &[u8],
        text: &[u8],
        capacity: usize,
    ) -> (Result<usize, SecureFormatError>, Vec<u8>) {
        let mut destination = vec![0xa5; capacity];
        let regions = [
            ReadableRegion {
                address: 0x1000,
                contents: spec,
            },
            ReadableRegion {
                address: 0x2000,
                contents: slots,
            },
            ReadableRegion {
                address: 0x3000,
                contents: text,
            },
        ];
        let result = secure_printf(0, &mut destination, 0x1000, 0, 0x2000, |address, out| {
            let mut matches = regions.iter().filter_map(|region| {
                let start = usize::try_from(address.checked_sub(region.address)?).ok()?;
                region.contents.get(start..start.checked_add(out.len())?)
            });
            let Some(bytes) = matches.next() else { return false; };
            if matches.next().is_some() { return false; }
            out.copy_from_slice(bytes);
            true
        });
        (result, destination)
    }

    #[test]
    fn matches_the_windows_baseline_and_clears_a_short_destination() {
        let slots: Vec<_> = [0xabcdef01fffffff9u64, 2.5f64.to_bits(), 0x3000]
            .into_iter()
            .flat_map(u64::to_le_bytes)
            .collect();
        let (result, bytes) = run(b"%ld %.1f %s\0", &slots, b"guest\0", 32);
        assert_eq!(result, Ok(12));
        assert_eq!(&bytes[..13], b"-7 2.5 guest\0");
        let (result, bytes) = run(b"%ld %.1f\0", &slots, b"", 4);
        assert_eq!(result, Err(SecureFormatError::Range));
        assert_eq!(bytes, [0, 0xa5, 0xa5, 0xa5]);
    }

    #[test]
    fn rejects_missing_slots_unterminated_strings_and_budget_exhaustion() {
        let pointer = 0x3000u64.to_le_bytes();
        for (format, args, text) in [
            (&b"%s\0"[..], &pointer[..7], &b"guest\0"[..]),
            (b"%s\0", &pointer, b"guest"),
            (b"%n\0", &pointer, b""),
            (b"%9000000d\0", &pointer, b""),
            (b"%*d\0", &i64::MAX.to_le_bytes(), b""),
            (b"%s", &pointer, b"guest\0"),
        ] {
            let (result, bytes) = run(format, args, text, 32);
            assert_eq!(result, Err(SecureFormatError::InvalidParameter));
            assert!(bytes[0] == 0 && bytes[1..].iter().all(|byte| *byte == 0xa5));
        }
        let (result, bytes) = run(b"%.3s\0", &pointer, b"abc", 9);
        assert_eq!(result, Ok(3));
        assert_eq!(&bytes[..4], b"abc\0");
    }
}
