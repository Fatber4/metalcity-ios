# Real-title compatibility analysis

Run the inventory locally from the repository root. Supply a fresh output directory outside the game folder.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\analyze-title.ps1 -GameDirectory 'E:\XboxGames\MyGame' -OutputDirectory '.\build\title-analysis'
~~~

The tool reads loose PE32+ EXE and DLL files and optional root AppX metadata. It records sections, imports, exports, relocations, TLS and exception directory presence. Malformed files are listed as errors. It writes title-report.json, title-report.md, imports.csv, modules.json, shader-summary.json and analysis.log.

Kernel32 clock functions have limited synthetic verification. Title exports are candidates for linking. Unknown ordinals require further investigation. The analyzer does not execute or translate modules. Instruction coverage, dynamic imports, delay imports and shader containers require further analysis. The shader summary records that limitation.

Reports contain local paths, symbol names and hashes. Review before sharing. Keep game files and reports local. The existing BareMetalVI-iOS AOT and on-device shader pipelines remain the production direction.

The focused Real Title Compatibility CI workflow runs synthetic Python tests and PowerShell syntax checks. The local main branch was fast-forwarded from 4c225a5 to 1bc3b2e through the launcher and prepared-streaming history. Feature branches remain available.


## Entry dependency tracing

The analyzer writes `dependency-report.json`. With one inventoried EXE it traces that entry automatically. With several, pass `-EntryModule` and the relative path of the intended EXE. Choose a fresh output directory for each run.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\analyze-title.ps1 -GameDirectory 'E:\XboxGames\MyGame' -OutputDirectory '.\build\title-dependencies' -EntryModule 'game.exe'
~~~

The report orders imports by the shortest static module depth from the entry and the number of referring modules. It follows named and ordinal exports through bounded local forwarder chains, reports cycles, and refuses ambiguous module names. Resolution records include their source, chain and terminal RVA where available. It records preferred bases, image sizes, entry RVAs, IAT slots, TLS directories, relocations and exception metadata for reachable modules. These are preparation requirements. The diagnostic does not allocate guest address ranges, write IAT entries or initialize TLS and unwind state for arbitrary modules. Runtime search order, dynamic imports, delay imports and actual startup call order require separate verification.

The profile API-set clock names are candidates for the existing synthetic clock bridge. The analyzer leaves the Xbox contract mapping unverified and keeps other API sets separate. [Windows API-set model](https://learn.microsoft.com/en-us/windows/win32/apiindex/windows-apisets) ? [Microsoft API-set reference](https://learn.microsoft.com/en-us/uwp/win32-and-com/win32-apis)


## Resolver integration and upstream review

The resolver extends the existing MetalCity PE inventory. It reuses the inventory's RVA-to-file mapping and passes the current ABI v3 fixture through a preflight that compares the resolver's export RVA and parsed IAT slot with the existing strict AOT fixture parser. The runtime keeps its verified two-module registry, relocations and typed dispatch.

- The existing BareMetalVI-iOS pin is e704259a1e9da89fb20d0daf8e182c8268bab8b3. The audit covered the PE model, the native loader's export lookup and forwarder handling, image relocation and TLS templates, and the recompilation host's module registration and typed dispatch. The resolver applies the same separation of provider, symbol and address at preflight. It imports no new upstream source. The build still uses the pinned recompiler and retains its existing GPL attribution. [Pinned fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) ? [AOT source audit](BAREMETALVI_AOT.md#pin-and-source-audit)
- The original BareMetalVI documentation describes its native loader and generated import handlers. VIvid describes its macOS Rust host, while LARP and XCL target Windows. These projects informed the separation of static resolution from host-specific execution. No new code or system alias tables were taken from them. Public GDK samples describe supported developer APIs and leave the console API-set schema unverified. [BareMetalVI architecture](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/architecture.md) ? [VIvid](https://github.com/Deya012/VIvid) ? [LARP](https://github.com/larp-more-better/larp-more-better) ? [XCL](https://github.com/xcl-dev/xcl) ? [Public GDK samples](https://github.com/microsoft/Xbox-GDK-Samples)
- Import/export table handling and forwarder syntax follow Microsoft's PE format. The versioned profile-contract entries remain candidates for the known synthetic Kernel32 handlers. Unknown system imports remain unresolved and no success stubs are installed. [PE/COFF format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)

**Validation workflow.** Run **Real Title Compatibility CI** for the synthetic parser, linked PE fixtures, native Windows forwarded-data check and PowerShell syntax. **BareMetalVI AOT Subsystem CI** covers the existing lifted ABI comparisons, including the ABI v3 preflight. The linked synthetic data fixture has its own native Windows check. Lifted general forwarders, IAT binding for arbitrary modules, TLS callbacks and unwind handling remain future runtime work.

### Local Windows evidence

LLVM 21.1.8 built a synthetic EXE and three DLLs at distinct preferred bases. Static analysis resolved the named import through two forwarders to an ordinal-only data export, found the intermediary DLL's ordinal import, and identified the leaf DIR64 relocation. A child process checked that the Windows loader returned the same forwarded data address and relocated the stored pointer. An overwritten terminator at the end of the export directory was rejected. Separate synthetic records verified missing modules, missing exports, cycles and depth limits.

The existing AOT fixture comparisons passed on Windows. ABI v1 matched 134 cases, ABI v2 matched 24 cases, and ABI v3 matched eight cases plus nine dependency rejections. ABI v3 used the new resolver only for preparation. The new forwarder fixture has no lifted execution result.
