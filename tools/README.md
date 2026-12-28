# Motion and Linkage

For prospective tests and shareable lessons, see [Forecast](../SUITE.md#try-a-handoff). Motion and Linkage are two offline tools for working with measurements. Both take CSV files, calculate locally in Eshkol and let you save the numbers and the Eshkol program that produced them. The starting datasets are synthetic.

## Motion

Open **motion.html** and try the [position trace](examples/motion.csv). Motion fits a straight line and a constant-acceleration curve to position in metres against time in seconds. It hides the last readings before fitting, then compares the mean absolute prediction errors. In the example the curve misses the last two readings by about 4.4 mm on average.

Paste 5–60 rows of time and position in increasing time order. Leave at least four readings for the fit. The initial position and velocity refer to the first timestamp. The reported acceleration is signed along the measured axis. The plot joins predicted points in time order. The displayed residual is the measurement minus the curved prediction.

This is a comparison on one chosen section of the trace. A small difference between the errors can easily depend on measurement noise or your choice of cutoff. The tool does not identify a physical cause.

## Linkage

Open **linkage.html** and try the [target path](examples/linkage.csv). The 100 mm and 70 mm links reach all seven targets at their nominal lengths. With 1 mm of tolerance on each link, one target falls outside the shared reach band. Change B to 71 mm and calculate again. The smallest margin is now about 0.76 mm.

Paste 1–60 coordinate pairs in millimetres or drag a point. The arm assumes free pivots at the origin and elbow. For nominal lengths A and B and independent errors of up to d, a point can be reached for every pair of actual lengths if its distance lies between |A − B| + 2d and A + B − 2d, inclusive. This assumes recalibration. An empty interval has no common reachable radius.

Only the listed points are tested. Check motion between them, joint limits, collisions, material and loads separately. The DXF exports nominal outlines for two 16 mm wide links with 5 mm pivot holes. For this export both centre distances must exceed 5 mm.

See the [measured path example and prospective scoring guide](../SUITE.md#did-the-arm-reach-the-mark) to compare actual endpoints or save a test before collecting observations.

## Build and run

Use Python 3.10 or newer. Native builds need [Eshkol](https://github.com/tsotchke/eshkol) on the executable search path. For the web build use an Eshkol Git checkout containing revision `44441fc123d1ad4249f29c615405ec7862439f01`. The builder reads the pinned VM and module pack from that commit.

Run these commands from this directory. Use `python` in place of `python3` on Windows if needed.

```sh
python3 build.py --out build --eshkol /path/to/eshkol
python3 build/native/runner.py motion examples/motion.csv --holdout 2
python3 build/native/runner.py linkage examples/linkage.csv --a 100 --b 71 --tolerance 1
```

Use `--native-only` or `--web-only` for a single target. Each HTML file is complete and works offline. CSV headers are optional. Keep the column order and names shown in the examples, use plain decimals with at most six digits on either side of the point and simple unquoted fields. The examples and model outputs use seconds, metres and millimetres as shown in the headers.

To call a native model from Python, put the built `native` folder on your Python path. Keep both executables beside `runner.py`.

```python
from runner import motion, linkage

fit = motion([(0, 0), (1, 1), (2, 4), (3, 9), (4, 16), (5, 25)], holdout=2)
print(fit["a_m_s2"])
arm = linkage([(160, 52), (80, -15)], a=100, b=71, tolerance=1)
print(arm["at_risk"])
```

The CLI returns JSON. Exit 0 means the calculation succeeded. A valid calculation can report unreachable targets. Check `misses` for nominal reach and `at_risk` for the count including tolerance risk. Invalid input or a failed engine returns 2.

## Check a build

The browser tests need Playwright and Chrome. Set `ESHKOL_CHROMIUM=1` to use Playwright's installed Chromium instead. Use separate writable directories for the results.

```sh
python3 tests/test_runner.py
python3 tests/native.py build
python3 tests/browser.py build build/ui-tests
python3 tests/exports.py build build/ui-tests
python3 tests/downloads.py build build/downloads
```

The [shared motion equations](src/trajectory.esk) and [arm geometry](src/linkage.esk) run in the browser VM and the native executables. The browser draws the plots, prepares files and exports the DXF. The Python caller handles data entry and process execution. See the [MIT license](../LICENSE).
