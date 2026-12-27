# Fieldbook downloads

Most people can [download the browser ZIP](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-browser.zip), unzip it and open **Fieldbook.html**. It works offline.

[Open Fieldbook in the browser](https://tsotchke.github.io/eshkol-fieldbook/). Choose **Project** and click **Try a sample project**. Calibration passes, and 3 of 11 readings exceed the comparison limits. Save the project and a colleague can reopen it offline. Fieldbook recalculates both decisions.

![The sample project shows a passing calibration and a comparison that needs review.](Fieldbook-project.png)

For scripting and CI, use the native package. It includes two compiled Eshkol programs, Python command-line tools and the same local web interface. Run `python3 fieldbook.py serve` in the extracted `native` directory. On Windows, use `python` instead of `python3`.

| Platform | x64 | ARM64 |
|---|---|---|
| macOS desktop | [Intel app](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-x64-app.zip) | [Apple Silicon app](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-arm64-app.zip) |
| macOS CLI | [Intel](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-x64.tar.gz) | [Apple Silicon](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-macos-arm64.tar.gz) |
| Linux CLI | [x64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-linux-x64.tar.gz) | [ARM64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-linux-arm64.tar.gz) |
| Windows CLI | [x64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-windows-x64.zip) | [ARM64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-windows-arm64.zip) |

The standalone Mac app is ad-hoc signed and has no Apple notarization. The CLI needs Python 3.10 or newer. On Linux use a glibc distribution with OpenSSL 3 and libstdc++. We test Debian 12 and 13. AlmaLinux 9 has an older runtime than these packages require.

These are 0.3 development previews. All six platforms passed [the same build and replay checks](https://github.com/tsotchke/eshkol-fieldbook/actions/runs/52170543549) at [06f94d0](https://github.com/tsotchke/eshkol-fieldbook/tree/06f94d08575c40603225c126be2ca649d068b795). Compare your file with [SHA256SUMS](SHA256SUMS) before running it. [Source and instructions](https://github.com/tsotchke/eshkol-fieldbook) · [Build records](https://github.com/tsotchke/eshkol-fieldbook/actions/workflows/checks.yml)

## Try a past change with a colleague

Pick a change whose outcome you already know. Use two columns of measurements that you can share. Choose the limits before you look at the new readings. Start from **Try a sample project** and choose **Edit comparison**. Replace both tables and set your limits. Click **Run comparison**, then **Project** and **Run both checks**. The sample calibration is a separate example. Judge your change by the comparison.

Save the project. Can your colleague reproduce and explain the decision without help? Try a second case with your usual tool first. Record setup time, whether each verdict was right and the first confusing step. Keep your notes locally. At the next real revision, see which tool you reach for.
