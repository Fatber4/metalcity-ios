# MetalCity

MetalCity explores whether Xbox Series X|S game data can run locally on iPhone through an iOS compatibility layer. The main research references are [MetalVI](https://github.com/Aoody743/MetalVI) and [larp-more-better](https://github.com/larp-more-better/larp-more-better); [Portwatch VI](https://portwatch-vi.xyz/) is a discovery list for other candidates. Builds use GitHub Actions macOS runners because the project has no Mac.

This is an experimental feasibility project. A full commercial game running on iPhone is a research goal, not a current capability.

For the fuller goals, technical risks, and milestone plan, see the [project summary](PROJECT_SUMMARY.md).

## Storage design

The IPA is intended to contain the launcher and essential runtime files. Large game files should remain on an external SSD and be read directly in place, without copying the full title into iPhone storage. The app must obtain user-granted access through iOS Files and handle the drive being disconnected.

## Research references

- **MetalVI** is the primary Apple-platform architecture reference. Its current public project targets macOS on Apple Silicon; iPad and iPhone are future work, so it is not a ready-made iOS runtime.
- **larp-more-better** provides Xbox Series GDK runtime and graphics-translation research material. It is Windows x64 focused and GPL-3.0 licensed; review its license before reusing code.
- **Portwatch VI** is a discovery source only. Verify each candidate's canonical source and license independently. The earlier `vodkawindows.com` link was fake; the real VODKA project site and GitHub were shut down, per the project owner's correction.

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

- [MetalVI source and architecture](https://github.com/Aoody743/MetalVI/blob/main/docs/architecture.md)
- [larp-more-better source and license](https://github.com/larp-more-better/larp-more-better)
- [Portwatch VI tracker](https://portwatch-vi.xyz/)
- [Apple: External storage devices on iPhone](https://support.apple.com/en-euro/guide/iphone/iph95baac91f/ios)
- [Apple: Providing access to directories](https://developer.apple.com/documentation/uikit/providing-access-to-directories)
