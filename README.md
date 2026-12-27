# Fieldbook downloads

Most people can [download the browser ZIP](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-browser.zip), unzip it and open **Fieldbook.html**. It works offline.

For scripting and CI, use the native package. It includes two compiled Eshkol programs, Python command-line tools and the same local web interface. Run `python3 fieldbook.py serve` in the extracted `native` directory. On Windows, use `python` instead of `python3`.

| Platform | x64 | ARM64 |
|---|---|---|
| macOS desktop | [Intel app](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-x64-app.zip) | [Apple Silicon app](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-arm64-app.zip) |
| macOS CLI | [Intel](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-x64.tar.gz) | [Apple Silicon](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-arm64.tar.gz) |
| Linux CLI | [x64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-linux-x64.tar.gz) | [ARM64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-linux-arm64.tar.gz) |
| Windows CLI | [x64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-windows-x64.zip) | [ARM64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-windows-arm64.zip) |

The standalone Mac app is ad-hoc signed and has no Apple notarization. The CLI needs Python 3.10 or newer. On Linux use a glibc distribution with OpenSSL 3 and libstdc++. We test Debian 12 and 13. AlmaLinux 9 has an older runtime than these packages require.

These are development previews. All six platforms passed [the same build and replay checks](https://github.com/tsotchke/eshkol-fieldbook/actions/runs/52163673283) at [556ff82](https://github.com/tsotchke/eshkol-fieldbook/tree/556ff821c7b2d34acbcbca67fea825fde2ecf6d3). Compare your file with [SHA256SUMS](SHA256SUMS) before running it. [Source and instructions](https://github.com/tsotchke/eshkol-fieldbook) · [Build records](https://github.com/tsotchke/eshkol-fieldbook/actions/workflows/checks.yml)
