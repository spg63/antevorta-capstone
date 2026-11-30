"""W5-01 Phase 1 baseline on the persisted Hollywood split."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Annotated

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPClassifier
from threadpoolctl import threadpool_limits

from wocbots.data.splits import load_split_artifact
from wocbots.experiments.config import ExperimentConfig
from wocbots.experiments.evaluation import ClassificationMetrics, classification_metrics
from wocbots.experiments.hollywood_data import load_labeled_hollywood, materialize_split
from wocbots.experiments.manifest import RunnerOutput
from wocbots.experiments.registry import register_kind

Epoch = Annotated[int, Field(strict=True, ge=1, le=50)]


class BaselineVariant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    features: list[str] = Field(min_length=1)
    epochs: list[Epoch] = Field(min_length=1)
    require_all_features: bool = False

    @model_validator(mode="after")
    def validate_selection(self) -> BaselineVariant:
        if "revenue" in self.features:
            raise ValueError("revenue is excluded from the baseline")
        if len(set(self.features)) != len(self.features):
            raise ValueError("baseline features must be unique")
        if len(set(self.epochs)) != len(self.epochs):
            raise ValueError("baseline epoch budgets must be unique")
        return self


class BaselineParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    labeled_sqlite: str = Field(min_length=1)
    split_artifact: str = Field(min_length=1)
    variants: dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")], BaselineVariant] = Field(min_length=1)


def _new_model(n_features: int, epochs: int, seed: int) -> MLPClassifier:
    return MLPClassifier(
        hidden_layer_sizes=(2 * n_features,),
        activation="relu",
        solver="adam",
        learning_rate_init=0.001,
        batch_size=32,
        max_iter=epochs,
        early_stopping=False,
        # Every comparison cell must spend its full budget, even on a training plateau.
        n_iter_no_change=51,
        random_state=seed,
    )


def _fit_and_score(
    train_x: np.ndarray,
    train_y: np.ndarray,
    test_x: np.ndarray,
    test_y: np.ndarray,
    epochs: int,
    seed: int,
) -> ClassificationMetrics:
    model = _new_model(train_x.shape[1], epochs, seed)
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model.fit(train_x, train_y)
        if model.n_iter_ != epochs:
            raise RuntimeError(f"baseline completed {model.n_iter_} of {epochs} requested epochs")
        return classification_metrics(test_y, model.predict(test_x))


def baseline_mlp_runner(config: ExperimentConfig, rng: np.random.Generator) -> RunnerOutput:
    params = BaselineParams.model_validate(config.params)
    artifact = load_split_artifact(Path(params.split_artifact))
    available = set(artifact.feature_columns)
    for name, variant in params.variants.items():
        requested = set(variant.features)
        if missing := requested - available:
            raise ValueError(f"baseline variant {name!r} requests unknown features: {sorted(missing)}")
        if variant.require_all_features and requested != available:
            raise ValueError(f"baseline variant {name!r} must cover every normal artifact feature")

    split = materialize_split(load_labeled_hollywood(params.labeled_sqlite), artifact)
    # Restart from the same seed at each checkpoint so epoch budgets share a training trajectory.
    seed = int(rng.integers(0, 2**32))
    metrics: dict[str, float] = {}
    for name, variant in params.variants.items():
        train_x = split.train_data.select(variant.features)
        test_x = split.test_data.select(variant.features)
        for epochs in variant.epochs:
            scores = _fit_and_score(train_x, split.train_data.y, test_x, split.test_data.y, epochs, seed)
            key = f"{name}.epoch_{epochs:03}"
            metrics[f"{key}.accuracy"] = scores.accuracy
            metrics[f"{key}.precision"] = scores.precision
            metrics[f"{key}.recall"] = scores.recall
    return RunnerOutput(metrics, input_artifacts=split.input_artifacts)


register_kind("w5_01_baseline_mlp", baseline_mlp_runner)
