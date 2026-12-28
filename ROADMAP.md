# Where Fieldbook is going

A month after you fit a curve, a colleague gets another set of readings. They should be able to open your work, see what you measured and what you considered acceptable, and check whether the new result changes the decision. They shouldn't have to reconstruct your notebook session, install your editor or find you to ask which script you ran.

That handoff is the first test of Fieldbook. The longer-term goal is for another person to improve the method and leave the next person a better experiment.

[Try Fieldbook](README.md) · [Inspect a project](examples/starter.fieldbook.json) · [Check the builds](https://github.com/tsotchke/eshkol-fieldbook/actions/workflows/checks.yml)

## Development in parallel

Follow [the current suite](SUITE.md) to run the working previews. A check in one area does not finish another. The release criteria for the experiments, libraries, tools and adoption trials stay independent.

## Fieldbook file formats by version

**0.2 · The two checks.** Calibration fits a single curvature parameter and tests the prediction on unused measurements. Comparison checks two tables against an explicit tolerance. Both work offline. A saved baseline can be reused with a later table. Executable snapshots let you inspect the calculation in Eshkol.

**0.3 · One portable project.** Bundle both inputs, a calibration index and their error rules. Reopen the file on another machine. Recompute both verdicts, then change just one limit. Reject the entire file if a required input is malformed. Never load executable code from a project. This first format holds one calibration and one comparison. They can refer to different data.

**Next · Follow the change.** Keep a baseline and a sequence of candidate runs. Store input units, why a tolerance was selected, the toolchain version and the link to the preceding revision. Make it possible to turn a surprising point into a small regression test. A reviewer should be able to explain which change altered the verdict and reproduce the prior decision.

## Parallel work

The table lists the outcomes to test. Progress on a prototype still needs confirmation on unfamiliar inputs.

| Area | First useful deliverable | Evidence we need |
|---|---|---|
| Shared Eshkol libraries | Import the same fitting and comparison functions from a notebook and a standalone program. | A notebook and a separate command-line project import the same library and agree on both the passing and failing fixtures. |
| Authoring and interoperability | A documented Python caller, project diagnostics and structured CLI results. Then a small agent adapter using the same commands. | A user edits an Eshkol rule, runs it in a second environment and gets a useful failure on a bad input. |
| Models and instruments | Add a physically motivated alternative to the quadratic fit. Compare predictions and the effect of measurement noise. | A held-out example where the extra model helps and another where the data cannot identify a winner. |
| Revisable methods | Record a prediction before revealing a reading. Recheck old observations when a rule changes. | Replay the original inputs and expected verdicts from before and after an amendment. Record wrong predictions and abstentions separately on unfamiliar cases. |
| Motion and design | Fit motion from a short trace, then use the same model to adjust a simple linkage. Export dimensions to an existing design tool. | A physical or independently simulated trace tests the result away from the fitted points. |
| Teaching and publishing | One lesson that a teacher can adapt, run offline and hand to a student as a project. | Another teacher changes a parameter or rule and shares a working variation without maintainer help. |
| Adoption and support | Help three outside teams reproduce a past numerical change. Compare the effort with each team's normal tools. | Two return for a later revision. Two outside authors change Eshkol logic themselves. Count generated files separately. |
| Platform engineering | Maintain the native engines, local browser interface, Mac app, offline WebAssembly page and package verification. | Clean runs on macOS, Windows and Linux, each on x64 and ARM64, plus restored-package checks and independent hardware. Track unsupported targets publicly. |

## What a contribution should leave behind

A useful first contribution can be a ten-line table. Include the expected result and the smallest change that breaks it. Tell us which units matter, whether the values are synthetic, what a false alarm costs, and which environment you used. Only share data you can publish.

For a new model, include an example it cannot solve. For a new file format, show an old file still opens or fails with a precise explanation. For a new frontend, use the existing Eshkol calculations and show the decisions agree on another platform. For a performance claim, share a correct baseline and a command someone else can run.

## How we'll decide what ships

A feature has to work on unfamiliar input. A package has to work after extraction. A teaching example has to make sense to someone who didn't build it. A project earns a place in production when a second maintainer keeps running it and knows what a failure means.

If people keep the report but discard the source, improve the path to editing the first rule. If they write rules but cannot deploy them, prioritize the runtime and packaging. If their existing tool gets the same decision faster and more reliably, document that result before starting another product.
