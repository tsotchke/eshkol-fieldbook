# Eshkol Workshop and Stock

[Open Workshop](https://fieldbook.eshkol.ai/tools/workshop) · [Open Stock](https://fieldbook.eshkol.ai/tools/stock) · [Browse the study library](https://fieldbook.eshkol.ai/tools/library/) · [Get the offline kit](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/workshop-1-1/Workshop-Stock.zip) · [Download the Python wheel](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/workshop-1-1/eshkol_workshop-0.1.1-py3-none-any.whl) · [Verify your downloads](https://github.com/tsotchke/eshkol-fieldbook/blob/downloads/previews/workshop-1-1/SHA256SUMS)

## Can a new rule predict the next reading?

Open [the cart](https://fieldbook.eshkol.ai/tools/workshop#cart). A straight line and a square both explain the first two marks. At two seconds one predicts two metres and the other predicts four. What would you do if the reading were three?

1. Leave the input at 2. Record 3. Both rules miss.
2. Set A to `(* x x)` and B to `(/ (* x (+ x 1)) 2)`. Write down why you chose that rule, then save the new edition.
3. Choose **Save study JSON** before recording any more values. The file includes the formulas and all earlier observations. Send a dated copy to a colleague if timing matters.
4. Add a reading of 6 at 3 seconds and 10 at 4 seconds. Inspect both editions. Each sees the same two later readings. The new rule has zero error here. These are constructed examples, so they say little about a real cart.

[Open the completed exercise](https://fieldbook.eshkol.ai/tools/workshop#revise). Change a model, the absolute error allowance or a measurement cost. Save a new edition and check it on another input. **Offline lesson** creates one HTML file that reruns the study without a connection. **Selected program .esk** exports the edition currently under inspection.

## Use your own data

Choose **New study**. Supply the units, two equations, a reason and up to 12 distinct candidate inputs with positive costs. Starting data are optional. The app accepts up to 60 observations and eight editions. Use simple decimal numbers with up to six digits on either side of the point. CSV input needs a header of **x,y** or **time_s,position_m**. The latter requires units s and m.

The editor understands a bounded arithmetic subset of Eshkol. Use x, numbers, binary +, -, *, / and unary abs, sqrt, exp, log, sin and cos. Angles are in radians. Use zero minus an expression for negation. Invalid domains and intermediate values over one trillion stop the calculation. The imported JSON cannot add executable statements.

For each untested input the score is the predicted separation beyond both error allowances, divided by cost. The suggested reading must also fit the budget. A zero score means the two error bands overlap or the input has already been observed. A model that survives every observation may still fail on a new reading. If both fail, check the assumptions and the instrument. The app keeps older editions when you change an equation. The project is an editable record and cannot prove when it was created.

## Capture a live trace

For a browser with [Web Serial support](https://developer.mozilla.org/en-US/docs/Web/API/Serial/requestPort), open the [empty monitor](https://fieldbook.eshkol.ai/tools/workshop#monitor) over HTTPS. Expand **Record from a serial instrument** and choose a port and rate. Use a device that already emits newline-terminated pairs of elapsed seconds and metres, starting at zero. Stop and save before closing the page. A port can reset a device when opened. The recorder sends no application commands.

For a serial port on another platform, a pipe, or raw timestamps, use **acquire.py** from the kit with Python 3.10 or later. Replace the example port with the one you intend to read. Serial input needs the optional pyserial package. Do not include a header.

~~~sh
python3 acquire.py --input examples/stream.txt --count 5 --time-unit ms --position-unit mm --events --out run.csv
python3 acquire.py --serial /dev/ttyUSB0 --baudrate 115200 --timeout 5 --count 20 --out serial.csv
~~~

Use **--serial COM3** for a device on that Windows port. Omit **--input** to read a pipe. Native capture subtracts the first timestamp, converts to seconds and metres, and rounds to six decimal places. A collision or time reversal stops capture. Accepted rows are flushed to a journal beside the output. For an interrupted run, supply the original count and units, the next unread sample onward and a fresh destination.

~~~sh
python3 acquire.py --input remaining.txt --resume run.csv.partial.jsonl --count 5 --time-unit ms --position-unit mm --out recovered.csv
~~~

For a low-rate stream add **--study library/monitor.json** to score every accepted sample in Eshkol. This starts a native evaluation for each reading. At high rates, capture first and replay afterwards. The examples exercise input transport, not control of a physical device.

## Run the SDK and agent

Install [eshkol-run](https://github.com/tsotchke/eshkol) 1.4.0 or later for native calculations. Older versions can print fewer digits. On a slow installation, each native evaluation has a three-minute limit. Python examples below use the extracted kit. Use **python** instead of **python3** where appropriate. All generated files need fresh names.

~~~sh
python3 workshop.py library/revise.json --source latest.esk --lesson lesson.html --work evidence
python3 workshop.py library/monitor.json --append run.csv --save measured.json --work evidence
python3 discovery.py library/cart.json --budget 1 --available examples/hidden.csv --save observed.json --work evidence
~~~

The last command exercises a finite experiment policy. It ranks unmeasured candidates, selects one within budget, then reads only the selected value into the study and charges the stated cost. It stops on a surviving rule, a contradiction, an unresolved choice, an exhausted budget or an unavailable measurement. Without a replay table it asks for the next measurement. A table of previously recorded values is a retrospective exercise.

To use a separate Python project or Jupyter notebook, install the downloaded wheel locally. It includes both browser pages, model sources and study files.

~~~sh
python3 -m pip install ./eshkol_workshop-0.1.1-py3-none-any.whl
~~~

~~~python
import eshkol_workshop as ew
study = ew.load(ew.studies()["cart"])
print(ew.discover(study, budget=1, work="evidence")["next"])
updated = ew.record(study, [(2, 3)])
print(ew.replay(updated, work="evidence"))
ew.publish(updated, "lesson.html")
~~~

Use **eshkol-study-agent** as a stdio MCP server or run **python3 workshop_agent.py**. Its three calls are **score**, **append** and **plan**. Supply the study object as data. Append also takes numeric pairs named **rows**. Plan takes **budget**. Set **ESHKOL_WORK_DIR** for retained generated sources. Each call returns a new result. The caller saves any changes.

## Find a pair of links

Open Stock and enter sorted pivot distances, a symmetric independent length error and a list of target points in millimetres. Each length is available twice. The search minimizes combined length, then maximizes the smallest clearance. With no feasible pair it reports the closest margin and disables drawing export.

~~~sh
python3 stock.py examples/targets.csv --lengths 60,70,80,90,100,110 --error 1 --export pair.esk --work evidence
~~~

Exit 0 means a feasible pair, 1 means none fit, and 2 means the calculation could not run. For the sample, 70 and 100 mm give a feasible pair. The limiting point is numbered from zero in JSON and from one in the browser. Compare the selected dimensions in [Linkage](https://fieldbook.eshkol.ai/tools/linkage). The nominal DXF uses 16 mm wide links and 5 mm holes. This calculation covers radial reach with freely rotating joints and recalibration. Check the path between points, physical dimensions, materials and loads separately.

## Publish another lesson

The [study library](https://github.com/tsotchke/eshkol-fieldbook/tree/motion-linkage/tools/library) contains data-only examples. Save your own study to JSON, inspect all values and remove anything you cannot share. Use a short lower-case filename. To propose an addition, submit the JSON with a description of the question, where the data came from, any reuse terms and what would count as a failed prediction. Public submissions need review before they appear in the gallery.

To make your own copy from the development branch, run **python3 tools/build_workshop.py --out workshop --eshkol /path/to/eshkol**. The Eshkol checkout must contain the revision pinned in **tools/build.py**. Run **python3 tools/catalog.py workshop/library workshop/index.html** to generate the local index. Model evaluation uses the Eshkol kernel in **tools/src/workshop.esk**. Python and JavaScript validate the project, translate the constrained expressions and handle files. The browser runs without a separate installation.
