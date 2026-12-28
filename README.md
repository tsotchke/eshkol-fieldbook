# Eshkol experiment suite

[**Check model gradients**](https://fieldbook.eshkol.ai/tools/gradients) · [**Run in GitHub Actions**](TENSORS.md#check-every-change-in-github-actions) · [**Export your own tensors**](TENSORS.md#check-your-own-model) · [**Compare Eshkol with PyTorch**](TENSORS.md#reproduce-the-calibration-example)

[**Write two models**](https://fieldbook.eshkol.ai/tools/workshop) · [**Choose two links**](https://fieldbook.eshkol.ai/tools/stock) · [**Browse lessons**](https://fieldbook.eshkol.ai/tools/library/) · [**Install the SDK**](WORKSHOP.md#run-the-sdk-and-agent) · [**San Francisco trial**](studies/san-francisco-20261228/README.md)

[**Review a numerical change**](https://fieldbook.eshkol.ai/tools/review) · [**Fit a coasting rate**](https://fieldbook.eshkol.ai/tools/coast) · [**Run the checks in CI**](LAB.md#run-the-check-in-a-pull-request)

[Open the browser tools](https://fieldbook.eshkol.ai/tools/) · [Try the flight study](https://fieldbook.eshkol.ai/tools/flight/) · [Open the guide for this development branch](SUITE.md) · [Build the models](tools/README.md) · [See the project plan](ROADMAP.md)

The browser applications share Eshkol code with native programs. **Fieldbook** compares repeated measurements. **Motion** estimates a trajectory. **Linkage** checks targets against a design. **Forecast** lets one author save a question and predictions, and another record what happened. The Python caller and local agent share the native executables.

[Import a sensor log](https://fieldbook.eshkol.ai/tools/forecast#instrument) · [Read the import guide](SUITE.md#import-an-instrument-log) · [Replay the New York Harbor forecasts](https://fieldbook.eshkol.ai/tools/battery/) · [Inspect the readings](studies/battery-20261228/README.md) · [Check your own measurements in Linkage](https://fieldbook.eshkol.ai/tools/linkage#observations)

[Native previews for macOS, Windows and Linux](SUITE.md#native-previews) · [Offline browser ZIP](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/instrument-log-1/Eshkol-offline.zip) · [Review history](https://fieldbook.eshkol.ai/tools/history/#compare) · [Fieldbook 0.3](https://fieldbook.eshkol.ai/)

## Eshkol Fieldbook

At x = 5, a reading fell from **4.50 to 4.39**. Is that a bug, noise, or a change worth chasing?

[**Open Fieldbook in your browser**](https://tsotchke.github.io/eshkol-fieldbook/) · [**Download the offline browser app**](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-browser.zip) · [Check the download](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/SHA256SUMS) · [Build from source](#build-from-source)

Choose **Compare revisions** in the browser. No installation is needed. Once the page opens you can disconnect. If you downloaded the ZIP, unzip it and open **Fieldbook.html**.

The browser runs [the calibration model](src/model.esk) and [the comparison rule](src/compare.esk) locally in the Eshkol WebAssembly VM. JavaScript handles the controls, checks the engine responses, combines the two verdicts and draws the graphs.

In the example we allow an absolute change of 0.02 plus 1% of the old reading. That gives us 0.065 at x = 5. The drop was 0.11, so it’s worth a look. Three of the eleven readings cross the limit. Click **Largest excess** to see the biggest miss, then **First failure** to find where the readings started to drift.

![Comparison of two tables with 3 of 11 readings outside tolerance. The selected point at x = 5 fell by 0.11.](docs/images/comparison-v03.png)

## Give a teammate the same checks

A colleague should be able to rerun your work on their own machine. Open **Project** in the 0.3 preview and click **Try a sample project**. Calibration passes, but three readings differ by more than the comparison allows. The combined result is **Review**.

Choose **Edit comparison**, set **Absolute limit** to `0.11`, and click **Run comparison**. Back in **Project**, click **Run both checks**, then **Save project**. Both checks now pass. The measurements haven’t changed. The rule for accepting them has. In real work, choose the limit from the measurement requirements before seeing the outcome.

Open the saved JSON offline, or run it from the extracted native package.

```sh
python3 fieldbook.py run project.fieldbook.json
```

The [sample project](examples/starter.fieldbook.json) contains a title, calibration points, a zero-based interior index, an error limit, two comparison tables and their tolerances. Decimal inputs are strings. The two checks can use different datasets. They do not automatically feed one another. Both are recalculated. The project contains no code, file paths or saved verdicts.

A `fieldbook.project-result/1` report includes both results. Exit 0 means both pass. Exit 1 means at least one needs review. Exit 2 means invalid input or execution failure, without a partial verdict. A report cannot be reopened as a project. Keep the input file too. Projects are limited to 32 KiB and the component limits below. Use only data you are willing to share.

See [the roadmap](ROADMAP.md) for the broader project, including model authoring, scientific workflows, teaching, platform support and the questions we still need to test.

## Bring your own measurements

Use **Open CSV** or paste a table on each side. Start with the same x values in the same order. Pick limits that make sense in your units and click **Run comparison**. Diamonds mark the readings outside your limits. The connecting line is a visual guide. Only the measured points are checked.

- **Save baseline** keeps the reference table and limits in a JSON file. Next week, open that file and drop in the new readings.
- **Export check .esk** writes a short [Eshkol](https://github.com/tsotchke/eshkol) program with both tables. Run it with `eshkol-run -r comparison.esk`. It prints JSON and exits 1 when a reading crosses the limit.
- **Result JSON** gives you the findings without needing to rerun the calculation.

The baseline is data. The `.esk` file is executable code. Inspect programs before running them and check what measurements they contain before sharing them.

## One more measurement

Suppose you know the first and last readings of a calibration curve. You can afford one more. Where would you measure?

Open **Experiment** and choose a point on the graph. **Reveal the reading** fits a curve and tests the prediction against the 17 points you left out. Click **Try a different point**, then **Use Eshkol’s suggestion**. You can beat it. Eshkol picks the point most sensitive to a change in curvature, which needn’t be the one with the smallest error on this dataset.

Everything you see comes from two programs, [calibration](src/model.esk) and [comparison](src/compare.esk). The offline page runs them in Eshkol’s WebAssembly VM. The native packages compile the same source ahead of time.

## Run the native package

For scripting and CI, use a [native package from the downloads branch](https://github.com/tsotchke/eshkol-fieldbook/tree/downloads). It gives you Python command-line tools and the same local interface, backed by two compiled Eshkol programs. Most people can start with the [browser ZIP](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/Fieldbook-browser.zip) and run it offline.

The [build checks](https://github.com/tsotchke/eshkol-fieldbook/actions/workflows/checks.yml) target x64 and ARM64 on macOS, Linux and Windows. Each passing job uploads its tested package. Use the downloads branch for checked builds and select the archive that matches your processor. The Mac app is a separate ZIP. A target listed in CI may still be under development. Check the job result before relying on a build.

On macOS, the app uses WebKit and runs the compiled engines directly. Local builds are ad-hoc signed and have no Apple notarization. On all three systems you can run the native package with Python 3.10 or newer and view it in your browser. From the `native` directory run

```sh
python3 fieldbook.py serve
```

On Windows use `python` in place of `python3`. Stop the local server with Ctrl+C. To see local request methods and HTTP status codes without logging the launch URL or table contents, use `serve --diagnostics`. For a script or a CI job, try these commands instead. The first saves a baseline and deliberately exits 1. The second checks the original table and passes. The last reproduces the change.

```sh
python3 fieldbook.py compare examples/baseline.csv examples/revision.csv --atol 0.02 --rtol 0.01 --save-check baseline.fieldbook.json
python3 fieldbook.py replay baseline.fieldbook.json examples/baseline.csv
python3 fieldbook.py replay baseline.fieldbook.json examples/revision.csv
python3 fieldbook.py check examples/pontius.csv --index 9 --max-mae 0.0002
```

## File formats and results

<details>
<summary>Comparing tables and setting limits</summary>

Use 2–60 headerless decimal x,y rows per table. Same strictly increasing x grid. Up to nine whole digits and six fractional digits. No exponent notation. Each input is limited to 8192 bytes. Use consistent units. Flat and zero-valued series are valid.

```text
absolute change = |candidate − baseline|
allowed change  = atol + rtol × |baseline|
pass            = absolute change ≤ allowed change at every row
```

Absolute limits must be nonnegative. Relative fractions run from 0 to 1. Both default to zero for CLI comparisons. At a zero baseline, only the absolute limit contributes. Eshkol compares signed millionths using integer arithmetic. The limit in millionths is rounded down because changes themselves are integral millionths. The kernel splits multiplication to keep the full supported range within exact bounds. Input with more precision is rejected, never rounded for admission.

- `fieldbook.baseline/1` stores decimal strings for `atol`, `rtol` and the x,y pairs in `reference`. The schema, these fields and their types are required. Extra fields are rejected. It includes no executable code or file paths.
- `fieldbook.compare/1` uses integer units with `scale = 1000000`. Divide x, y, limits and changes by that scale. The fields `outside`, `first`, and `worst` are an unscaled count and zero-based row indices. A pass sets both indices to −1. Largest excess means |change| minus allowance. The earliest tie wins.
- Each row is `[x, baseline, candidate, signed_change, allowance]`. The process exits 0 on pass, 1 on review and 2 for invalid CLI input or a failed comparison. Command syntax errors write usage to stderr. Require exit 0 **and** an explicit pass in automation.
- The check assesses changes against the supplied limits. A passing result cannot establish that the baseline is correct. Do not run exported programs from untrusted sources.

</details>

<details>
<summary>Calibration inputs and interpreting the result</summary>

Use 5–60 lines of plain decimal `x,y` pairs, up to nine digits on either side of the decimal point and at most 6,000 bytes. No column names, exponents, thousands separators or quoted fields. The x values must increase strictly. The endpoint y values must differ. Use consistent units. The limit is an absolute error in the y unit. Equality with the limit passes.

The default input is [examples/pontius.csv](examples/pontius.csv), the paired means of 40 [NIST StRD Pontius load-cell observations](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Pontius.dat). Fieldbook's experiment is separate from the [NIST reference quadratic fit](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/v-Pontius.shtml).

With *t* scaled from zero to one along x, the model is

```text
y = first_y + (last_y - first_y) × (t + bend × t × (1 - t))
```

The [Eshkol kernel](src/model.esk) uses automatic differentiation to compare absolute sensitivity to bend. The recommendation uses only the input coordinates and the two endpoint responses. It favors the earlier input on a numerical tie. This criterion assumes fixed endpoints, equal costs and equal measurement noise. It aims to reduce noise in one parameter estimate.

This is a retrospective exercise. Fieldbook can inspect every possible outcome locally. Each fit excludes the two anchors and its chosen point when scoring. The held-out sets therefore vary. Nine other choices score better on the default dataset, even though the suggested choice improves over its straight-line baseline by 96.2%. No guarantee of the lowest observed error or generalization follows. Near-degenerate grids or extreme offsets can be poorly conditioned in floating point. The product makes no claim of engineering certification.

The `fieldbook/1` JSON object includes status, selected index, recommended index, holdout count, x value, sensitivity, inferred bend, baseline and fitted mean absolute errors, and optional limit. The `--all` option adds all interior choices in input order as `[load, sensitivity, bend, linear_mae, fitted_mae]`.

| CLI exit | Status | Meaning |
|---|---|---|
| 0 | measured | No tolerance supplied. Do not use this as an enforced check. |
| 0 | pass | Error at or below the threshold. |
| 1 | review | Error above the threshold. |
| 2 | invalid | Bad table, unsuitable index or failed engine. Invalid command syntax prints usage to stderr. |

When automating, require both a successful process and `status == "pass"`. A missing result or a process that cannot execute is a failed check. See [the workflow](.github/workflows/checks.yml).

</details>

## Build from source

You'll need Python 3.10+, an installed Eshkol compiler (locally tested with 1.4.0-connection) and the [Eshkol repository](https://github.com/tsotchke/eshkol) with Git object `44441fc123d1ad4249f29c615405ec7862439f01` for the pinned browser assets. A native-only build needs no browser assets. Use the same compiler and standard library installation together.

```sh
python3 build.py --out build --eshkol ../eshkol
python3 build.py --out web-build --web-only --eshkol ../eshkol
python3 build.py --out native-build --native-only
```

On macOS with Swift and the command-line developer tools, build all three local targets and run the noninteractive app test with

```sh
python3 build.py --out build --eshkol ../eshkol --mac --self-test
```

On Linux, use a glibc distribution with OpenSSL 3 and libstdc++. The portable packages target Ubuntu 22.04 or newer and Debian 12 or newer. AlmaLinux 9 lacks required runtime symbols. The Linux Lite compiler needs BLAS and LLVM 21, including its shared library. On Windows, use the MSVC toolchain matching the Eshkol Lite release and point `LLVM_HOME` to a complete LLVM 21 SDK that includes the compiler-rt builtins for your processor. The [workflow](.github/workflows/checks.yml) lists the packages and toolchain paths used by CI.

Use a dedicated output directory for each build. Wait for packaging to finish before testing. The macOS app is locally ad-hoc signed. It has no Developer ID signature or notarization. Linux and Windows use the compiled engine and local browser launcher. The CI configuration targets them, but local Apple Silicon tests alone do not qualify them. There is no Linux or Windows native window shell in this preview.

The native comparison executable combines [the comparison reader](src/compare-input.esk) and [the integer comparison kernel](src/compare.esk). The calibration executable combines [input handling](src/input.esk) and [the shared kernel](src/model.esk). The browser builds the same kernel with validated numeric literals. Both use [one interface](ui/index.html) and [one controller](ui/app.js.in). To change the model, edit the shared source, rebuild and check both execution routes.

## Host Fieldbook on a website

The [Pages workflow](.github/workflows/pages.yml) builds the same single file as the offline version. To serve it under a path such as `/fieldbook/`, copy `Fieldbook.html` to that directory as `index.html`. The file includes the Eshkol VM, its module pack and the two Eshkol programs. No API server or site-wide configuration is needed on a standard static host.

With Playwright and Chromium installed, use these commands from the repository root. The second test checks the public copy against the local build. Both tests disconnect after one request, exercise the interface at two widths and check the Eshkol code sent to the VM.

```sh
python3 build.py --web-only --out build
FIELDBOOK_CHROMIUM=1 python3 tests/hosted.py build --prefix /fieldbook/
FIELDBOOK_CHROMIUM=1 python3 tests/hosted.py build --url https://tsotchke.github.io/eshkol-fieldbook/
```

## Test

Run the commands in order. The CLI tests need only Python and a completed native build. The browser tests require Playwright with Chrome installed. The tests write their results to the build directory. Set `FIELDBOOK_CHROMIUM=1` to use Playwright's bundled Chromium instead of Chrome.

```sh
python3 tests/acceptance.py --out build --phase cli
python3 tests/comparison.py build
python3 tests/projects.py build
python3 tests/browser.py build
python3 tests/roundtrip.py build
python3 tests/acceptance.py --out build --phase exports
```

To include a standalone VM in export replay, pass both `--vm PATH_TO_STANDALONE` and `--lib PATH_TO_MATCHING_LIB` to the last command. The tests compare native results with an independent formula, validate malformed inputs, exercise exports, run an actual browser download and replay both passing and review-required checks. Reported button and viewport coverage is distinct from physical device testing.

## License

[MIT](LICENSE). The example uses public measurements from the [NIST Pontius dataset](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/i-Pontius.shtml).
