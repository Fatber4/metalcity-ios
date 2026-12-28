"""Prepare checked runtime inputs for the private reachable DLL graph."""
import hashlib
import re
from pathlib import PureWindowsPath

from analyze_title import inspect_module
from title_import_resolver import ImportResolver
from title_startup_audit import contained, open_inventory, service_slots, source_file_receipts, unresolved_groups
from title_seh import prepare_resume_points


def resolve_startup_imports(slots, resolver, order, modules, *, storage=False):
    from title_inspection import STARTUP_FILE_BINDINGS, binding_for

    bindings, targets, indices, missing, details = [], [], [], [], []
    for slot in slots:
        binding = binding_for(slot)
        if storage and not binding:
            binding = STARTUP_FILE_BINDINGS.get((slot["module"].lower(), slot["function"]))
        target, provider = 0, 0
        resolution = resolver.resolve(slot["module"], slot["function"])
        if resolution["status"] == "local export candidate" and resolution["target"] in modules:
            plan = modules[resolution["target"]][-1]
            rva = resolution["rva"]
            readable = any(a <= rva < a + b and c & 0x40000000 and not c & 0x20000000 for a, b, c in plan[2])
            if rva in plan[-1] or readable:
                target, provider, binding = rva, order.index(resolution["target"]) + 1, None
        if not binding and not target:
            missing.append(slot)
        item = {"provider": slot["module"], "symbol": slot["function"], "iatRVA": slot["iatRVA"]}
        if binding:
            item.update(status="bounded host provider", adapter=binding[0], limits=binding[4])
        elif target:
            item.update(status="registered local export", target=order[provider - 1], targetRVA=target)
        else:
            reason = resolution["status"]
            if slot["module"].lower() == "xmem.dll" and slot["function"] in {"XMemAlloc", "XMemFree"}:
                reason = "requires checked title allocation hooks"
            item.update(status="unresolved", reason=reason)
        details.append(item)
        bindings.append(binding)
        targets.append(target)
        indices.append(provider)
    return bindings, targets, indices, missing, details


def build_group(experiment, scratch, compiler, root, batch, primary, dependency, runtime_header,
                *, include_executable=False):
    from title_batch import dependency_groups, packaged_modules
    from title_inspection import image_header, namespace_lifted_sources, plan_metadata

    report, inventory = open_inventory(batch)
    entry = report["readiness"]["entry"]
    groups = dependency_groups(entry, report["readiness"]["edges"])
    if report["readiness"]["graphTruncated"] or any(len(group) != 1 for group in groups):
        raise ValueError("Guarded DLL session requires a complete acyclic dependency graph")
    order = [group[0] for group in groups if group[0] != entry]
    cached = {row["path"]: row for row in packaged_modules(batch, report)}
    if not 1 <= len(order) < 32 or any(PureWindowsPath(path).suffix.lower() != ".dll" for path in order):
        raise ValueError("Guarded DLL session expects at most 31 reachable DLLs")
    if {primary[0]["path"], dependency[0]["path"]} - set(order):
        raise ValueError("The paired diagnostic must use two DLLs from the startup graph")

    sources, modules = [], {}
    headers = []
    for i, path in enumerate(order):
        name = f"group{i}"
        original = contained(root, path)
        if original.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Reachable DLL exceeds the bounded image loader")
        data = original.read_bytes()
        if hashlib.sha256(data).hexdigest() != inventory[path]["sha256"]:
            raise ValueError("Reachable DLL differs from its original inventory")
        meta = inspect_module(original, path, startup_details=True)
        if original.read_bytes() != data:
            raise ValueError("Reachable DLL changed while reading metadata")
        for pinned, label in ((primary, "primary"), (dependency, "dependency")):
            if pinned[0]["path"] == path:
                functions, resume = pinned[1:]
                headers.append(f"#define {name}_rt_unit {label}_rt_unit\n")
                break
        else:
            row = cached[path]
            if row["stage"] != "linked" or row["stubbed"]:
                raise ValueError("Guarded startup requires a complete cached lift for each DLL")
            work = contained(batch, row.get("workDirectory") or
                             str(PureWindowsPath(row["relativePath"]).parent.parent))
            units, digests = source_file_receipts(work)
            if (work / "rt.h").read_bytes() != runtime_header:
                raise ValueError("Cached DLL runtime header differs from the checked ABI input")
            functions_log = experiment.command("lift", f"{name}-funcs", [compiler, "funcs", original])
            functions = [int(line, 16) for line in functions_log.read_text(encoding="utf-8").splitlines()]
            if len(functions) != row["functions"]:
                raise ValueError("Cached DLL function count differs from the pinned compiler")
            generated = [*units, work / "table.c", work / "rt_unit.c"]
            for path_to_source in generated:
                if hashlib.sha256(path_to_source.read_bytes()).hexdigest() != digests[path_to_source.name]:
                    raise ValueError("Cached DLL source differs from its lift receipt")
            table = (work / "table.c").read_text(encoding="utf-8")
            symbols = set(re.findall(r"^void ((?:f|pad)_[0-9a-f_]+)\(Cpu \*c\);$", table, re.MULTILINE))
            if not {f"f_{value:x}" for value in functions}.issubset(symbols):
                raise ValueError("Cached DLL function table omits a discovered function")
            copied = namespace_lifted_sources(generated, symbols, name, scratch)
            resume = prepare_resume_points(copied[:-2], copied[-2], int(meta["imageBase"], 16))
            sources.extend(copied)
        prior = {"imports": meta["imports"],
                 "selected": {"relocations": meta["relocations"], "importSlots": len(meta["imports"])}}
        plan = plan_metadata(data, meta, prior, functions)
        modules[path] = (name, meta, functions, resume, plan)

    resolver = ImportResolver(list(inventory.values()))
    audit = []
    unresolved = {}
    slot_details = {}
    descriptors = []
    for path in order:
        name, meta, functions, resume, plan = modules[path]
        bindings, targets, indices, missing, details = resolve_startup_imports(meta["imports"], resolver, order, modules,
                                                                             storage=include_executable)
        edges = report["readiness"]["edges"][path]
        mask = sum(1 << order.index(target) for target in edges)
        headers.append(image_header(name, plan, functions, bindings, targets,
                                    PureWindowsPath(path).name, meta, resume, indices))
        tls = meta.get("tlsPlan")
        callbacks = tls["callbackRVAs"] if tls else []
        if callbacks:
            headers.append(f"static const u32 {name}_tls[] = {{{','.join(map(str, callbacks))}}};\n")
        entry_rva = int(meta["entryRVA"], 16)
        allowed = not (meta["delayImportsPresent"] or "tlsPlanError" in meta or
                       (entry_rva and entry_rva not in functions) or
                       any(callback not in functions for callback in callbacks))
        fields = [tls[key] if tls else 0 for key in
                  ("templateRVA", "templateBytes", "zeroFillBytes", "alignment", "indexRVA")]
        literal = ", ".join(map(str, fields))
        descriptors.append(f"{{{mask}, {int(allowed)}, {literal}, {len(callbacks)}, "
                           f"{name + '_tls' if callbacks else 'NULL'}}}")
        audit.append({
            "name": PureWindowsPath(path).name, "path": path, "inputSHA256": inventory[path]["sha256"],
            "imports": len(bindings), "staticUnresolved": len(missing),
            "firstUnresolved": f'{missing[0]["module"]}!{missing[0]["function"]}' if missing else None,
            "imageBytes": meta["imageSize"], "entryRVA": meta["entryRVA"],
        })
        unresolved[path] = missing
        slot_details[path] = details
    image_names = [module[0] for module in modules.values()]
    if include_executable:
        from title_executable import build_main

        main_header, main_sources, main_audit, main_plan, main_missing, main_details = build_main(
            scratch, root, batch, report, inventory, order, modules, runtime_header
        )
        headers.extend([main_header, "#define TITLE_PROCESS_ENABLED 1\n"])
        image_names.append("groupmain")
        sources.extend(main_sources)
        audit.append(main_audit)
        descriptors.append(main_plan)
        unresolved[entry] = main_missing
        slot_details[entry] = main_details
    headers.append("#define TITLE_GROUP_ENABLED 1\n")
    headers.append("static const TitleImage *const startup_images[] = {" +
                   ", ".join("&" + name + "_image" for name in image_names) + "};\n")
    headers.append("static const TitleGroupPlan startup_plans[] = {" + ",\n".join(descriptors) + "};\n")
    categories = unresolved_groups({
        path: {"reachable": True, "services": service_slots(slots),
               "ordinaryImports": [dict(slot, classification="unresolved in checked session") for slot in slots]}
        for path, slots in unresolved.items()
    })
    return "".join(headers), sources, audit, categories, slot_details
