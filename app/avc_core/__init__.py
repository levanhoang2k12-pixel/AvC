"""AvC's engine: vocabulary library, learning queue, settings and the pipe protocol.

Nothing in this package touches the screen, so it can be tested headlessly.
"""

from .context import AvcContext
from .engine import LearningEngine, LearningStats, SchedulingProfile, WordSnapshot
from .model import AppSettings
from .paths import VERSION

__all__ = ["AvcContext", "LearningEngine", "LearningStats", "SchedulingProfile",
           "WordSnapshot", "AppSettings", "VERSION"]
