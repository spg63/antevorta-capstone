from collections.abc import Generator

import pytest

from wocbots.agents import HOLLYWOOD_WEIGHTS, Agent
from wocbots.swarm.scoutbee import ScoutBee
from wocbots.swarm.workerbee import WorkerBee


@pytest.fixture(scope="function")
def scout_bee_under_test() -> Generator[ScoutBee, None, None]:
    agent = Agent(
        features=("f0",),
        eval_accuracy=0.5,
        eval_precision=0.5,
        eval_recall=0.5,
        confidence_weights=HOLLYWOOD_WEIGHTS,
    )
    agent.current_prediction = 1
    yield ScoutBee(agent=agent)


@pytest.fixture(scope="function")
def worker_bee_under_test() -> Generator[WorkerBee, None, None]:
    agent = Agent(
        features=("f0",),
        eval_accuracy=0.5,
        eval_precision=0.5,
        eval_recall=0.5,
        confidence_weights=HOLLYWOOD_WEIGHTS,
    )
    agent.current_prediction = 1
    yield WorkerBee(agent=agent)


@pytest.mark.parametrize(["jumps", "expected_result"], [[0, True], [1, True], [2, False], [3, False]])
def test_can_jump(worker_bee_under_test: WorkerBee, jumps: int, expected_result: bool) -> None:
    worker_bee_under_test.jumps = jumps
    can_jump = worker_bee_under_test.can_jump()
    assert can_jump == expected_result
