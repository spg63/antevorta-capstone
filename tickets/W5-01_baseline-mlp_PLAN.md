# W5-01 plan — Monolithic MLP baseline

- **Status:** Approved and implemented. Clean-SHA results are committed. Independent review is pending.
- **Ticket:** [W5-01](W5-01_baseline-mlp.md)
- **Prerequisite:** W1-05. **Downstream:** W5-02 and W7-03.
- **Binding material:** Implementation spec §§9.1–9.2 and the [mandatory preamble](01_MANDATORY_PREAMBLE.md).

## 2. Purpose

Provide the published single-hidden-layer MLP comparison for the Q1 Hollywood experiments.
Use the same persisted split and normalization as the crowd so W5-02 can compare the two models
under matched conditions.

## 3. Approved decisions

- Use all normal artifact features for the 5- and 50-epoch baseline. The current artifact has nine.
- Use `budget`, `vote_count`, `vote_average`, `runtime`, and `tmdb_popularity` for the 1–50
  epoch curve. Remove one named feature at a time for the two ablations. Compare each removal
  against the matched five-feature control at epochs 5 and 50.
- Fit on the persisted `train_ids` and score on the persisted `test_ids`. Preserve the separate
  train-side evaluation membership.
- Draw one sklearn seed from each harness run's generator. Reuse that seed across the run's
  comparison cells and fit fresh models for each epoch budget. Select the earliest epoch when
  the ten-run mean accuracy curve has tied maxima.

## 4. Grounding

The W1-05 split artifact supplies the feature roster, fixed membership, and training-only scaling.
The shared Hollywood materializer exposes normal feature matrices and fingerprints the consumed
split and source. The matched crowd config uses `tmdb_popularity` for the published popularity
feature. The harness already registers experiment kinds, creates seeded run generators, and
aggregates numeric metrics.

## 5. Execution path

`configs/w5_01_baseline_mlp.yaml` → harness → `baseline_mlp_runner` → shared Hollywood materialization
→ variant feature projection → model fit → fixed test-set scoring → `RunnerOutput` → results manifest.

## 6. Pre-code gates

Confirm W1-05 closure, read the assigned spec sections and the shared data and harness paths, and
obtain plan approval. Validate the labeled SQLite and split JSON/NPZ before the one-seed smoke.
Run the full ten-seed reference config after the smoke passes.

## 7. Implementation specification

The runner accepts an `ExperimentConfig` and the harness-provided `numpy.random.Generator`, then
returns `RunnerOutput`. Validate feature and epoch requests before fitting. Reject empty or duplicate
feature choices, unknown columns, `revenue`, duplicate epoch budgets, and epochs outside 1–50. Verify
that the all-feature variant covers the artifact's complete normal feature set.

Train one ReLU hidden layer of width `2 * n_features` using Adam at learning rate 0.001, classification
cross-entropy, and batch size 32. Disable early stopping, fit and predict single-threaded, and verify
each fit completes the requested epoch budget. Use the shared binary classification metrics.

## 8. Observability

Record per-run accuracy, precision, and recall under keys such as `matched_five.epoch_040.accuracy`.
The harness records their ten-run means and standard deviations together with the config, master seed,
source and split identities, and Git SHA. The YAML records the ordered feature roster for each variant.

## 9. Sequence and paths

1. Add the model and runner in `src/wocbots/experiments/baseline_mlp.py`. Register it via
   `src/wocbots/experiments/harness.py` and use the shared metrics in
   `src/wocbots/experiments/evaluation.py`. Route the experiment-path changes through CORE review.
2. Add `configs/w5_01_baseline_mlp.yaml` and `tests/unit/test_w5_01_baseline_mlp.py`.
3. Run the one-seed Hollywood smoke, the ten-seed reference run, and the repository check suite.
4. Preserve the experiment evidence, obtain independent review, and record the reviewed closure
   in the index and handoff.

## 10. Test pins

- Five inputs yield one 10-unit hidden layer. Nine inputs yield one 18-unit layer. Pin the optimizer,
  learning rate, batch size, and exact 1-, 5-, and 50-epoch budgets.
- Verify the fixed train and test memberships and feature projection through the harness. Reject
  invalid selections and epoch budgets. Verify that identical config and seed reproduce the same
  run metrics, aggregates, and input identities.
- Pin the complete 1–50 curve config and the exact feature removal in each ablation. The slow
  Hollywood test checks ten runs, all expected metric cells, the 50-epoch all-feature accuracy
  band of 73.8%–79.8%, and the matched-five peak epoch interval of 35–50.

## 11. Downstream contract

W5-02 uses the matched-five curve and the same fixed Hollywood inputs. W7-03 can reuse the baseline
data, metric, and manifest conventions.

## 12. Reproduction ruling

The all-feature 50-epoch result was **74.63% ± 0.59 percentage points**. The matched-five curve
peaked at **73.01% ± 1.03 percentage points at epoch 43**. On 2026-11-30, the stakeholder waived
the matched-five peak accuracy band. The all-feature band and matched-five peak epoch gates passed
and remain binding. See the [ticket ruling](W5-01_baseline-mlp.md#stakeholder-ruling-2026-11-30)
and the [committed ten-seed manifest](../results/manifests/w5_01_baseline_mlp_20261130T211605Z_a93d727d.json).
The manifest records implementation commit `a93d727d`.

## 13. Definition of done

Ruff, formatting, mypy, and the full pytest suite passed after the waiver, with **349 passed and
2 expected failures**. The clean-SHA reference manifest is committed. Formal closure requires
independent sign-off, followed by the index status update and handoff. The ticket has no RESULT block.
