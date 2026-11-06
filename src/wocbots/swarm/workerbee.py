from wocbots.agents.agent import Agent

MAX_NUMBER_OF_JUMPS: int = 2


class WorkerBee:
    def __init__(self, agent: Agent) -> None:
        self.agent: Agent = agent
        self.jumps: int = 0

    def get_agent(self) -> Agent:
        return self.agent

    def can_jump(self) -> bool:
        return self.jumps < MAX_NUMBER_OF_JUMPS
