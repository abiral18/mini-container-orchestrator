from enum import Enum


class DeploymentStatus(str, Enum):
    CREATED = "created"
    SCALING_UP = "scaling_up"
    SCALING_DOWN = "scaling_down"
    RUNNING = "running"


class PodStatus(str, Enum):
    PENDING = "pending"
    SCHEDULING = "scheduling"
    RUNNING = "running"
    FAILED = "failed"
    TERMINATED = "terminated"


class NodeStatus(str, Enum):
    ACTIVE = "active"
    DEAD = "dead"