# R001 Research Dashboard

> Automatically maintained by the isolated research workflow. A workflow success is not proof that the dedicated A/B strategies have passed validation.

## Latest verified state

| Field | Value |
|---|---|
| Last known run | [Run #2](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/49463029370) |
| Result | FAILED |
| Failure stage | Isolated 120-session optimizer step |
| Bootstrap / cloud runner | Passed |
| Python compilation | Passed |
| Focused research tests | Passed |
| A/B-specific research | Not yet implemented |
| Formal parameter changes | None |

The GitHub job-log archive for Run #2 currently returns `BlobNotFound`; the precise Python exception has not been independently recovered. Do not infer a specific root cause from the failed step alone.

## Research workstreams

| Workstream | Status |
|---|---|
| Generic daily_v3 optimizer | Existing implementation; Run #2 failed |
| A pattern: limit-up anchor → multi-session volume contraction → low-volume doji/stabilization → expansion bullish candle | Pending dedicated implementation |
| B pattern: multi-day decline → first stabilization → controlled pullback → second expansion | Pending dedicated implementation |
| Same-day close and next-open execution comparison | Existing generic paths; dedicated A/B execution audit pending |
| Chronological train / validation / OOS for dedicated A/B | Pending |
| Rolling windows, parameter sensitivity and regime/cost stress | Pending integration |
| Independent A/B OOS report | Not run |

## Automatic research design

- Two optimization iterations per workflow run.
- 3,000 sampled candidates per execution path per iteration.
- Search seed derived from the workflow run ID and iteration, so successive iterations explore different candidate samples.
- Full candidate result CSV retained for each execution path (not only the top 500).
- Each run writes to its own isolated research and simulation namespace.
- No formal parameters are changed.

## Interpretation rules

1. Failed runs are not strategy results.
2. Generic legacy A/B tags are not equivalent to the dedicated A/B definitions above.
3. Candidate ranking is not final approval; validation and untouched OOS evidence are required.
4. Production parameters and `main` remain out of scope.
