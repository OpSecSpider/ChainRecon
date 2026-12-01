# Design

## Context

A token read (`_evm_tokens`, `_tron_token`) ends in one of three ways: a short page (`complete`), the `--history-pages` cap or a stuck cursor (`cut`), or `limit` rows that count (neither). Only the second is reported. `_READS` keeps a record only when cut; the store keeps every record with `complete` and `cut`.

## Decisions

1. **One record lookup for any read.** `_READS` keeps every record (cut or not); `history_record` answers from `_READS`, then from the store, else None. `history_cut(...)` becomes `rec if rec and rec.get("cut") else None` on top of it, so its callers see no change. `history_stopped` gives the record of a read that stopped at its limit (decision 2).
2. **"Stopped at the limit" = a record that is neither cut nor complete.** No new field. Older store records without `cut` (None) and without history columns count as not cut; their `complete` was `len(rows) < limit`, which gives the same answer.
3. **A separate line, not "history cut".** "History cut" means pages ran out and points to `--history-pages`; this stop is the limit the user chose, so the line names `--limit`. Printed where the cut line is printed, before the holdings or the empty-case line; never both.
4. **`tokens --limit`**, default 1000, `min=1`; passed to `token_summary`. Pages are still capped by `--history-pages`, so a large limit can end as a cut, which the cut line then reports.
5. **Text from ChainRecon only:** row count and the oldest date of the record (UTC), as in `cut_note`, built by `chains.limit_note`; no token name or symbol from the chain.

## Risks

- Incremental reads (`since`) merge with the stored record in `_extend`; the merged `complete` comes from the prior record, so a wallet first read at the limit keeps the note after a later increment. That is correct: the older part was never read.
