"""Subject strategies package."""

from .base import SubjectStrategy, detect_subject_domain
from .registry import STRATEGIES, get_subject_strategy

__all__ = [
    "SubjectStrategy",
    "STRATEGIES",
    "detect_subject_domain",
    "get_subject_strategy",
]
