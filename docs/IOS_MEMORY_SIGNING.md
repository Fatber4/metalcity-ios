# Increased memory on iOS

The app requests `com.apple.developer.kernel.increased-memory-limit = true` in `SSDProbe/SSDProbe.entitlements`. The final signature and provisioning profile must both authorize the entitlement. iOS determines the actual budget for the device and process. A prior iPhone 17 test saw about 6 GB of headroom under its signing and launch conditions. Later standalone SideStore tests reported about 3.25 to 3.27 GB. Physical RAM is installed memory, footprint is the app's current memory cost, and headroom is an advisory measure of additional process capacity. The request travels in the signature and the provisioning profile authorizes it. iOS can adjust the budget under memory pressure and terminate the process.

## Generic app

1. Download `MetalCity-memory-sideload.ipa` from the Build SSD Probe or Windows iOS Toolchain Support artifact. Its ad-hoc signature carries the entitlement request for a sideloader to read.
2. Use a signer that preserves the request and provisions Increased Memory Limit for the exact App ID it signs. AltStore Classic documents support for this entitlement. If using SideStore, verify the signature and profile it produces. The ad-hoc input IPA still requires device signing.
3. Reinstall from that IPA using the same signed App ID, then launch directly from the Home Screen. In Diagnostics, open SSD Probe and record the process headroom before starting a test. Compare with the prior reading on the same device and iOS version.

For a signed development IPA extracted to a directory on macOS, check both sources:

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

[Apple entitlement documentation](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.kernel.increased-memory-limit) · [Apple signing diagnostics](https://developer.apple.com/documentation/bundleresources/diagnosing-issues-with-entitlements) · [AltStore Classic release notes](https://github.com/altstoreio/FAQ/blob/main/release-notes/altstore.md)
