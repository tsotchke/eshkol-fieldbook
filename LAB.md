# Eshkol Review and Coast

[Open Review](https://fieldbook.eshkol.ai/tools/review) · [Open Coast](https://fieldbook.eshkol.ai/tools/coast) · [Download both with examples](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/review-coast-1/Review-Coast.zip) · [Check the ZIP](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/previews/review-coast-1/SHA256SUMS)

## A passing loss can hide a broken gradient

Open **Review.html** and choose **Try a gradient defect**. The loss and both outputs match. At x = 0.25, the input gradient changed from 0.041699 to 0.051699. That single difference is deliberate. The other values came from the [CPU network example](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/benchmarks/network.py), rounded to six decimal places.

Select a channel to see the first difference outside the limit. The chart shows how far each change fell above or below its allowance. Use the table for exact values.

Try changing the first line of the rule.

~~~scheme
(define atol 10000)
(define rtol 0)
~~~

Choose **Run rule**. The change now passes because equality is allowed. Choose **Restore rule** to undo the experiment. In a real review, choose the error budget from the measurement or application before inspecting the results.

The editor accepts those two Eshkol definitions with unsigned decimal integers and line comments. It counts the absolute allowance in millionths of the unit and the relative allowance in parts per million of the baseline magnitude. For example, 20000 and 10000 allow 0.02 plus 1%. The relative term vanishes at zero. A saved policy can be reused with new files. **Selected check .esk** saves a standalone program with the current measurements.

**Offline report** saves a page that recomputes each decision and lets the recipient try a different rule. It contains the selected coordinates, medians and counts. Keep the raw files separately for an audit. Only open executable HTML or Eshkol files from a source you trust.

## Use your own measurements

Choose **Compare your CSVs**. Load two headered CSVs and name a coordinate column and up to 16 measurement columns. Use one report per error budget. The files must use the same units. The program does not convert or infer units.

Use plain decimal numbers with up to six fractional places, 2–60 distinct coordinates and identical coordinate sets. Both tables need the same headers. Each file can have up to 20,000 data rows and 2 MiB. Use simple unquoted fields. Repeated readings at the same coordinate are compared by median. Counts must match. If you include an **iteration** column, its IDs must match in each group. A missing coordinate or a median that needs extra precision stops the comparison.

## Run the check in a pull request

Extract the [native suite for your machine](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/SUITE.md#native-previews). From the Review and Coast folder, use Python 3.10 or later. On Windows you can substitute **python** for **python3**. Use a fresh output folder for every run.

~~~sh
python3 review_change.py examples/baseline.csv examples/defect.csv --native /path/to/native --x x --y loss --y output_0 --y output_1 --y gradient_0 --atol 0.000001 --out first
~~~

The example intentionally exits 1. Open **first/review.html**. The folder also holds **review.json**, **policy.esk** and one numbered program per channel in command-line order. The fourth program reproduces the gradient failure. If you have Eshkol installed, run it with the first command below. Then apply the same rule to a clean control with the second.

~~~sh
eshkol-run -r first/check-04.esk
python3 review_change.py examples/baseline.csv examples/control.csv --native /path/to/native --x x --y loss --y output_0 --y output_1 --y gradient_0 --rule first/policy.esk --out control
~~~

In CI, preserve the exit status and upload the HTML report even on failure. Exit 0 means all channels passed. Exit 1 requests review. Exit 2 means the comparison could not be completed. The baseline stays untouched.

### Keep the check in GitHub Actions

The kit includes **numerical-review.yml**. Extract the kit under **checks/** in your own repository. Copy the workflow into **.github/workflows/**. Put **examples/baseline.csv** in **runs/baseline.csv** and copy **examples/defect.csv** to **runs/candidate.csv**. The example uses the supplied **policy.esk**.

The first pull request should request review. The workflow keeps the report as an artifact even when the comparison fails. Replace the candidate with the control to see a pass. Adapt the paths, channel names and rule to your own application. Check that everyone who can read the artifacts may see the selected measurements.

## Check separate ML tables

For tensor shapes, dtype changes and separate error limits, use [Gradient check](https://github.com/tsotchke/eshkol-fieldbook/blob/motion-linkage/TENSORS.md). The CSV adapter below works with paired tables rounded to six decimal places.

Use **ml_review.py** if your model already writes loss, output and input-gradient tables. Each prefix refers to three files ending in **_loss.csv**, **_outputs.csv** and **_gradients.csv**. Each needs an **x** column with one row per sample, in the same order across all six tables. Use the actual derivatives exported by your model. The tool compares those measurements. It cannot infer derivatives from prediction samples.

~~~sh
python3 ml_review.py --native /path/to/native --before examples/reference --after examples/changed --atol 0.000001 --rtol 0 --out model-review
~~~

The intentional defect returns 1. Omit **--out** for JSON only. Check **offending_coordinates** in each group. A passing loss does not clear a failed gradient.

## Estimate a coasting rate

Open **Coast.html** and try **Coasting cart**, **Constant speed** and **Unexpected push**. The push happens in the last three rows. Watch the held-out errors change while the estimated rate stays fixed. These are synthetic experiments.

The model assumes one-dimensional motion with linear resistance and no driving force. It compares constant velocity against seven decays. Time starts at the first reading. Each positive candidate has position b + c(1 − exp(−kt)). Eshkol fits b and c by least squares on the training rows and ranks candidates by training mean absolute error. The seven values of k times the training duration are 0.125, 0.25, 0.5, 1, 2, 4 and 8. A flat trace or negligible improvement returns **abstain**. An edge estimate suggests that you should test a wider range. The held-out error is the test of prediction quality. The fitted rate does not establish the cause of the motion.

To use your own data, load a **time_s,position_m** CSV from Forecast or the [sensor importer](https://fieldbook.eshkol.ai/tools/forecast#instrument). Keep 5–60 increasing readings and reserve at least one for testing. For native use, install [Eshkol](https://github.com/tsotchke/eshkol), compile the supplied program once, then run the Python caller.

~~~sh
eshkol-run -o coast coast.esk
python3 coast.py trace.csv --holdout 3
~~~

On Windows use **coast.exe** as the compiler output. The browser page runs offline without a compiler. Neither workflow uploads your measurements.
