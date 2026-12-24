# ATU benchmark: RTL checkpoint

Source: [test workflow #34](https://github.com/Quackels/TABS-14/actions/runs/51444228479),
commit `94f50a5d24a16952a30c27fc945b504198a908c9`, December 23, 2026.
The cocotb suite reported 13 passed, 0 failed, 0 skipped.

The same external waveform was applied to three implementations. The
reported metrics and raw output events are archived in
[atu_benchmark_results.json](atu_benchmark_results.json).
The stimulus and metric definitions are in
[tools/atu_benchmark.py](../tools/atu_benchmark.py).

| Stage | Input mean period (clocks) | Fixed software rate error | Frozen fractional rate error | Adaptive rate error |
|---|---:|---:|---:|---:|
| Fractional | 64.5 | 0.781250% | 0.051653% | 0.051706% |
| Step up | 80 | 25.000000% | 23.980424% | 0.083403% |
| Step down | 48 | 25.000000% | 25.633803% | 0.000000% |
| Deterministic jitter | 64.5 | 0.781250% | 0.154799% | 0.051653% |

The convergence criterion is eight consecutive output gaps within one
clock of the new target. Adaptive convergence completed 1364 clocks
after the upward step and 926 clocks after the downward step. Both
ATU modes produced five event pulses before completion of an independent
127-increment workload, and continued generating pulses after HALT.
The fixed software program retires four instructions per output pulse
and dedicates its instruction stream to timing; in both ATU modes the
scheduler needs no per-event instruction after initialization.

## Interpretation and limits

These are RTL simulation measurements, not fabricated-silicon results.
The software comparison is a deliberately simple fixed-rate loop, not an
optimized software adaptive estimator. The test measures period/rate
tracking, not phase lock, end-to-end protocol throughput, energy or area
overhead. Rate error uses the mean output period over complete gaps in
each stage's final 16 input intervals; zero measured error in the
downward-step window does not imply perfect tracking for all inputs.
