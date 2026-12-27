"""Audit the immutable AMD64 metadata consumed by the pinned SEH unwinder."""

from collections import Counter
import struct


def audit_unwind_metadata(image, sections, table_rva, table_bytes, lifted_entries):
    """Report only structural evidence. No guest stack or handlers are executed."""
    records = {}
    runtime_ranges = set()
    opcodes = Counter()
    versions = Counter()
    handlers = set()
    errors = Counter()
    lifted = set(lifted_entries)

    def contains(rva, size, required, forbidden):
        return any(
            flags & required == required and not flags & forbidden
            and start <= rva <= start + length - size and rva <= len(image) - size
            for start, length, flags in sections
        )

    def immutable(rva, size):
        return contains(rva, size, 0x40000000, 0x80000000)

    def check_range(begin, end):
        if begin >= end or not contains(begin, end - begin, 0x20000000, 0x80000000):
            errors["runtime function outside executable section"] += 1
            return False
        return True

    def visit(info, active):
        if info in active:
            errors["cyclic chained unwind record"] += 1
            return
        if len(active) >= 32:
            errors["chained unwind record depth exceeds audit limit"] += 1
            return
        if info in records:
            return
        records[info] = None
        if not info or info % 4 or not immutable(info, 4):
            errors["invalid unwind header range"] += 1
            return
        tag, _, count, frame = struct.unpack_from("<BBBB", image, info)
        version, flags = tag & 7, tag >> 3
        versions[version] += 1
        if version not in (1, 2) or flags & ~7 or (flags & 4 and flags & 3):
            errors["unsupported unwind version or flags"] += 1
            return
        if not frame & 15 and frame >> 4:
            errors["frame offset without a frame register"] += 1
        tail = 4 + ((count + 1) & ~1) * 2
        extra = 12 if flags & 4 else 4 if flags & 3 else 0
        if not immutable(info, tail + extra):
            errors["truncated unwind codes or trailer"] += 1
            return
        index = 0
        while index < count:
            operation = image[info + 5 + index * 2]
            opcode, operand = operation & 15, operation >> 4
            # Slot widths follow the pinned native/seh/unwind.rs decoder.
            if opcode == 1 and operand in (0, 1):
                width = 2 + operand
            elif opcode in (4, 8) or (opcode == 6 and version == 2):
                width = 2
            elif opcode in (5, 9):
                width = 3
            elif opcode in (0, 2) or (opcode == 3 and operand == 0) or (opcode == 10 and operand <= 1):
                width = 1
            else:
                errors["unsupported unwind opcode or operands"] += 1
                return
            if index + width > count:
                errors["truncated unwind operation"] += 1
                return
            opcodes[opcode] += 1
            index += width
        records[info] = flags
        if flags & 4:
            begin, end, parent = struct.unpack_from("<III", image, info + tail)
            if check_range(begin, end):
                visit(parent, (*active, info))
        elif flags & 3:
            handler, = struct.unpack_from("<I", image, info + tail)
            if contains(handler, 1, 0x20000000, 0x80000000):
                handlers.add(handler)
            else:
                errors["language handler outside executable section"] += 1

    if table_bytes:
        if table_rva % 4 or table_bytes % 12 or not immutable(table_rva, table_bytes):
            errors["invalid runtime function table"] += 1
        else:
            for offset in range(table_rva, table_rva + table_bytes, 12):
                begin, end, info = struct.unpack_from("<III", image, offset)
                if check_range(begin, end):
                    runtime_ranges.add((begin, end))
                    visit(info, ())
    return {
        "runtimeFunctionCount": len(runtime_ranges),
        "unwindRecordCount": len(records),
        "chainedRecordCount": sum(flags is not None and flags & 4 != 0 for flags in records.values()),
        "versions": dict(sorted(versions.items())),
        "opcodes": dict(sorted(opcodes.items())),
        "languageHandlerCount": len(handlers),
        "liftedLanguageHandlerCount": len(handlers & lifted),
        "errors": dict(errors),
        "dispatchTested": False,
    }
