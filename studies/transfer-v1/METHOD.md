# Will a rule change help on other flights?

Freeze this design before retrieving the three V1 files. The earlier [V2 recording](../../benchmarks/FLIGHT.md) motivated the original choice of a quadratic curve. This is a retrospective transfer test on already recorded flights.

Both policies get exactly eight x positions per window. The original always fits a quadratic. The amendment uses six readings to predict the next two and chooses the line only when it has a lower mean absolute error. A tie keeps the quadratic. Both policies refit on all eight positions. Neither sees the final two positions until its predictions are fixed.

Use the three V1 files at the [OpenVINS revision](https://github.com/rpng/open_vins/tree/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav) pinned in [compare.py](compare.py). For each file sample 12 non-overlapping seconds evenly spaced from the first full second through the last, rounding down the window start. For each tenth of a second take the first reading at or after the tick. Report gaps over 15 ms as missing without choosing replacement windows. Convert to six decimal places before fitting.

The primary comparison is the unweighted average of window mean absolute errors on the final two positions. A smaller mean favours a policy. Report both means, counts over 5 cm, ties and wins in each direction for each file and overall. Keep the amendment even if it loses. This test covers three flights in a single collection and uses no new hardware measurements.
