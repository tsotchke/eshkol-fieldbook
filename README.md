# Eshkol Fieldbook

**One More Measurement** is an offline calibration experiment. Start with a straight line through two endpoints. Choose one more reading to estimate a curve, then see how well it predicts the points you held back. Turn that result into an editable Eshkol regression check.

Local developer preview 0.1 · MIT · No accounts or uploads required.

## Try it

Open the standalone `Fieldbook.html` in a browser, or run `Fieldbook.app` from a local macOS build. The HTML includes its WebAssembly VM and standard library. The Mac app embeds a WebKit interface and calls an ahead-of-time compiled Eshkol executable directly. It runs without a local server or a separate Python installation.

1. Select **Use Eshkol’s suggestion** and **Reveal the reading**. The default experiment picks load 1,500,000. The fitted curve has a mean absolute error of about 0.00016781 on 17 unused points.
2. Enter **0.0002** as the maximum error. This passes. Tighten the limit to **0.0001** and the same result needs review.
3. Select **Export check .esk**. Save the file, inspect it, then run `eshkol-run -r experiment.esk`. A check prints JSON and returns 0 on pass or 1 on review. The plain **Export .esk** button saves the experiment without an error limit. The file contains the actual measurements. Treat it as code and consider the sensitivity of your data before sharing.
4. Choose **Try your data** to paste two columns or load a small local file. **Restore NIST example** resets your choice and the limit.

## Inputs and interpretation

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

### Automation contract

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

The generated native executable combines [input handling](src/input.esk) and [the shared kernel](src/model.esk). The browser builds the same kernel with validated numeric literals. Both use [one interface](ui/index.html) and [one controller](ui/app.js.in). To change the model, edit the shared source, rebuild and check both execution routes.

## Test

Run the commands in order. The CLI tests need only Python and a completed native build. The browser tests require Playwright with Chrome installed. Test artifacts are written inside the chosen build directory.

```sh
python3 tests/acceptance.py --out build --phase cli
python3 tests/browser.py build
python3 tests/roundtrip.py build
python3 tests/acceptance.py --out build --phase exports
```

To include a standalone VM in export replay, pass both `--vm PATH_TO_STANDALONE` and `--lib PATH_TO_MATCHING_LIB` to the last command. The tests compare native results with an independent formula, validate malformed inputs, exercise exports, run an actual browser download and replay both passing and review-required checks. Reported button and viewport coverage is distinct from physical device testing.
