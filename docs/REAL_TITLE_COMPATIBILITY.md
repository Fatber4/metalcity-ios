# Real-title compatibility analysis

Run the inventory locally from the repository root. Supply a fresh output directory outside the game folder.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\analyze-title.ps1 -GameDirectory 'E:\XboxGames\MyGame' -OutputDirectory '.\build\title-analysis'
~~~

The tool reads loose PE32+ EXE and DLL files and optional root AppX metadata. It records sections, imports, exports, relocations, TLS and exception directory presence. Malformed files are listed as errors. It writes title-report.json, title-report.md, imports.csv, modules.json, shader-summary.json and analysis.log.

Kernel32 clock functions have limited synthetic verification. Title exports are candidates for linking. Unknown ordinals require further investigation. The analyzer does not execute or translate modules. Instruction coverage, dynamic imports, delay imports and shader containers require further analysis. The shader summary records that limitation.

Reports contain local paths, symbol names and hashes. Review before sharing. Keep game files and reports local. The existing BareMetalVI-iOS AOT and on-device shader pipelines remain the production direction.

The focused Real Title Compatibility CI workflow runs synthetic Python tests and PowerShell syntax checks. The local main branch was fast-forwarded from 4c225a5 to 1bc3b2e through the launcher and prepared-streaming history. Feature branches remain available.
