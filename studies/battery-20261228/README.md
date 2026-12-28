# Could a simple curve beat the last water level?

[Try both predictions in your browser](https://fieldbook.eshkol.ai/tools/battery/) · [Inspect the original commit](https://github.com/tsotchke/eshkol-fieldbook/commit/65f581fbac68224e68fc6e525f1e666199acc95a) · [Replay the results](results.json)

We recorded two forecasts at 04:09:11 UTC on 28 December 2026, using 12 preliminary readings through 04:00 at [The Battery in New York](https://tidesandcurrents.noaa.gov/stationhome.html?id=8518750). GitHub returned the published prediction file at 04:09:48. Both observations were still in the future. The horizon from the last measurement was 18 or 24 minutes. The actual lead time from publication was shorter.

| UTC | Repeat last level | Linear fit | Quadratic fit | First reading retrieved |
|---|---:|---:|---:|---:|
| 04:18 | 1.6380 | 1.7132 | 1.6753 | [1.686](0418.json) |
| 04:24 | 1.6380 | 1.7339 | 1.6847 | [1.700](0424.json) |
| Mean absolute error | 5.50 cm | 3.06 cm | 1.30 cm | |

Heights are metres relative to Mean Lower Low Water. The table rounds predictions for display. Scoring uses the original precision. Both forecasts used the same inputs. The 04:18 reading did not enter the 04:24 fit. The tool recommended the later time because its two prediction bands did not overlap at the chosen ±2 cm allowance. We scored both times as planned.

Two nearby observations from one station cannot establish that the quadratic model works better in general. This is a short extrapolation exercise, with no tide physics. The error allowance is illustrative. Do not use these estimates for navigation or safety decisions.

## What was observed

The [NOAA data API](https://api.tidesandcurrents.noaa.gov/api/prod/) supplies six-minute measurements. The first numeric values we retrieved were at 04:23:16 and 04:29:13 UTC. The readings were preliminary and could be revised. Check the [field definitions](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html) before interpreting the metadata. Both flag strings were `1,0,0,0`. The first number counts samples outside a three-sigma band. The three subsequent flags were clear. The reported sample standard deviations were 0.012 and 0.046 m. Neither value is a calibration bound.

[Input project](before.json) · [Time and scoring rule](registration.json) · [Predictions](predictions.json) · [Observed positions](observations.csv)

[Download the four data files](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/forecast-sheet-1/harbor-data.zip) · [Check the readings with Forecast and Motion](../../SUITE.md#check-someone-elses-files)

## Replay without a network connection

Use the native suite and run the commands from this directory. The program checks that the three original files match their recorded hashes. It reruns both predictions in Eshkol, scores the two observations independently and checks the results against the frozen predictions. A local timestamp by itself is no independent evidence of when a file was created.

```sh
python3 score.py /path/to/native
python3 publish.py /path/to/native /path/to/forecast.html battery.html
python3 check.py battery.html
```

The publisher expects forecast.html from the [offline suite](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/ecf7b84/Eshkol-offline.zip). The browser test requires Playwright and Chrome. The observation values are already present in the offline page. The reveal button is for teaching. The earlier public commit is the evidence for timing.
