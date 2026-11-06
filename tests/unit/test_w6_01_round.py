from collections.abc import Generator
from typing import Any, Literal
from unittest.mock import MagicMock

import numpy as np
import pytest
from numpy.typing import NDArray

from wocbots.agents import HOLLYWOOD_WEIGHTS, Agent
from wocbots.swarm.swarmround import SwarmRound


def get_prediction(prediction: bool) -> Literal[0, 1]:
    return 1 if prediction else 0


def generate_agent(eval: float, prediction: bool) -> Agent:
    agent = Agent(
        features=["f0", "f1"],
        eval_accuracy=eval,
        eval_precision=eval,
        eval_recall=eval,
        confidence_weights=HOLLYWOOD_WEIGHTS,
    )
    agent.current_prediction = get_prediction(prediction=prediction)
    return agent


def generate_participants_list(length: int, rng: np.random.Generator) -> list[Agent]:
    participants: list[Agent] = []
    for _i in range(0, length, 1):
        agent = generate_agent(eval=rng.random(), prediction=bool(round(rng.random())))
        participants.append(agent)
    return participants


def edit_fitness(agent: Agent, fitness: float) -> None:
    agent.prior_performance = (fitness * 0.6) + 0.7
    agent.trust_score = fitness


@pytest.fixture(scope="function")
def rng_under_test() -> Generator[np.random.Generator, None, None]:
    yield np.random.default_rng(seed=1234)


@pytest.fixture(scope="function")
def participants_under_test(rng_under_test: np.random.Generator) -> Generator[list[Agent], None, None]:
    participants = generate_participants_list(length=10, rng=rng_under_test)
    participants[0] = generate_agent(eval=1.0 / 3.0, prediction=True)
    participants[1] = generate_agent(eval=1.0 / 3.0, prediction=False)
    edit_fitness(agent=participants[0], fitness=0.25)
    edit_fitness(agent=participants[1], fitness=0.75)
    yield participants


@pytest.fixture(scope="function")
def round_under_test(
    rng_under_test: np.random.Generator, participants_under_test: list[Agent]
) -> Generator[SwarmRound, None, None]:
    real_choice = rng_under_test.choice
    call_count = {"count": 0}

    def choice_side_effect(*args: Any, **kwargs: Any) -> NDArray[np.int64]:
        call_count["count"] += 1
        if call_count["count"] == 1:
            return np.array([0, 1], dtype=np.int64)
        else:
            result: NDArray[np.int64] = real_choice(*args, **kwargs)
            return result

    rng_mocker = MagicMock(spec=np.random.Generator)
    rng_mocker.choice.side_effect = choice_side_effect

    yield SwarmRound(participants=participants_under_test, rng=rng_mocker)


def test_partition_all_agents(round_under_test: SwarmRound) -> None:
    [scout_bees, worker_bees] = round_under_test.partition_participants()
    assert len(scout_bees) + len(worker_bees) == len(round_under_test.participants)


@pytest.mark.parametrize(
    ["number_of_participants", "expected_number_of_presenters"],
    [[1, 1], [2, 1], [5, 1], [7, 1], [8, 2], [10, 2], [12, 2], [13, 3], [20, 4], [100, 20], [1000, 200]],
)
def test_partition_number(
    rng_under_test: np.random.Generator, number_of_participants: int, expected_number_of_presenters: int
) -> None:
    swarm_round = SwarmRound(
        participants=generate_participants_list(length=number_of_participants, rng=rng_under_test),
        rng=rng_under_test,
    )
    [scout_bees, worker_bees] = swarm_round.partition_participants()
    assert len(scout_bees) == expected_number_of_presenters
    assert len(worker_bees) == len(swarm_round.participants) - len(swarm_round.presenters)


def test_watcher_assignment(round_under_test: SwarmRound) -> None:
    round_under_test._assign_proportionally()
    assert len(round_under_test.presenters[0].observers) == 2
    assert len(round_under_test.presenters[1].observers) == 6
