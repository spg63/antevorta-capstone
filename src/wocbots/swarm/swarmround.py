import math
from typing import Literal

import numpy as np

from wocbots.agents import Agent
from wocbots.swarm.scoutbee import ScoutBee
from wocbots.swarm.workerbee import WorkerBee


def _is_valid_dissenter(presenter: ScoutBee, watcher: WorkerBee) -> bool:
    return (
        (watcher.get_agent().current_prediction != presenter.agent.current_prediction)
        and (watcher.get_agent().prior_performance > presenter.agent.prior_performance)
        and (watcher.can_jump())
    )


class SwarmRound:
    def __init__(self, participants: list[Agent], rng: np.random.Generator) -> None:
        self.participants: list[Agent] = participants
        self.rng: np.random.Generator = rng
        self.presenters: list[ScoutBee] = []
        self.unassigned_workers: list[WorkerBee] = []
        [self.presenters, self.unassigned_workers] = self.partition_participants()

    def partition_participants(self) -> tuple[list[ScoutBee], list[WorkerBee]]:

        presenter_agents_idx = self.rng.choice(
            a=len(self.participants), replace=False, size=max(1, round(0.2 * len(self.participants)))
        )
        presenter_agents = [self.participants[i] for i in presenter_agents_idx]

        worker_bees: list[WorkerBee] = []
        for agent in self.participants:
            if agent not in presenter_agents:
                worker_bees.append(WorkerBee(agent=agent))

        scout_bees: list[ScoutBee] = []
        for agent in presenter_agents:
            scout_bees.append(ScoutBee(agent=agent))

        return scout_bees, worker_bees

    def _assign_proportionally(self) -> None:
        total_fitness: float = 0
        for presenter in self.presenters:
            total_fitness += presenter.fitness

        for presenter in self.presenters:
            proportion = presenter.fitness / total_fitness
            planned_watchers = math.floor(proportion * len(self.unassigned_workers))
            assigned_watchers_idx = self.rng.choice(
                a=len(self.unassigned_workers), size=planned_watchers, replace=False
            )
            assigned_watchers = [self.unassigned_workers[i] for i in assigned_watchers_idx]
            total_fitness -= presenter.fitness

            for watcher in assigned_watchers:
                presenter.register_observer(watcher)
                self.unassigned_workers.remove(watcher)

        for watcher in self.unassigned_workers:
            presenter_idx = self.rng.choice(a=len(self.presenters), size=1)
            presenter_bee: ScoutBee = self.presenters[presenter_idx[0]]
            presenter_bee.register_observer(watcher)
            self.unassigned_workers.remove(watcher)

    def _handle_dissenters(self) -> None:
        for presenter in self.presenters:
            for watcher in presenter.observers:
                if _is_valid_dissenter(presenter=presenter, watcher=watcher):
                    watcher.jumps += 1
                    self.unassigned_workers.append(watcher)
            for unassigned_watcher in self.unassigned_workers:
                if unassigned_watcher in presenter.observers:
                    presenter.deregister_observer(unassigned_watcher)

    def assign_workers(self) -> None:
        while len(self.unassigned_workers) > 0:
            self.rng.shuffle(self.unassigned_workers)
            self._assign_proportionally()
            self._handle_dissenters()

    def _tally_votes(self) -> tuple[int, int]:
        votes_for_false: int = 0
        votes_for_true: int = 0

        for presenter in self.presenters:
            if presenter.agent.current_prediction == 0:
                votes_for_false += 1 + len(presenter.observers)
            else:
                votes_for_true += 1 + len(presenter.observers)

        return votes_for_false, votes_for_true

    def execute_round(self) -> tuple[Literal[0, 1], float]:
        self.assign_workers()
        [votes_for_false, votes_for_true] = self._tally_votes()
        if votes_for_true >= votes_for_false:
            return 1, float(votes_for_true) / len(self.participants)
        else:
            return 0, float(votes_for_false) / len(self.participants)
