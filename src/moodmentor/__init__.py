"""MoodMentor — AI-powered emotional tone analyzer and well-being recommendation system.

MoodMentor is an emotional-tone analysis and well-being decision-support prototype.
It is NOT a medical diagnostic system, mental-health assessment, or replacement
for professional care.
"""

__version__ = "0.1.0"

from moodmentor.config import Settings, get_settings
from moodmentor.exceptions import MoodMentorError

__all__ = ["__version__", "Settings", "get_settings", "MoodMentorError"]

