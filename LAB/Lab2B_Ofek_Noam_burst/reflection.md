# Lab 2B reflection — Ofek & Noam

## Initial dashboard impression
The Normal dashboard showed a healthy pipeline, with all 500 events processed and empty queues. The Burst dashboard showed overload despite eventual queue drainage. Its final displayed E2E latency was 33,584.6 ms and orchestrator utilization was 90.1%, suggesting significant congestion at the agent stage.

## What the CSV confirmed or contradicted
The exported samples confirm that queue waiting rather than processing dominated Burst latency. Mean full-pipeline latency rose from 200.81 ms to 18,169.88 ms. Estimated peak alert backlog rose from 34 to 696. Both runs completed all requested events. The last four exported sent counts share a timestamp and fall from 2,000 to 1,997. The dashboard matches the last row. Both the maximum and the completion marker show 2,000. This is why we checked the full export before drawing conclusions about loss.

## Remaining uncertainty
Both detector and orchestrator are stressed. The orchestrator is the main downstream constraint in this run, but estimated utilization and backlog depend on metric sampling and missing observations. The observed rates do not establish universal service capacity. Repeating the same workloads under controlled machine conditions would help assess variability.

## Architectural change
We would prioritize risk-based admission control and auditable deferral before orchestration. Prioritizing urgent alerts protects decision timeliness, but low-priority signals may contain weak or novel threats. False-negative monitoring and auditable replay are needed to manage this security trade-off.

## Reproducibility
Windows CMD; Python 3.11 virtual environment; Docker Redpanda v24.1.5 and Console v2.6.1; pytest: 14 passed. Normal: `python telemetry_generator.py --profile normal --events 500`. Burst: `python telemetry_generator.py --profile burst --events 2000`. Consumers started before each generator; old high-load metrics cleared between runs while leaving Redpanda running. Run IDs and exact aggregation methods are documented in the analysis PDF.
