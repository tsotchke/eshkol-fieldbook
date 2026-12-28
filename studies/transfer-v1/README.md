# Does the revised prediction rule transfer?

[Download the offline comparison](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/transfer-v1/Flight-transfer.zip) · [Check the ZIP](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/previews/transfer-v1/SHA256SUMS) · [Read the method fixed before download](https://github.com/tsotchke/eshkol-fieldbook/commit/f806a946b7ce24cab767c41e4999bd11801ceffd) · [Inspect all 36 windows](results.json)

Every window has the same measurement budget. Both methods see eight positions and predict the next two. The original always fits a quadratic. The amended method tests both models inside its eight available readings and may use a straight line instead.

| Recording | Windows | Original MAE | Revised MAE | Improved | Worse | Tied |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V1_01_easy | 12 | 7.221 mm | 8.057 mm | 1 | 1 | 10 |
| V1_02_medium | 12 | 7.492 mm | 6.951 mm | 1 | 0 | 11 |
| V1_03_difficult | 12 | 34.478 mm | 29.653 mm | 4 | 1 | 7 |
| All | 36 | 16.397 mm | 14.887 mm | 6 | 2 | 28 |

All planned windows were present. Three windows exceeded 5 cm under each method. The largest improvement was about 57.1 mm in window 33. As an exploratory check, removing that one window reverses the direction of the average change. The amended method then has about 0.078 mm **more** mean absolute error. We kept all 36 windows in the primary result. We would keep the original as a baseline for a trial on another collection.

Open **review.html** from the ZIP. It compares the two rounded error columns in millimetres. The allowance starts at zero so you can see every change. A negative change means the revision improved prediction. A positive change means it got worse. The comparison reports what changed without deciding which method you should adopt.

## Reproduce the check

Download the three original [EuRoC reference trajectories maintained by OpenVINS](https://docs.openvins.com/gs-datasets.html) from the pinned revision. Keep their original filenames together in a directory called **data**.

- [V1_01_easy.csv](https://raw.githubusercontent.com/rpng/open_vins/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav/V1_01_easy.csv)
- [V1_02_medium.csv](https://raw.githubusercontent.com/rpng/open_vins/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav/V1_02_medium.csv)
- [V1_03_difficult.csv](https://raw.githubusercontent.com/rpng/open_vins/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav/V1_03_difficult.csv)

From this directory, use Python 3.10 or later and your [native suite](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/SUITE.md#native-previews). Choose a fresh output name.

~~~sh
python3 compare.py /path/to/native data > my-result.json
python3 verify.py data my-result.json
~~~

The first command checks each file against its pinned Git object and uses the Eshkol Motion kernel. The second recomputes the choices and held-out errors with exact rational arithmetic using a different fitting procedure. The analytic results in **results.json** retain full precision. The only channel used here is the reference x position. This was a retrospective exercise on a single collection.
