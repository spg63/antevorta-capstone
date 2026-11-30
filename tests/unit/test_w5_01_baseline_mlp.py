"""Pins for the W5-01 model, fixed-split wiring, and reference experiment."""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pydantic import JsonValue, ValidationError

from wocbots.data.ground_truth import load_labeled_sqlite
from wocbots.data.splits import DEFAULT_FEATURE_COLUMNS, make_split, write_split_artifact
from wocbots.experiments import baseline_mlp
from wocbots.experiments.baseline_mlp import BaselineParams, BaselineVariant, _new_model
from wocbots.experiments.config import ExperimentConfig
from wocbots.experiments.evaluation import ClassificationMetrics
from wocbots.experiments.harness import run_experiment
from wocbots.experiments.hollywood_data import materialize_split
from wocbots.experiments.manifest import read_manifest

CONFIG = Path("configs/w5_01_baseline_mlp.yaml")


@pytest.mark.filterwarnings("ignore:Stochastic Optimizer:sklearn.exceptions.ConvergenceWarning")
@pytest.mark.parametrize(("n_features", "epochs"), [(5, 1), (9, 5), (9, 50)])
def test_baseline_shape_and_budget(n_features: int, epochs: int) -> None:
    model = _new_model(n_features, epochs, seed=7)
    y = np.tile([0, 1], 32)
    x = np.repeat(y[:, None], n_features, axis=1)
    model.fit(x, y)
    assert model.hidden_layer_sizes == (2 * n_features,)
    assert model.solver == "adam"
    assert model.learning_rate_init == 0.001
    assert model.batch_size == 32
    assert model.early_stopping is False
    assert model.n_iter_ == epochs


@pytest.mark.parametrize(
    ("features", "epochs"),
    [([], [5]), (["revenue"], [5]), (["budget", "budget"], [5]), (["budget"], [0]), (["budget"], [51])],
)
def test_invalid_feature_or_epoch_selection(features: list[str], epochs: list[int]) -> None:
    with pytest.raises(ValidationError):
        BaselineVariant(features=features, epochs=epochs)


def test_reference_config_uses_matched_ablation_controls() -> None:
    config = ExperimentConfig.from_yaml(CONFIG)
    assert config.n_runs == 10
    variants = BaselineParams.model_validate(config.params).variants
    reference = variants["matched_five"]
    assert reference.features == ["budget", "vote_count", "vote_average", "runtime", "tmdb_popularity"]
    assert reference.epochs == list(range(1, 51))
    assert variants["all_features"].features == DEFAULT_FEATURE_COLUMNS
    assert variants["all_features"].require_all_features
    assert variants["all_features"].epochs == [5, 50]
    for removed in ("vote_count", "runtime"):
        case = variants[f"minus_{removed}"]
        assert case.features == [feature for feature in reference.features if feature != removed]
        assert case.epochs == [5, 50]


def test_baseline_uses_fixed_split_and_is_deterministic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rng = np.random.default_rng(5)
    frame = pd.DataFrame({name: rng.random(120) for name in DEFAULT_FEATURE_COLUMNS})
    frame["revenue"] = rng.random(120)
    frame["label"] = np.tile([0, 1], 60)
    sqlite_path = tmp_path / "movies.sqlite"
    with sqlite3.connect(sqlite_path) as connection:
        frame.to_sql("movies", connection, index=False)
    labeled = load_labeled_sqlite(sqlite_path)
    artifact = make_split(labeled, "label", np.random.default_rng(42), root_seed=42)
    split_path = write_split_artifact(artifact, tmp_path, "test")
    split = materialize_split(labeled, artifact)
    config = ExperimentConfig(
        name="baseline-test",
        kind="w5_01_baseline_mlp",
        seed=7,
        n_runs=2,
        params={
            "labeled_sqlite": str(sqlite_path),
            "split_artifact": str(split_path),
            "variants": {"sample": {"features": ["runtime", "budget"], "epochs": [1, 5]}},
        },
    )
    fit_and_score = baseline_mlp._fit_and_score
    calls: list[tuple[int, int]] = []

    def check_fit(
        train_x: np.ndarray,
        train_y: np.ndarray,
        test_x: np.ndarray,
        test_y: np.ndarray,
        epochs: int,
        seed: int,
    ) -> ClassificationMetrics:
        np.testing.assert_array_equal(train_x, split.train_data.select(["runtime", "budget"]))
        np.testing.assert_array_equal(train_y, split.train_data.y)
        np.testing.assert_array_equal(test_x, split.test_data.select(["runtime", "budget"]))
        np.testing.assert_array_equal(test_y, split.test_data.y)
        calls.append((epochs, seed))
        return fit_and_score(train_x, train_y, test_x, test_y, epochs, seed)

    monkeypatch.setattr(baseline_mlp, "_fit_and_score", check_fit)
    first = read_manifest(run_experiment(config, manifest_dir=tmp_path / "first"))
    second = read_manifest(run_experiment(config, manifest_dir=tmp_path / "second"))
    assert first.runs == second.runs
    assert first.aggregate == second.aggregate
    assert calls[:4] == calls[4:]
    assert calls[0][1] == calls[1][1]
    assert calls[2][1] == calls[3][1]
    assert calls[0][1] != calls[2][1]
    assert set(first.aggregate) == {
        f"sample.epoch_{epoch:03}.{metric}"
        for epoch in (1, 5)
        for metric in ("accuracy", "precision", "recall")
    }
    assert all(run.input_artifacts == split.input_artifacts for run in first.runs)

    invalid_params: dict[str, JsonValue] = {
        **config.params,
        "variants": {"bad": {"features": ["absent"], "epochs": [1]}},
    }
    with pytest.raises(ValueError, match="unknown features"):
        run_experiment(config.model_copy(update={"params": invalid_params}), manifest_dir=tmp_path)


@pytest.mark.slow
def test_hollywood_baseline_reproduction(tmp_path: Path) -> None:
    config = ExperimentConfig.from_yaml(CONFIG)
    params = BaselineParams.model_validate(config.params)
    if not Path(params.labeled_sqlite).is_file() or not Path(params.split_artifact).is_file():
        pytest.skip("requires W1-04 labeled Hollywood SQLite and W1-05 persisted split")

    manifest = read_manifest(run_experiment(config, manifest_dir=tmp_path))
    assert len(manifest.runs) == 10
    assert len(manifest.aggregate) == 56 * 3
    endpoint = manifest.aggregate["all_features.epoch_050.accuracy"].mean
    curve = {
        epoch: manifest.aggregate[f"matched_five.epoch_{epoch:03}.accuracy"].mean for epoch in range(1, 51)
    }
    peak = max(curve, key=curve.__getitem__)
    assert 0.738 <= endpoint <= 0.798
    # The stakeholder waived the matched-five accuracy band. The peak epoch still gates.
    assert 35 <= peak <= 50
