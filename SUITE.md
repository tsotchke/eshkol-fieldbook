# Eshkol experiments and tools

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

For a local agent, start `python3 agent_server.py` as a stdio process in an MCP client. It exposes `motion` with numeric time and position pairs and an optional holdout, and `linkage` with numeric coordinate pairs, two lengths and an optional tolerance. The functions use the same native executables as the Python caller. The server takes numeric arrays, without file paths or shell commands.

## Build from source

From the root of this branch with Eshkol installed and a checkout of the Eshkol language repository containing the pinned VM revision, run

```sh
python3 build.py --out build --eshkol ../eshkol
python3 tools/build.py --out tools-build --eshkol ../eshkol
python3 suite.py build tools-build suite-packages
```

The [gradient fixture](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/benchmarks/gradient.esk) compares two signs of the same weight. Squared losses agree at all four inputs while the gradients reverse. Run `python3 tests/gradient.py build/native build/gradient-test` to repeat the JIT and compiled checks. This exercises a small scalar model. Full model benchmarks and outside adoption still need independent evidence.
