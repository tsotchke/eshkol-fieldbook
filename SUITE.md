# Eshkol experiments and tools

[Gradient check](TENSORS.md) accepts named, batch-first arrays with one error budget per tensor. [Run the browser example](https://fieldbook.eshkol.ai/tools/gradients) or [download the kit](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/gradients-1/Gradient-check.zip).

[**Write two models**](https://fieldbook.eshkol.ai/tools/workshop) · [**Choose two links**](https://fieldbook.eshkol.ai/tools/stock) · [**Browse lessons**](https://fieldbook.eshkol.ai/tools/library/) · [**Install the SDK**](WORKSHOP.md#run-the-sdk-and-agent) · [**San Francisco trial**](studies/san-francisco-20261228/README.md)

[Open the browser tools](https://fieldbook.eshkol.ai/tools/) · [Download all four offline](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/instrument-log-1/Eshkol-offline.zip) · [Verify the browser ZIP](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/previews/instrument-log-1/SHA256SUMS) · [Download the water level study](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Battery-study.zip)

[Review and Coast](LAB.md) have their own [offline kit](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/review-coast-1/Review-Coast.zip). It includes the editable comparison policy, sample neural network tables, a pull request workflow and the coasting model source.

## Native previews

The browser update uses the same plan and CSV files as the 7b0106a native previews.

Choose your operating system and processor. Extract the archive, then follow the [native instructions](#native-use) with Python 3.10 or later. The Mac previews use ad hoc signatures and have no Apple notarization.

| System | x64 | ARM64 |
| --- | --- | --- |
| macOS | [Intel Mac](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Eshkol-macos-x64.tar.gz) | [Apple silicon](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Eshkol-macos-arm64.tar.gz) |
| Windows | [Intel or AMD](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Eshkol-windows-x64.zip) | [Windows on Arm](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Eshkol-windows-arm64.zip) |
| Linux | [Intel or AMD](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Eshkol-linux-x64.tar.gz) | [AArch64](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/7b0106a/Eshkol-linux-arm64.tar.gz) |

[SHA-256 checksums](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/previews/7b0106a/SHA256SUMS) · [Source for these builds](https://github.com/tsotchke/eshkol-fieldbook/tree/7b0106a491b468d61ba66ff7ec2d904589504d19) · [Platform checks](https://github.com/tsotchke/eshkol-fieldbook/actions/runs/52224863462)

## Offline use

Open **index.html** in the offline package. Keep the four HTML files beside it. You can also take any one of the four pages with you. Each includes the Eshkol WebAssembly VM and its own model source. The examples for Motion, Linkage and Forecast are synthetic.

## Try a handoff

1. Open **Forecast**. The cart has reached 0, 1, 4 and 9 metres at successive seconds. At 4 seconds the models predict 11 and 16 metres. Waiting another second would separate them further, but the example makes that observation ten times as expensive.
2. Choose **Save offline lesson** before making another observation. Give that file to a colleague. They can open it offline, enter the new reading and inspect both errors. For a deliberate counterexample enter 20 at 4 seconds. Neither prediction meets the stated limit.
3. Choose **Plan the next reading**. Enter two later times and their costs, one pair per line. The next fit includes the actual reading. The previous round keeps its original inputs.
4. Save the project and try it with the native runner. The JSON contains data. Opening it recalculates each prediction. Keep dated copies to document timing. The format alone cannot prove when someone made a prediction.

Forecast ranks the gap beyond both error allowances per unit of cost. When none of the offered times can separate the predictions it says so. Motion and Forecast share the same Eshkol fit. Motion measures error on a reserved part of a trace. Forecast looks forward and has no access to future observations while fitting.

## Compare real runs

In **Fieldbook**, select **Compare revisions**, then **Compare repeated measurements from CSV files**. Choose the two files from the benchmarks folder or use **Use recorded checkpoint runs**. Compare `write_us` and `parse_us` grouped by `elements`. Set the absolute limit to 0 and the relative fraction to 0.05.

The [two public timing runs](https://github.com/tsotchke/eshkol/blob/20929e3f97a8fe35f3bee387a00b7a52fffa5020/docs/development/ESKM_HANDOFF.md#measured-native-checkpoint-baseline) measured the same implementation. Each group contains 15 readings. At 4 KiB the median write time moved from 87.657 to 94.800 µs. The illustrative 5% rule flags it. Repeat the test under controlled conditions before drawing conclusions about performance.

The browser and native caller can read a simple headered CSV with matching columns, including exported spreadsheet data. Group counts must match. A separate column named `iteration` identifies individual trials. Files may contain up to 20,000 rows and 2 MiB. Each comparison accepts 2–60 distinct groups. The tools reject medians that need more than six fractional places. A saved baseline stores the reduced table and limits. Keep the raw data and the grouping choices with it.

## Why did the verdict change?

Open **Compare revisions**, expand **Review history**, then choose **Try a rule change**. Look at the second revision. The pump still reads 7.89 L/min at 1,000 rpm. The measurements haven’t changed. The rule for accepting them has. The laboratory permits a difference of 0.05 L/min. The service limit permits 0.12. That changes the verdict even though the pump produced the same reading.

The next run shows a different failure. The service limit stays fixed, but the measured flow falls to 7.86 L/min. Select a revision to check its readings under the previous limits and the previous readings under its limits. Both checks use the original baseline. If both inputs and limits change, inspect both results before assigning a cause.

With your own tables, run a comparison first. Name the study and baseline, give both columns units, and record the run with a date and a reason. Save the history as JSON. Every revision must use the original units and x grid. A history holds up to 24 named revisions in 128 KiB. Open it on another machine to recompute the checks. **Results JSON** is a report. **Save history** gives you the file you can reopen.

In the native package run `python3 review.py examples/flow.review.json`. An exit code of 1 means the last run needs review. The earlier results remain in the report. Exit 0 means the last run passes, and 2 indicates an invalid history or an engine error.

## Repeat an instrument sweep

Use a fresh journal and add `--repeat` to every `stream_check.py` command, including `--status`. Each new group must repeat the baseline’s x values in order. A batch can end midway through a sweep and the next batch can continue it. The report counts completed sweeps, reviews and remaining partial work. An empty or partial run returns 3. When all sweeps are complete, any review produces 1. Normal single-sweep journals stay separate.

One journal accepts up to 60,000 readings, 20,000 complete sweeps or 8 MiB, whichever comes first. Individual input files are limited to 2 MiB. The tool revalidates the journal on every invocation. Costs grow with the number of distinct cycles. This is a bounded batch tool.

## Did the arm reach the mark?

A target can lie inside the reach band and still be missed by the mechanism. Open **Linkage**, calculate a path and expand **Check measured positions against this path**. Download the blank CSV and keep the target columns in order. Measure each endpoint in the same coordinate frame and fill in the last two columns. All four columns are in millimetres.

Use the maximum radial measurement error that your calibration supports. If the measured miss is 1 mm and the instrument could be off by 0.1 mm, the actual miss could lie anywhere from 0.9 to 1.1 mm. A 1 mm limit cuts through that interval. The right answer is **inconclusive**. A second, more precise measurement can settle it.

The upper end of the interval must be at or below the limit to pass. A lower end above the limit calls for review. The calculation treats differences within 0.000000001 mm of the boundary as numerical equality. The bound covers measurement of the endpoint. It does not account for calibration drift or misalignment between coordinate frames.

```sh
python3 measured.py examples/measured.csv --limit 1 --uncertainty 0.1
```

The example is synthetic. One row needs review and one more is inconclusive. The CLI returns 1 when at least one row is outside, 3 when there is uncertainty but no definite miss, 0 when all pass, and 2 on invalid input.

## Import an instrument log

[Open the importer](https://fieldbook.eshkol.ai/tools/forecast#instrument) · [Download the Python converter](https://raw.githubusercontent.com/tsotchke/eshkol-fieldbook/motion-linkage/tools/instrument.py)

A sensor recorded position in millimetres and time in milliseconds. You want to know how far off a prediction would have been five readings later. Choose **Try harbor data** to practice with recorded water levels in those units, or **Open recording** to start with your own file.

1. Pick the clock and position columns. Check both units. Row 1 is the first reading after the header.
2. Choose a run of up to 60 readings. The clock starts at zero on the first selected row. The graph shows which readings will be held out in orange.
3. Enter **5** in **Rows to hold out**. You need at least nine readings for this example. Choose **Test the last readings**. Each prediction uses the same earlier rows. The date on this retrospective test is when you ran it.
4. Save the **data ZIP**. Your colleague can open it in Forecast with **Open project, plan or ZIP**. Eshkol reruns the predictions and checks the four files. For a second calculation with Motion, use the [native checker](#check-someone-elses-files).

To measure something new, choose **Use as history** instead. All selected readings become the starting data. Choose later times in seconds from the same zero point. Give someone a copy of the plan before you collect the new readings.

**Save settings** remembers the column names, units, row range, held-out count and error limit. On another recording, choose **Open recording**, then **Load settings**. Check the preview before running the test.

### What the importer accepts

Use UTF-8 text with a header and comma, semicolon or tab separators. Each record needs one line and the same number of fields. Quoted headers and doubled quotes are supported. Use plain numbers with a decimal point when needed. The clock must be numeric. The limits are 8 MiB, 50,000 data rows and 64 columns per file.

The importer subtracts the first clock value before rounding elapsed seconds and metres to six decimal places. Halfway values round to the nearest even digit. A nanosecond clock can produce two readings in the same microsecond. The importer flags the row if times coincide or go backwards. No rows are silently dropped.

### Repeat the conversion from a terminal

Save the browser settings and run the converter with Python 3.10 or later. The script writes a two-column CSV and sends the clock origin and rounding counts to standard error. Choose a new output name each time.

~~~sh
python3 instrument.py recording.csv --settings instrument-settings.json > motion-input.csv
~~~

For a file with columns named **clock_ms** and **height_mm**, you can also specify the units and range directly.

~~~sh
python3 instrument.py recording.csv --time clock_ms --time-unit ms --position height_mm --position-unit mm --start 1 --count 14 > motion-input.csv
~~~

Open **motion-input.csv** in Motion, or use the [native suite](#native-previews). Select the same number of held-out readings to compare errors.

## Test a forecast before the readings arrive

[Open Forecast](https://fieldbook.eshkol.ai/tools/forecast#batch) or open **forecast.html** from the latest browser preview. Choose **Try the harbor readings** to check two water levels we predicted before the station reported them. [See the dated plan and measurements](https://github.com/tsotchke/eshkol-fieldbook/tree/9e289ca7cd62fe9c18a479d5d7819aa241691fec/studies/battery-20261228).

### Run your own check

1. Choose **New experiment**. Enter a question, then paste 4–60 time and position pairs or choose **Import measurements CSV**. The CSV needs the header `time_s,position_m` and strictly increasing times. Both units matter. Convert milliseconds to seconds and millimetres to metres first.
2. List the times you want to check and the cost of each reading. For equal costs, use 1 in the second column. Set your error limit in metres and choose **Make predictions**.
3. Under **Check every prediction**, choose **Save plan** and **Blank CSV**. Give someone the plan before measuring. They can check it later with **Open project or plan**.
4. Fill in every planned position. Choose **Open filled CSV** and **Score all readings**. Each prediction uses the same starting measurements. If you change a reading, score the sheet again.
5. Choose **Save offline replay**. Try opening the file without a connection. It includes your full data and reruns the Eshkol calculations. To exchange only data, share the plan and the filled CSV instead.

For a second check, open **Full trace CSV** in [Motion](https://fieldbook.eshkol.ai/tools/motion) and hold out the number of new readings. Motion accepts up to 60 rows in total. Compare its two mean absolute errors with the linear and quadratic errors in Forecast. The programs share the same Eshkol fitting code.

### Check someone else’s files

Someone hands you a sheet and says the average error was 1.30 cm. Did they use the right readings, in the right order? Reversing the rows can leave the average unchanged.

[Download the four harbor files](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/forecast-sheet-1/harbor-data.zip) · [Check the ZIP](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/previews/forecast-sheet-1/harbor-data.sha256) · [Download the checker](https://raw.githubusercontent.com/tsotchke/eshkol-fieldbook/motion-linkage/tools/verify_handoff.py)

Extract the four files into a folder called **harbor-data**. Use your own [native installation](#native-previews) and Python 3.10 or later. Keep the checker and the installed programs outside the folder you received.

~~~sh
python3 verify_handoff.py /path/to/native harbor-data
~~~

You should see **reproduced**, with 12 training rows and 2 scored rows. The checker reruns Forecast, compares each score, then runs Motion on the full trace with the final two rows held out. Both use the same fitting code. Reproduction says nothing about who recorded the data, when the plan was published or how well the models predict the next tide.

For your own experiment, choose **Save data ZIP** after scoring. Extract it into a new folder before running the checker. It contains **plan.json**, **observations.csv**, **trace.csv** and **scores.json**. The receiver accepts up to 60 rows including held-out readings.

Exit 0 means the calculations agree. Exit 1 means the files or calculated results disagree. Exit 2 means the checker couldn’t complete the comparison. A large prediction error can still reproduce.

### Use the same files from a terminal

Save a Forecast project whose final round is still awaiting a measurement. From the native suite, run the first command before collecting any of the readings and the second after all of them have arrived.

```sh
python3 prospective.py freeze examples/cart.json plan.json
python3 prospective.py score plan.json observations.csv
```

The CSV header is `time_s,position_m`. Include each offered time once, in order. The scorer uses the same fit at every horizon. It compares the two fitted models with a third prediction that repeats the last observation. The local timestamp alone cannot establish priority. Give a dated copy to someone else, or publish the plan somewhere with independent timestamps, before looking at the results.

## Native use

From the extracted native package, use Python 3.10 or later. On Windows use `python` if needed.

```sh
python3 series.py benchmarks/run1.csv benchmarks/run2.csv --x elements --y write_us --y parse_us --rtol 0.05
python3 runner.py motion examples/motion.csv --holdout 2
python3 runner.py linkage examples/linkage.csv --a 100 --b 71 --tolerance 1
python3 forecast.py examples/cart.json
```

The series command checks every requested metric and returns 1 if any metric needs review. It returns 0 for a pass and 2 for invalid input. The other three commands return 0 for successful calculations. Check the report for the scientific result. Linkage checks target points with free rotation and independent length errors, assuming recalibration. It does not cover collisions, loads or trajectories between points.

For an interrupted measurement run, use a baseline saved from Fieldbook. Each batch must continue its exact x sequence, with no header. Use one journal per experiment.

```sh
python3 stream_check.py baseline.fieldbook.json first.csv --journal run.jsonl
python3 stream_check.py baseline.fieldbook.json --status --journal run.jsonl
python3 stream_check.py baseline.fieldbook.json next.csv --journal run.jsonl
```

Exit 3 means more readings are needed. The final batch runs the Eshkol comparison. Incomplete final lines or inconsistent records prevent further appends. Copy the journal before diagnosing a damaged file. Local checksums help detect accidental changes. They do not establish authorship.

For a local agent, start `python3 agent_server.py` as a stdio process in an MCP client. It exposes `forecast` for a data-only project, `measured` for endpoint readings, `motion` with numeric time and position pairs and an optional holdout, and `linkage` with numeric coordinate pairs, two lengths and an optional tolerance. The functions use the same native executables as the Python caller. The server accepts numeric arrays or an experiment document. It does not take file paths or shell commands.

## Build from source

From the root of this branch with Eshkol installed and a checkout of the Eshkol language repository containing the pinned VM revision, run

```sh
python3 build.py --out build --eshkol ../eshkol
python3 tools/build.py --out tools-build --eshkol ../eshkol
python3 suite.py build tools-build suite-packages
```

The [gradient fixture](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/benchmarks/gradient.esk) compares two signs of the same weight. Squared losses agree at all four inputs while the gradients reverse. Run `python3 tests/gradient.py build/native build/gradient-test` to repeat the JIT and compiled checks. This exercises a small scalar model. Full model benchmarks and outside adoption still need independent evidence.

## Independent checks

The [OpenVINS EuRoC trajectory](https://github.com/rpng/open_vins/blob/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav/V2_02_medium.csv) provides a recorded one-axis motion test. Use that file as `V2_02_medium.csv`. The [dataset guide](https://docs.openvins.com/gs-datasets.html) explains the underlying measurements. The CSV itself is not redistributed in this package.

Run the following from the source tree. The trajectory benchmark uses only the native model and Python. The independent check needs NumPy. The separate network fixture needs CPU PyTorch.

```sh
python3 benchmarks/trajectory.py V2_02_medium.csv tools-build/native results/motion
python3 tests/trajectory_check.py V2_02_medium.csv results/motion
python3 tests/network.py build/native results/network
```

The motion check takes ten positions per one-second window, fits the first eight and scores the last two. Times are relative to the window start and rounded to microseconds. It uses the first observation on or after each 100 ms tick and rejects windows with delays over 15 ms. All 115 windows qualified. Mean absolute errors were 2.18 cm for constant acceleration, 5.68 cm for constant velocity and 6.99 cm for repeating the last position. The acceleration fit won 72 windows and lost 43. These are retrospective results from one axis of one flight.

The network check exports two outputs, a loss and an input gradient for each of four synthetic inputs at float32 and float64 precision. It compares six-decimal exports using an absolute tolerance of 0.000002 for this fixture. It also adds a deliberate 0.01 error to one gradient. This tests whether the comparison would flag a faulty derivative when the forward results still agree.
