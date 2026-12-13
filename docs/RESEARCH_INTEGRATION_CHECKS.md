# Research integration checks

The shared research adapter completed all fifteen combinations of three D and five L levels with reserved seeds 501–515. Each check used 1500 steps and discarded the first 300. There were no failed runs. All combinations exceeded the required 960 valid ATM IV observations; the minimum was 1200 of 1200. The mean investor forecast remained 0.50; maximum absolute mean-preservation error was 5.55e-17.

| D | L | Seed | Valid ATM IV steps | Mean posted option depth, BTC | Mean executed option volume, BTC/step |
|---|---|---:|---:|---:|---:|
| 0.0 | 0.5 | 501 | 1200 | 0.206083 | 0.049042 |
| 0.25 | 0.5 | 502 | 1200 | 0.203333 | 0.052883 |
| 0.5 | 0.5 | 503 | 1200 | 0.201500 | 0.078375 |
| 0.0 | 0.75 | 504 | 1200 | 0.325625 | 0.070625 |
| 0.25 | 0.75 | 505 | 1200 | 0.324250 | 0.103992 |
| 0.5 | 0.75 | 506 | 1200 | 0.324750 | 0.118033 |
| 0.0 | 1.0 | 507 | 1200 | 0.445167 | 0.094333 |
| 0.25 | 1.0 | 508 | 1200 | 0.439667 | 0.131233 |
| 0.5 | 1.0 | 509 | 1200 | 0.418833 | 0.164558 |
| 0.0 | 1.25 | 510 | 1200 | 0.553542 | 0.121771 |
| 0.25 | 1.25 | 511 | 1200 | 0.558750 | 0.151863 |
| 0.5 | 1.25 | 512 | 1200 | 0.531042 | 0.189833 |
| 0.0 | 1.5 | 513 | 1200 | 0.657000 | 0.145625 |
| 0.25 | 1.5 | 514 | 1200 | 0.668250 | 0.163917 |
| 0.5 | 1.5 | 515 | 1200 | 0.672750 | 0.185858 |

Posted depth increases monotonically with L within each disagreement level in these checks. All three D values and all five depth values are transmitted to actual quoting and execution. This is a feasibility check with one seed per cell, not a thirty-replication hypothesis analysis. The separate main experiment uses seeds 1001–1450 and is reported in [the final results](OPTION_EXPERIMENT_RESULTS.md).

Source: `output/option_experiment_checks_final/option_run_metrics.csv`; configuration and protocol hashes are in the adjacent experiment manifest. Compressed execution journals are saved locally under its `journals/` directory.

The final-version checks reproduce the original run-level values; the newer manifest also records the full calibration assessment and the parallel runner source version.
