# When both forecasts agree

Two simple curves put the San Francisco water level less than 3 mm apart at each planned time. With an allowance of ±20 mm per prediction, neither experiment could separate the two bands. Forecast recommended neither time. We scored both anyway, as promised in the [published plan](https://github.com/tsotchke/eshkol-fieldbook/commit/83441351b5fb8c6e2b97a26cd16b90478072d49f).

[Download the four data files](https://github.com/tsotchke/eshkol-fieldbook/raw/refs/heads/downloads/previews/san-francisco-1/san-francisco-data.zip) and use **Open project, plan or ZIP** in [Forecast](https://fieldbook.eshkol.ai/tools/forecast). It recomputes both models without fetching the data again.

| December 28, 2026 UTC | Repeat the last level | Linear | Quadratic | Observed |
| --- | ---: | ---: | ---: | ---: |
| 08:42 | 1.2210 | 1.3445 | 1.3466 | [1.340](0842.json) |
| 08:48 | 1.2210 | 1.3839 | 1.3866 | [1.376](0848.json) |
| Mean absolute error | 137.00 mm | 6.20 mm | 8.61 mm | |

Heights are in metres relative to Mean Lower Low Water. The calculations use the full values in [plan.json](plan.json). Twelve six-minute readings from 07:18 through 08:24 trained both models. The plan was created at 08:34:35 UTC. Our [public download check](visible-utc.txt) returned the same plan at 08:34:36, before either target time. The first observation never entered the second fit.

The source was [NOAA station 9414290](https://tidesandcurrents.noaa.gov/stationhome.html?id=9414290). Both readings were preliminary. The first had flags 0,0,0,0 and the second 1,0,0,0. The [declared scoring rule](registration.json) mistakenly calls the first field I. For preliminary data NOAA calls it O, the count of one-second samples outside the three-sigma band. We retain that count separately as planned. The last three flags F, R and L were all zero, so both readings qualify under the original rule. The reported standard deviations were 0.096 m and 0.092 m. See [NOAA’s field definitions](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html). The chosen error allowance is a comparison threshold, independent of those values.

The linear fit was closer on these two readings, while the quadratic fit was closer in [the earlier New York exercise](../battery-20261228/README.md). These are two stations on the same UTC date. Two nearby readings at each site cannot establish a general ranking. This classroom exercise has no operational forecasting use.

## Reproduce the result

From this directory, use Python 3.10 or later and your [extracted native suite](../../SUITE.md#native-previews).

~~~sh
python3 replay.py /path/to/native
python3 ../../tools/verify_handoff.py /path/to/native handoff
~~~

The first command checks the original files against fixed digests, verifies timestamps and data quality, then scores the readings with the installed Eshkol programs. The second compares the full sequence with Motion. Both programs share a fitting method. The [saved scores](results.json) and [original training data](input.json) are included. A local timestamp or checksum alone cannot prove when a prediction became public.
