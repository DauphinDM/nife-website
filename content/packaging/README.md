# Installation and packages

Nife is published as stable releases and rolling nightly builds. Stable releases are built from `main`, tagged with immutable annotated `v*` tags, and listed on the [GitHub releases page](https://github.com/DauphinDM/nife/releases). The root `VERSION` file sets the current release version.

## Release channels

| Channel | Source | What you get |
| --- | --- | --- |
| Stable | `main`, immutable `v*` tags | Linux portable tarball, `.deb`, `.rpm`, AppImage and Arch package; Windows x64 portable ZIP; source tarball. Each asset has a `.sha256` checksum. |
| Nightly | `development`, rolling `nightly` tag | Prerelease builds named `<base>-nightly.<YYYYMMDD>` from the current version and UTC date. Nightly builds are never marked latest and never update package indexes or AUR. |

Use stable releases for projects and daily work. Use nightly builds only to test upcoming changes. Native Windows execution is still unverified; Windows binaries run under Wine in the project's test suite and are not code-signed.

## Choosing libraries

Full Linux packages, a full CMake install, and the Windows portable ZIP include all 48 libraries. For a smaller install, choose components with the [Nife Installation Manager](https://github.com/DauphinDM/nife-installation-manager/releases/latest) or CMake `--component` flags.

Component selection is driven by `lib/catalog.json`: each module maps to a `lib-<lowercase-name>` component and includes its dependencies. For example, `lib-ppm` includes `Graphics`, and `lib-json` includes `Utf8`. Run `nifec --list-libs` to see the modules available in your install, then use their names directly in source, such as `using Ppm;`. The compiler loads required modules from `share/nife/lib` automatically.

## Package managers and repositories

| Channel | Metadata or install source |
| --- | --- |
| Signed APT, DNF, and pacman repositories | [nife-packages](https://dauphindm.github.io/nife-packages/) mirrors `packaging/indexes/nife-packages`. Signing key fingerprint: `6956B753A5C1751DA32C42AB6CB270459AF64E01`. |
| Homebrew | `packaging/indexes/homebrew-nife` publishes the formula in `DauphinDM/homebrew-nife`. |
| Scoop | `packaging/indexes/scoop-nife` publishes the bucket manifest in `DauphinDM/scoop-nife`. |
| winget and Chocolatey | Manifest and package sources live under `packaging/winget` and `packaging/chocolatey`. |
| Nix | `flake.nix` and `flake.lock` define the local flake and pin `nixpkgs`. |

The [Installation Manager](https://github.com/DauphinDM/nife-installation-manager/releases/latest) is a separate desktop application that installs, updates, repairs, and removes Nife toolchains and components. It is not built or packaged inside Nife releases. Release and nightly workflows never publish AUR automatically; stable AUR publication remains on hold.

The graphical examples need SDL2, OpenGL, and Vulkan at runtime. The engine host needs the .NET 10 SDK. The optional Neat helper uses GTK 3 on Linux and Win32 controls on Windows; WebFrame and embedded web views use WebKitGTK 4.1 on Linux and the installed WebView2 runtime on Windows.

## License and signing

The repository has no `LICENSE` file. `LicenseRef-Nife` is metadata, not a license grant. Windows binaries are not code-signed. Review the [Limits & Status](../README.md#limits) page before adopting Nife for a project.
