from enum import Enum, auto


class CloseReason(Enum):
    NORMAL = auto()
    RESTART = auto()
    SHUTDOWN = auto()
