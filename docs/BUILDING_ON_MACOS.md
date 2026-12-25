# Build MetalCity iOS on macOS

This tutorial builds the SSD Probe app from source on a Mac. A local Mac build is supported, but not required: the primary build path is the GitHub-hosted macOS runner used by the repository's Actions workflows.

## Requirements

- A Mac running a macOS version supported by the installed Xcode.
- Xcode with the iOS SDK and command-line tools installed.
- Homebrew, to install XcodeGen.
- Git, Python 3 and Rustup for the pinned compiler build.
- A clone of this repository.

The app's deployment target is iOS 17. The workflow build is unsigned, so installing its IPA on a physical iPhone requires a signing or sideloading method.

## Prepare the tools

Open Terminal and check that Xcode's command-line tools point at the Xcode installation you intend to use:

```sh
xcodebuild -version
xcode-select -p
```

If XcodeGen is not installed, install it with Homebrew:

```sh
brew install xcodegen
```

Clone the repository if you have not already, then enter its `SSDProbe` directory:

```sh
git clone https://github.com/Fatber4/metalcity-ios.git
cd metalcity-ios/SSDProbe
```

If the repository URL or account changes, use the clone URL shown on the GitHub repository page.

## Build the linked compiler

The app links Rust static libraries for the device and Apple Silicon simulator. On an Apple Silicon Mac, run the following from the `SSDProbe` directory. Install Rustup first if it is not already available.

```sh
rustup toolchain install 1.98.1
rustup target add --toolchain 1.98.1 aarch64-apple-ios aarch64-apple-ios-sim
mkdir -p ../.external
git clone https://github.com/BareMetalVI/BareMetalVI.git ../.external/BareMetalVI
git -C ../.external/BareMetalVI checkout --detach 36930a80903423245552408fea77ebf63c233739
RUSTUP_TOOLCHAIN=1.98.1 python3 ../tools/prepare_baremetalvi_ffi.py \
  --compiler-dir ../.external/BareMetalVI \
  --output-dir build/RustLibraries \
  --targets aarch64-apple-ios aarch64-apple-ios-sim
```

The script modifies the local compiler checkout to add the C ABI, runs bridge tests, and writes libraries and logs under `SSDProbe/build/RustLibraries`. Use a fresh checkout if you need to change the upstream revision. Intel Macs can build the device library with `--targets aarch64-apple-ios` and omit the Apple Silicon simulator test.

## Generate and build the Xcode project

Generate the Xcode project from the checked-in XcodeGen specification:

```sh
xcodegen generate
```

To build and run the test scheme on an available iPhone simulator, first list simulator devices:

```sh
xcrun simctl list devices available
```

Then use a simulator name shown in that list (for example, `iPhone 17`):

```sh
xcodebuild test \
  -project SSDProbe.xcodeproj \
  -scheme SSDProbe \
  -destination 'platform=iOS Simulator,name=iPhone 17'
```

This verifies the simulator build and unit tests. It does not test external SSD access or physical iPhone GPU behavior.

## Build an unsigned iPhone app and IPA

Build the ARM64 iOS device app without signing:

```sh
xcodebuild build \
  -project SSDProbe.xcodeproj \
  -scheme SSDProbe \
  -configuration Release \
  -sdk iphoneos \
  -arch arm64 \
  -derivedDataPath build \
  CODE_SIGNING_ALLOWED=NO
```

The built app should be at:

```text
build/Build/Products/Release-iphoneos/SSDProbe.app
```

Package it using the same `Payload` layout as the CI artifact:

```sh
mkdir -p ipa/Payload
ditto build/Build/Products/Release-iphoneos/SSDProbe.app ipa/Payload/SSDProbe.app
(cd ipa && zip -qr ../SSDProbe-unsigned.ipa Payload)
```

The resulting file is `SSDProbe-unsigned.ipa` in the `SSDProbe` directory. It is unsigned and will not install directly through normal iPhone app installation. Sign it with a valid development identity and provisioning profile, or use a sideloading route that signs apps for your device.

## Build with GitHub Actions instead

For the Windows CPU Toolchain diagnostic, use **Windows iOS Toolchain Support** to build `MetalCity-generic-unsigned.ipa`. Build the synthetic library and prepare the test IPA locally on Windows. [Windows build and package instructions](WINDOWS_AOT_TOOLCHAIN.md)

Push the source and run **Build SSD Probe** from the repository's Actions tab, or push a change matching that workflow's path filters. Download the `ssd-probe-unsigned-ipa` artifact from the completed workflow run. The runner performs the same XcodeGen and Xcode build steps without requiring a Mac on your side.

The Actions artifact and local unsigned IPA only establish that the app compiled and was packaged. Physical-device behavior must be checked on the iPhone, and iPhone 17 results do not automatically establish support for other models.
