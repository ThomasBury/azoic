# Review frozen candidates against incumbent pure-premium rates

Check the installed version and artifact trust first. Inputs are saved development
candidates, their exact original development frame, an incumbent frame with the
same unique ID column and annual pure-premium `incumbent_rate`, and a new output
directory. All candidates must share the same portfolio basis, fingerprint and
development split membership. Candidates may use different mappings and features.

When the installed `tariff_review` supports optional decision arguments, omit
both for a pending review. After examining the tables, the reviewer writes
`decision.md` beside `review.md` with the date, reviewer, bundle identity,
selection or rejection, and rationale citing the relevant tables. Keep the
evidence as generated.

The example supplies a decision already made by the reviewer. It also works
with earlier versions that require both arguments. Read `selection.json`
containing `selected` (such as `revised/glm`, `original/gbm` or `incumbent`)
and a nonblank `rationale`. For final evaluation, pass the selected fitted run,
model name and rationale explicitly.

```python
import json
from pathlib import Path

import pandas as pd
from azoic import load_run, tariff_review

selection = json.loads(Path("selection.json").read_text(encoding="utf-8"))
review_path = tariff_review(
    {"original": load_run("candidates.pkl"), "revised": load_run("revised.pkl")},
    df=pd.read_parquet("development.parquet"),
    incumbent=pd.read_parquet("incumbent.parquet"),
    incumbent_rate="incumbent_rate", out="tariff-review",
    selected=selection["selected"], rationale=selection["rationale"],
    segments=["region"],
)
```

This scores frozen rates; it never fits or recalibrates. Retain complete CSVs,
candidate scales and per-record changes. Percentage changes are undefined for
every zero incumbent, including zero-to-zero; do not turn them into zero percent
or silently remove them. The pure premium is not a technical or commercial
premium. Any permissible-loss-ratio scenario (for example 70%) is an explicit
assumption, not an estimated result. Review bundles contain IDs/outcomes and require data handling
appropriate to the source portfolio. Human selection is not final-test evidence.
