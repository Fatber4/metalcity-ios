# SSD Probe

A small iOS proof of concept for selecting a folder on an external SSD and reading a file directly from that folder. It streams the largest non-empty regular file it finds in 4 MiB chunks, reports total bytes and average throughput, and does not create an app-container copy.

## Build

GitHub Actions generates the Xcode project with XcodeGen and builds an unsigned iPhone app artifact. The artifact proves the project compiles; it is not signed and cannot be installed on an iPhone as-is. Device testing needs a signing and installation path, plus the physical SSD and iPhone.

## Run

1. Put a large test file in a folder on an SSD formatted for iPhone external storage.
2. Connect the SSD to the iPhone and open SSD Probe.
3. Tap **Choose SSD folder…** and select that folder in the Files picker.
4. Keep the drive connected while the app scans and reads the largest non-empty file.
5. Record the reported bytes and average MiB/s. Repeat after reconnecting the SSD.

The probe reads one file, not a game. It does not test random-access patterns, title compatibility, GPU behavior, or sustained gameplay. iOS file-provider access and throughput must be verified on the target iPhone and drive. If access fails or the drive is removed during a read, the probe reports the error and asks for the folder to be selected again.
