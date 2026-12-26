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

The report orders imports by the shortest static module depth from the entry and the number of referring modules. It distinguishes missing, ambiguous, ordinal, forwarded and local export candidates and records TLS, relocations and exception metadata for reachable modules. Runtime search order, dynamic imports, delay imports and actual startup call order require separate verification.

The profile API-set clock names are candidates for the existing synthetic clock bridge. The analyzer leaves the Xbox contract mapping unverified and keeps other API sets separate. [Windows API-set model](https://learn.microsoft.com/en-us/windows/win32/apiindex/windows-apisets) ? [Microsoft API-set reference](https://learn.microsoft.com/en-us/uwp/win32-and-com/win32-apis)
