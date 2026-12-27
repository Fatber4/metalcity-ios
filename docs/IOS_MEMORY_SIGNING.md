# Increased memory on iOS

The app requests `com.apple.developer.kernel.increased-memory-limit = true` in `SSDProbe/SSDProbe.entitlements`. The final app signature must claim the entitlement and the provisioning profile must authorize it. Some sideloading configurations omit the request when re-signing or use a profile that lacks the capability. SideStore issue #1616 documents reports involving free Apple Accounts, including cases where a profile listed the capability but the installed app lacked it. [Apple provisioning profiles](https://developer.apple.com/documentation/technotes/tn3125-inside-code-signing-provisioning-profiles) · [SideStore issue #1616](https://github.com/SideStore/SideStore/issues/1616)

iOS sets the effective memory budget for the device and running process. On the base iPhone 17, the LiveContainer readiness run sampled 5.96 GB of headroom. Earlier standalone SideStore runs sampled approximately 3.25 to 3.27 GB. These runs used different signing or launch configurations, and their effective entitlements were not independently inspected. Headroom measures the estimated memory available for additional allocations at the time of the sample. It can change during a session. [Apple memory entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.kernel.increased-memory-limit) · [Apple process memory API](https://developer.apple.com/documentation/os/os_proc_available_memory)

## Generic app

1. Download `MetalCity-memory-sideload.ipa` from the Build SSD Probe or Windows iOS Toolchain Support artifact. Its ad-hoc signature carries the entitlement request for a sideloader to read.
2. Use a signer that preserves the request and provisions Increased Memory Limit for the exact App ID it signs. AltStore Classic documents support for this entitlement. If using SideStore, verify the signature and profile it produces. The ad-hoc input IPA still requires device signing.
3. Reinstall from that IPA using the same signed App ID, then launch directly from the Home Screen. In Diagnostics, open SSD Probe and record the process headroom before starting a test. Compare with the prior reading on the same device and iOS version.

## If the entitlement is missing

- **Switch sideloaders or signing workflows.** Reinstall with a workflow that provisions the capability for the exact App ID and preserves the request in the executable signature. AltStore Classic documents support for the entitlement. For a hosted launch, verify the signature and profile of the LiveContainer instance that actually runs MetalCity. LiveContainer documents Impactor as an installation option that adds the entitlement to the host. [AltStore Classic release notes](https://github.com/altstoreio/FAQ/blob/main/release-notes/altstore.md) · [LiveContainer installation guide](https://livecontainer.github.io/docs/installation/lc_sidestore#method-1-impactor)
- **Use iRAM-Plus for Apple Account signing.** Its maintainers document enabling the capability on-device with the Apple Account used to sign the target, followed by reinstalling through the sideloader. Select MetalCity for standalone launch or the LiveContainer host for hosted launch. Its documented support applies to Apple Account signing and excludes apps installed with public enterprise certificates. This is a third-party option and has yet to be verified with MetalCity. [iRAM-Plus project and instructions](https://github.com/NexSideloading/iRAM-Plus)
- **Check the resulting installation.** Verify that the profile and signed executable both contain the key. Run the same MetalCity diagnostic on the same device, iOS version, and launch path. Compare measured headroom before and after the signing change. Repeat the check after a refresh if it re-signs the app. Use the measured budget for launch and streaming, with room for other allocations and changes in memory pressure. [Apple process memory API](https://developer.apple.com/documentation/os/os_proc_available_memory)

For a signed development IPA extracted to a directory on macOS, check the installed build's signing inputs with these commands. Set `app` to the host bundle when testing LiveContainer.

~~~bash
app=Payload/SSDProbe.app
codesign --display --entitlements - "$app" > signed-entitlements.plist
security cms -D -i "$app/embedded.mobileprovision" > profile.plist
/usr/libexec/PlistBuddy -c 'Print :com.apple.developer.kernel.increased-memory-limit' signed-entitlements.plist
/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.developer.kernel.increased-memory-limit' profile.plist
~~~

Both commands should print `true`. If the profile lacks the key, enable Increased Memory Limit for the signing App ID using Apple signing tools, then obtain a fresh profile and sign again. If the profile has the key but the executable lacks it, reinstall using a signer that applies it. Keep signing materials local. Use the measured budget even when both checks pass.

## Windows preparation

Keep using the unsigned generic IPA as input to the Windows packager. After adding native modules, sign the nested frameworks and then the app with your authorized profile and entitlements. See the [Windows signing instructions](WINDOWS_AOT_TOOLCHAIN.md#sign-install-and-test).

The controlled initialization diagnostic samples the running process during the synthetic boundary test and paired inspection. Record whether the app runs standalone or through LiveContainer when returning logs. The 54/63 logs reported 5.96 GB minimum headroom and did not declare the signing method. Earlier standalone and LiveContainer measurements remain separate baselines. [Combined diagnostic procedure](CONTROLLED_DLL_INITIALIZATION.md#iphone-test)

## Launcher memory budget

The Game Library shows sampled process footprint and available headroom. It reports an unavailable estimate for titles without a supported working-set estimate. The prepared CPU fixture budgets an estimated 8 MiB for setup and execution, a default 32 MiB reserve that can be adjusted in the launcher, and up to two 4 KiB cache blocks. It samples headroom again before guest entry. A low budget reduces the selected cache to one block or blocks the run if the minimum does not fit. The reserve and fixture estimate are policy defaults for this diagnostic. LiveContainer readings include memory already used by the host process.

The SSD host checks for memory warnings and low headroom at guest I/O callbacks. It stops the current run through the existing I/O failure and cleanup path on pressure. After a warning, the launcher selects at most one cache block for the next run. The current native fixture uses fixed-size cache backing, so selecting fewer blocks changes cache use rather than resizing a live allocation. The policy accounts for prospective CPU, Metal, overlapping shared allocations and temporary buffers. The current prepared fixture requests CPU memory only. iOS determines live headroom, which already reflects resident process allocations. [Apple process memory API](https://developer.apple.com/documentation/os/os_proc_available_memory) · [Metal working-set recommendation](https://developer.apple.com/documentation/metal/mtldevice/recommendedmaxworkingsetsize)

[Apple entitlement documentation](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.kernel.increased-memory-limit) · [Apple signing diagnostics](https://developer.apple.com/documentation/bundleresources/diagnosing-issues-with-entitlements) · [AltStore Classic release notes](https://github.com/altstoreio/FAQ/blob/main/release-notes/altstore.md)
