# Which forecast missed the mark?

[Open the interactive flight study](https://fieldbook.eshkol.ai/tools/flight/) · [Download the offline study](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/ecf7b84/Motion-review.zip) · [Review your own data](https://fieldbook.eshkol.ai/tools/history/#compare)

Open the offline Fieldbook build that came with this study. Choose **Compare revisions**, then **Review history** and **Open history**. Load `windows-0000.fieldbook.json`. Switch between Last reading, Constant velocity and Constant acceleration. Each uses the same observations and the same error limit. Then open `windows-0060.fieldbook.json` for the remaining windows.

The reference is zero error. Each row is a one-second window of a flight. The reading is the mean absolute prediction error on that window’s last two samples, in metres, rounded to six decimals. Dates describe the review, not when the flight took place.

| Model | Windows over 5 cm, first 60 | Windows over 5 cm, last 55 | Total |
|---|---:|---:|---:|
| Repeat the last position | 34 | 28 | 62 |
| Constant velocity | 25 | 21 | 46 |
| Constant acceleration | 3 | 9 | 12 |

Five centimetres is an illustrative limit for the exercise. It is not an operational criterion. Constant acceleration had the lowest mean absolute error in 72 of 115 windows. It did not win the other 43. The histories let you review the errors window by window.

To test a different limit, select an existing model. Change **Absolute limit**, run the comparison and record the revision with a distinct name and a reason. Look at the two checks with the earlier data and the earlier limits. Save a new copy so you can compare it with the original.

## Reproduce the study

We used the x-coordinate of the [EuRoC MAV V2_02_medium reference trajectory maintained by OpenVINS](https://github.com/rpng/open_vins/blob/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav/V2_02_medium.csv). The [OpenVINS guide](https://docs.openvins.com/gs-datasets.html) describes the dataset. No raw flight track is included here. This is a retrospective test on one flight and one axis.

From the [source branch](https://github.com/tsotchke/eshkol-fieldbook/tree/motion-linkage), build the two native packages as described in [SUITE.md](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/SUITE.md). Save the linked CSV as `V2_02_medium.csv`. The second command uses NumPy. The last test needs Playwright and Chrome.

```sh
python3 benchmarks/trajectory.py V2_02_medium.csv tools-build/native results/motion
python3 tests/trajectory_check.py V2_02_medium.csv results/motion
python3 benchmarks/compare_windows.py results/motion/errors.csv build/native results/studies --limit-m 0.05 --review-date 2026-12-27
python3 tests/trajectory_review.py build/Fieldbook.html results/studies
```

The Eshkol motion kernel fits the first eight samples in each window. A separate least-squares fit checks every window. Each comparison is replayed using the Eshkol comparison engine. The saved histories contain only the inputs, limits and reasons. The companion reports include calculated results.


## Rebuild the interactive page

Use the Fieldbook.html from the linked study archive. The publisher verifies its digest before embedding the two input histories. Changing the limit calls the same Eshkol comparison program. The reports are test references and never supply the displayed verdicts.

```sh
python3 benchmarks/publish_flight.py Fieldbook.html results/studies flight.html
python3 tests/flight.py flight.html
```
