# MetalCity

MetalCity explores whether Xbox Series X|S game data can run locally on iPhone through an iOS compatibility layer. The long-term idea is informed by projects such as VODKA, Larp, and MetalVI, while builds use GitHub Actions macOS runners because the project has no Mac.

This is an experimental feasibility project. A full commercial game running on iPhone is a research goal, not a current capability.

For the fuller goals, technical risks, and milestone plan, see the [project summary](PROJECT_SUMMARY.md).

## Storage design

The IPA is intended to contain the launcher and essential runtime files. Large game files should remain on an external SSD and be read directly in place, without copying the full title into iPhone storage. The app must obtain user-granted access through iOS Files and handle the drive being disconnected.

## Current milestone: SSD Probe

The first milestone is verifying that an iPhone app can select a folder on an external SSD, read a large file directly, and measure throughput. The probe scaffold is in [`SSDProbe/`](SSDProbe/README.md). It does not run Xbox games or test game compatibility.

The GitHub Actions workflow builds an unsigned iPhone app artifact on a macOS runner. An unsigned artifact still needs a signing and installation path before it can be tested on a physical iPhone.

## Roadmap

1. Build the SSD Probe with GitHub Actions.
2. Sign, install, and run it on the target iPhone.
3. Verify direct SSD reads, disconnect behavior, and sustained throughput.
4. Prototype small, isolated CPU or graphics translation workloads.
5. Reassess feasibility before attempting a full game launch.

## References

- [VODKA Xbox Series compatibility layer](https://vodkawindows.com/en/guides/xbox-series-compatibility-layer/)
- [MetalVI architecture](https://github.com/Aoody743/MetalVI/blob/main/docs/architecture.md)
- [Apple: External storage devices on iPhone](https://support.apple.com/en-euro/guide/iphone/iph95baac91f/ios)
- [Apple: Providing access to directories](https://developer.apple.com/documentation/uikit/providing-access-to-directories)
