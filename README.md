# prompt-regression-snapshots

Golden-snapshot regression checks for LLM replies. Pure Python standard library, no model calls.

## Why

When you change a prompt, model or retriever, replies shift in wording. A plain diff fails on every run, and eyeballing does not scale. This keeps one golden reply per test case plus rules that say what is allowed to change, so a run fails only when something that matters moves.

## Rules (per case)

| rule | meaning |
|---|---|
| `mask` | regexes replaced by a placeholder before comparing (order ids, dates) |
| `min_similarity` | difflib ratio on normalised text, 1.0 means exact (default) |
| `must_contain` | phrases that must appear (case-insensitive) |
| `must_not_contain` | phrases that must not appear |
| `numbers` + `number_tolerance` | every number in the golden reply must appear in the new one, within a relative tolerance |
| `max_words` | length cap, handy for voice replies |

A failing case prints the reasons and a word-level diff.

## Use

```
python -m prompt_regression_snapshots check  examples/snapshots.json examples/outputs_ok.json    # exit 0
python -m prompt_regression_snapshots check  examples/snapshots.json examples/outputs_bad.json   # exit 1, with reasons
python -m prompt_regression_snapshots update snapshots.json new_outputs.json                     # record goldens
```

(Run with `PYTHONPATH=src`, or `pip install -e .`.)

From Python:

```python
from prompt_regression_snapshots import check_all
results = check_all("snapshots.json", {"order_status": reply_text})
assert all(r.passed for r in results)
```

`update` keeps a case's existing rules, so refreshing a golden does not wipe its tolerances.

## Run the tests

```
pip install pytest
pytest -q
```

## Limits

- Similarity is character-level difflib, not semantic. A reply that means the opposite in similar words can still score high, so combine it with `must_contain` / `must_not_contain`.
- The number rule treats "1,5" as 1.5, so it assumes decimal commas rather than thousands separators.
- Case-insensitive matching only, no stemming or language-specific handling.
- You generate the new outputs yourself; this tool does not call any LLM.
- Tested on small synthetic examples only.

License: MIT
