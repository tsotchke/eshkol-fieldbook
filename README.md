# Eshkol Fieldbook

**Compare revisions** checks a new set of measurements against an approved table and tolerance rule. Inspect where the change crosses the limit, save a baseline for the next run or export a standalone Eshkol check for this pair. **One More Measurement** is a separate calibration experiment for exploring where to take the next reading.

Local developer preview 0.2 · MIT · No accounts or uploads required.

## Compare revisions

Open `Fieldbook.html` or `Fieldbook.app` and select **Compare revisions**. The example uses synthetic data with three out-of-tolerance readings. Click **First failure** to see the change at x = 2, then **Largest excess** to jump to x = 5. The shaded area is the allowed range for signed changes. The diamonds mark out-of-range observations. Only the observed points are checked. The connecting line is a visual guide.

1. Paste two tables or use **Open CSV** for each. Choose an absolute limit in the same unit as the readings, plus a relative fraction of the baseline magnitude. For example, `0.01` means 1%. Editing an input invalidates the previous result.
2. Choose **Run comparison**. Different coordinates, missing rows and repeated x values are rejected. No alignment, interpolation, unit conversion or derivative estimation is performed.
3. Choose **Save baseline** to keep the reference and both limits in a data-only JSON file. **Open baseline** restores them and clears the candidate, ready for a different table.
4. Choose **Export check .esk** for an executable snapshot with both input tables and limits. It prints JSON and exits 1 if any row exceeds tolerance. **Result JSON** exports the machine-readable findings. Each file includes measurement data.

From the packaged `native` directory, try these commands. The first command intentionally reports review and saves a new rule. It refuses to overwrite an existing file. The second compares the unchanged table with that rule and passes. The third reproduces the review on a later run.

```sh
python3 fieldbook.py compare examples/baseline.csv examples/revision.csv --atol 0.02 --rtol 0.01 --save-check baseline.fieldbook.json
python3 fieldbook.py replay baseline.fieldbook.json examples/baseline.csv
python3 fieldbook.py replay baseline.fieldbook.json examples/revision.csv
```

**Comparison contract** · 2–60 headerless decimal x,y rows per table. Same strictly increasing x grid. Up to nine whole digits and six fractional digits. No exponent notation. Each input is limited to 8192 bytes. Use consistent units. Flat and zero-valued series are valid.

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

## Try One More Measurement

Open the standalone `Fieldbook.html` in a browser, or run `Fieldbook.app` from a local macOS build. The HTML includes its WebAssembly VM and standard library. The Mac app embeds a WebKit interface and calls an ahead-of-time compiled Eshkol executable directly. It runs without a local server or a separate Python installation.

1. Select **Use Eshkol’s suggestion** and **Reveal the reading**. The default experiment picks load 1,500,000. The fitted curve has a mean absolute error of about 0.00016781 on 17 unused points.
2. Enter **0.0002** as the maximum error. This passes. Tighten the limit to **0.0001** and the same result needs review.
3. Select **Export check .esk**. Save the file, inspect it, then run `eshkol-run -r experiment.esk`. A check prints JSON and returns 0 on pass or 1 on review. The plain **Export .esk** button saves the experiment without an error limit. The file contains the actual measurements. Treat it as code and consider the sensitivity of your data before sharing.
4. Choose **Try your data** to paste two columns or load a small local file. **Restore NIST example** resets your choice and the limit.

## Calibration inputs and interpretation

Use 5–60 lines of plain decimal `x,y` pairs, up to nine digits on either side of the decimal point and at most 6,000 bytes. No column names, exponents, thousands separators or quoted fields. The x values must increase strictly. The endpoint y values must differ. Use consistent units. The limit is an absolute error in the y unit. Equality with the limit passes.

The default input is [examples/pontius.csv](examples/pontius.csv), the paired means of 40 [NIST StRD Pontius load-cell observations](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Pontius.dat). Fieldbook's experiment is separate from the [NIST reference quadratic fit](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/v-Pontius.shtml).

With *t* scaled from zero to one along x, the model is

```text
y = first_y + (last_y - first_y) × (t + bend × t × (1 - t))
```

The [Eshkol kernel](src/model.esk) uses automatic differentiation to compare absolute sensitivity to bend. The recommendation uses only the input coordinates and the two endpoint responses. It favors the earlier input on a numerical tie. This criterion assumes fixed endpoints, equal costs and equal measurement noise. It aims to reduce noise in one parameter estimate.

This is a retrospective exercise. Fieldbook can inspect every possible outcome locally. Each fit excludes the two anchors and its chosen point when scoring. The held-out sets therefore vary. Nine other choices score better on the default dataset, even though the suggested choice improves over its straight-line baseline by 96.2%. No guarantee of the lowest observed error or generalization follows. Near-degenerate grids or extreme offsets can be poorly conditioned in floating point. The product makes no claim of engineering certification.

## Run the native package

Use Python 3.10+ for the thin CLI and browser launcher. The packaged engine runs the numerical code. From the native package directory run

```sh
python3 fieldbook.py check examples/pontius.csv --index 9 --max-mae 0.0002
python3 fieldbook.py check examples/pontius.csv --index 9 --max-mae 0.0001
python3 fieldbook.py check examples/example.csv --index 2 --all
python3 fieldbook.py serve
```

The second example deliberately exits 1. The index is zero-based and must refer to an interior reading. In `serve` mode the UI uses a fresh loopback address and route. Use Ctrl+C in the launching terminal to stop it. The native transport accepts numerical data only. There is no endpoint for submitting Eshkol programs. The browser-only build never starts a listener.

### Calibration automation contract

The `fieldbook/1` JSON object includes status, selected index, recommended index, holdout count, x value, sensitivity, inferred bend, baseline and fitted mean absolute errors, and optional limit. The `--all` option adds all interior choices in input order as `[load, sensitivity, bend, linear_mae, fitted_mae]`.

| CLI exit | Status | Meaning |
|---|---|---|
| 0 | measured | No tolerance supplied. Do not use this as an enforced check. |
| 0 | pass | Error at or below the threshold. |
| 1 | review | Error above the threshold. |
| 2 | invalid | Bad table, unsuitable index or failed engine. Invalid command syntax prints usage to stderr. |

When automating, require both a successful process and `status == "pass"`. A missing result or a process that cannot execute is a failed check. See [the workflow](.github/workflows/checks.yml).

## Build from source

Use Python 3.10+, an installed Eshkol compiler (locally tested with 1.4.0-connection) and the [Eshkol repository](https://github.com/tsotchke/eshkol) with Git object `44441fc123d1ad4249f29c615405ec7862439f01` for the pinned browser assets. A native-only build needs no browser assets. Use the same compiler and standard library installation together.

```sh
python3 build.py --out build --eshkol ../eshkol
python3 build.py --out web-build --web-only --eshkol ../eshkol
python3 build.py --out native-build --native-only
```

On macOS with Swift and the command-line developer tools, build all three local targets and run the noninteractive app test with

```sh
python3 build.py --out build --eshkol ../eshkol --mac --self-test
```

Use a dedicated output directory for each build. Wait for packaging to finish before testing. The macOS app is locally ad-hoc signed. It has no Developer ID signature or notarization. Linux and Windows use the compiled engine and local browser launcher. The CI configuration targets them, but local Apple Silicon tests alone do not qualify them. There is no Linux or Windows native window shell in this preview.

The native comparison executable combines [the comparison reader](src/compare-input.esk) and [the integer comparison kernel](src/compare.esk). The calibration executable combines [input handling](src/input.esk) and [the shared kernel](src/model.esk). The browser builds the same kernel with validated numeric literals. Both use [one interface](ui/index.html) and [one controller](ui/app.js.in). To change the model, edit the shared source, rebuild and check both execution routes.

## Test

Run the commands in order. The CLI tests need only Python and a completed native build. The browser tests require Playwright with Chrome installed. Test artifacts are written inside the chosen build directory.

```sh
python3 tests/acceptance.py --out build --phase cli
python3 tests/comparison.py build
python3 tests/browser.py build
python3 tests/roundtrip.py build
python3 tests/acceptance.py --out build --phase exports
```

To include a standalone VM in export replay, pass both `--vm PATH_TO_STANDALONE` and `--lib PATH_TO_MATCHING_LIB` to the last command. The tests compare native results with an independent formula, validate malformed inputs, exercise exports, run an actual browser download and replay both passing and review-required checks. Reported button and viewport coverage is distinct from physical device testing.
