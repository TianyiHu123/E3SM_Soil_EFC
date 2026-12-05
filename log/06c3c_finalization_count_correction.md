# 06C3-C finalization count correction (06C4 Task 0)

The operational `attempt1` and its accepted manifests and summaries remain immutable.
The current source hash differs from the producer hash recorded in that attempt by design.
The accepted compact summary SHA-256 remains
`0aaa99394e263c2111542a7e321cad0e1ae3c8caf8280a43f2e08180477df7e1`;
the root summary SHA-256 remains
`a5216ec303eb1011605edb9e9314cb8c00f1f089cbb07a130c8e65fb114cdb4a`.

`finalize()` now calculates each site's expected member-days and scalar layer-days
from its verified historical schedule, the approved 50-year spinup duration,
the declared 1,024 original members, and the validated ten layers. It checks
each site before checking aggregate coverage. The four-site 4,096-member and
8,192-file requirements remain fixed. The existing `history_schedule()` source
and normalization cross-checks remain intact. No metadata audit was expanded.

The scheduler-free mixed-duration regression uses historical windows 2018–2024,
2019–2022, 2016–2024, and 2020–2022. It checks independent totals and rejects
incorrect site layer-days, a missing declared member, and a changed reported
schedule. The original accepted four-site duration yields 852,172,800 scalar
layer-days and 10,465,280 historical member-days. All ten 06C3-C unit tests
pass using the approved Python (`unittest discover`); `git diff --check` passes.
`pytest` is not installed in that environment.

The 50-year spinup repeats the five-year sequence ten times. There are **nine**
internal wrap boundaries, at model years 0206, 0211, ..., 0246. The transition
from the final 0250 day into the historical stage is a separate boundary.
