# Gradient check

[Open the browser app](https://fieldbook.eshkol.ai/tools/gradients) · [Native downloads](https://github.com/tsotchke/eshkol-fieldbook/releases/tag/gradient-check-v0.1.1) · [Download the offline kit](https://github.com/tsotchke/eshkol-fieldbook/releases/download/gradient-check-v0.1.1/Gradient-check.zip) · [Verify the download](https://github.com/tsotchke/eshkol-fieldbook/releases/download/gradient-check-v0.1.1/SHA256SUMS)

A calibration model gives exactly the same predictions and loss as yesterday. Should the change ship? One term has been disconnected from automatic differentiation. Every input gradient in this example has changed.

If you used version 0.1.0 with hand-written JSON or another exporter, run the comparison again with 0.1.1. The old readers could report equality for different large integers. The supplied Python exporter already rejected them.

## Try it in a browser

Open **Tensor.html** or use the [hosted app](https://fieldbook.eshkol.ai/tools/gradients). The calculation runs locally. No account or installation is needed.

1. Choose **Disconnected gradient**. Inspect **loss**, then **output_slope**. The derivative of the prediction is wrong at all five test loads. **Largest excess** takes you to the largest change beyond its allowance.
2. Choose **Eshkol vs PyTorch**. Eshkol differentiates the original fitted equation and its squared loss, then checks the result against the recorded PyTorch run. Expand **Inspect the Eshkol calibration model** to take the program with you.
3. Try **Float32 vs float64**. Choose **loss** and enable **Full precision**. Differences smaller than a millionth survive the export. Set the absolute allowance to zero and choose **Apply to tensor**. The other tensors retain their own limits. **Restore all limits** returns to the saved policy.

The example thresholds illustrate the controls. Decide what matters for your application before opening a candidate result. A sign change near zero may be harmless. A tiny difference in an otherwise quiet channel may matter.

## Check your own model

Use the same inputs in the same order for both runs. Give every input a stable case ID. The checker verifies the IDs, names, shapes and tensor roles. It cannot tell whether you accidentally changed the input values while reusing their IDs.

Keep **tensor_export.py** beside your test or import it from the extracted kit. It accepts nested Python lists, NumPy arrays and PyTorch tensors. The exporter makes a detached CPU copy of supplied values when needed. Compute the derivatives first. It never performs a backward pass for you.

~~~python
import torch
from tensor_export import write_run

def capture(path, label, model, inputs, targets, case_ids):
    # One independent output vector per example. Keep batch statistics fixed.
    model.eval()
    x = inputs.detach().clone().requires_grad_(True)
    prediction = model(x)
    assert prediction.shape == targets.shape and prediction.ndim == 2
    losses = (prediction - targets).square().mean(dim=1)
    (input_grad,) = torch.autograd.grad(losses.sum(), x)
    write_run(path, label, case_ids, loss=losses,
              outputs={"prediction": prediction},
              gradients={"loss_wrt_input": input_grad})
~~~

Call this once for the trusted run and again for the candidate, using different paths. Existing files are protected. For a model that mixes examples, the derivative of a summed loss includes cross-example terms. Export the particular Jacobian entries you intend to compare instead. Fix stochastic settings or use an appropriate statistical test before interpreting random differences.

In **Check your runs**, open the two snapshots. Leave the limits file blank and choose **Compare exactly** to flag every difference. If you already have a limits file, select it and choose **Compare with limits**. An invalid file stops the check.

Choose a tensor and edit its allowances. **Apply to tensor** reruns the comparison. **Discard edit** keeps the last applied limits. **Restore all limits** goes back to the starting policy. **Limits JSON** keeps names and tolerances only. **Offline report** contains both runs including case labels and measurements. Share it only with people who may see those values.

### Test the exporter on two channels

To try this before changing your training code, save both Python blocks in one file next to `tensor_export.py`. Run it with PyTorch installed. It writes **base.json** and **disconnected.json** in the current folder and refuses to overwrite either file.

~~~python
class TwoChannels(torch.nn.Module):
    def __init__(self, broken):
        super().__init__()
        self.broken = broken

    def forward(self, x):
        z = x[:, 0] + x[:, 1]
        if self.broken:
            z = z.detach()
        return torch.stack((z, x[:, 1] - x[:, 0]), dim=1)

x = torch.tensor([[1., 4.], [2., 3.], [7., -1.]], dtype=torch.float64)
for key in ["base", "disconnected"]:
    capture(key + ".json", key, TwoChannels(key != "base"), x,
            torch.zeros_like(x), ["train-a", "train-b", "train-c"])
~~~

Compare **base.json** with **disconnected.json** using **Compare exactly**. Both predictions agree for every case, as do the losses. All six entries in **loss_wrt_input** differ. For **train-a**, the prediction stays at [5, 3] while the gradient moves from [2, 8] to [−3, 3]. The sum still contributes to the prediction, but `detach()` cuts its contribution to the derivative.

## Run locally or in CI

The native downloads include the compiled Eshkol engine. Choose the [archive for your system and processor](https://github.com/tsotchke/eshkol-fieldbook/releases/tag/gradient-check-v0.1.1) and extract it into a new folder. You’ll need Python 3.10 or newer. On Windows use **python** and **.\tensor-check.exe**.

If you chose the portable kit, install [Eshkol 1.4.0](https://github.com/tsotchke/eshkol/releases/tag/v1.4.0-connection) and compile the engine once. Skip this step with a native download.

~~~sh
eshkol-run -o tensor-check tensor-check.esk
~~~

Run the first comparison from the extracted folder.

~~~sh
python3 tensor_check.py examples/reference.json examples/detached.json --policy examples/policy.json --engine ./tensor-check --html review.html
~~~

This case intentionally returns **1**. The report opens offline and reruns the calculation in Eshkol WebAssembly. Repeat with **examples/float32.json** and a fresh report filename to see a pass. Omit **--engine** to compile automatically in a new directory. Use **--work** to control where the generated source and binary are kept. Choose a trusted local compiler or binary.

To check the two-channel example without a limits file, use the exact mode. This example should return **1** and identify six changed gradients.

~~~sh
python3 tensor_check.py base.json disconnected.json --exact --engine ./tensor-check
~~~

Choose either **--exact** or **--policy**. For a repeatable CI check, commit the policy with the baseline. The CLI writes JSON to standard output. Exit **0** means every value was within its limit. Exit **1** requests review. Exit **2** means no comparison could be completed. Preserve reports on failed runs without publishing sensitive data.

## Check every change in GitHub Actions

Save two snapshots and the policy in your project, or generate the candidate during the job. The three paths below are examples. Set them to the files your job produces.

~~~yaml
name: Check model gradients
on: [push, pull_request]
permissions:
  contents: read
jobs:
  gradients:
    runs-on: ubuntu-22.04
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - uses: tsotchke/eshkol-fieldbook/actions/gradient-check@d3bd9d51d977bbaa245e15ecd410dbec23929e45
        with:
          reference: snapshots/reference.json
          candidate: snapshots/candidate.json
          policy: snapshots/limits.json
~~~

To flag every difference, replace the **policy** line with `exact: "true"`. Supplying both options or neither stops the check.

The action downloads [Gradient check 0.1.1](https://github.com/tsotchke/eshkol-fieldbook/releases/tag/gradient-check-v0.1.1) for the runner and verifies its SHA-256 digest before starting Eshkol. It supports Linux, macOS and Windows on x64 and ARM64. Use Python 3.10 or newer. The checker reads the two files on the runner and prints counts. It doesn’t upload a report or print the input values. Keep private snapshots out of public repositories and generate them on a runner you trust.

A pass lets the job continue. A change outside the policy or an invalid comparison fails the step. The **status** output distinguishes `pass`, `review` and `invalid`. **outside** counts the values beyond their limits and stays empty if the check couldn’t run. To find the exact case and tensor, use the same inputs with the browser or the command line.

[See the release tests on all six runners](https://github.com/tsotchke/eshkol-fieldbook/actions/runs/52382021848) · [Read the action source](actions/gradient-check/run.py)

## Understand the numbers

A value is outside if its absolute change is greater than **atol + rtol × |reference|**. Equality passes. At a zero reference only the absolute allowance contributes. The relative limit is a fraction between 0 and 1. Every named tensor needs its own pair of nonnegative limits. The largest excess is the largest absolute change minus its allowance among failing values.

A sign change needs opposite, nonzero signs. Lost to zero counts a nonzero reference that becomes zero. Neither diagnostic overrides your stated tolerance. The first index is the zero-based sample number. Subsequent indices follow row-major tensor order. **Visible block .esk** exports up to 64 consecutive values from the selected tensor before display filtering.

## File format and bounds

Each JSON run uses **eshkol.tensor-run/1** and supplies a label, ordered case IDs and a list of named tensors. Each tensor has a kind, dtype, shape and flat numeric values. The shape begins with the case count. **loss** has one scalar per case. At least one output and one gradient are required. Dtype changes are shown. A different order of named tensors is fine. Reordered samples, ragged arrays and changed dimensions stop the comparison.

Use 1–64 cases, 3–16 tensors, up to five dimensions, 4,096 elements total and at most 1 MiB per input. Use short printable ASCII names without leading or trailing spaces. The comparison uses binary64. Plain JSON integers must be between −9007199254740991 and 9007199254740991. Above that range two adjacent integers can round to the same value. Decimal and scientific notation describe floating-point measurements. Keep large record IDs in the case labels as strings. Nonzero values and tolerances must have magnitude between 1e-100 and 1e100. Nonfinite values are invalid. Select representative cases before exporting large tensors. This tool does not load checkpoints, infer unreported gradients or validate arbitrary model code.

## Reproduce the calibration example

The data are paired means of the 40 [NIST Pontius load-cell observations](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/i-Pontius.shtml). We normalized load by 3,000,000, fitted a quadratic by least squares using 15 rows, and evaluated every fourth load. Both slopes are derivatives with respect to the normalized input. The detached example uses the same numeric input for the quadratic term but drops its gradient on purpose. The float32 example casts the same fitted coefficients and inputs without fitting a second time.

The [generator](benchmarks/tensor_calibration.py), [Eshkol derivative program](benchmarks/tensor_derivatives.esk), [paired means](examples/pontius.csv) and [all example files](tools/examples/tensor) are available on this branch. Generation used PyTorch 2.8.0 on CPU. Rebuild from the root of a checkout of **motion-linkage**, with that dependency installed, into a fresh output directory.

~~~sh
python3 benchmarks/tensor_calibration.py recorded-runs
eshkol-run -r benchmarks/tensor_derivatives.esk
~~~

The fitted coefficients are fixed in the Eshkol program. It checks the forward calculation and differentiates the fitted equation independently. It does not refit the coefficients. A clean comparison on these five cases establishes agreement only for those cases.
