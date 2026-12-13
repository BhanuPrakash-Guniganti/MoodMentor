"""Curated, non-diagnostic well-being recommendation catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RecommendationCategory = Literal[
    "breathing",
    "journaling",
    "mindfulness",
    "short_break",
    "gentle_activity",
    "reflective_writing",
    "positive_activity",
    "social_connection",
    "human_support",
    "general_check_in",
]


@dataclass(frozen=True)
class CatalogItem:
    """Immutable definition of a curated well-being suggestion."""

    catalog_id: str
    title: str
    description: str
    category: RecommendationCategory
    optional_action: str
    target_emotions: tuple[str, ...]
    target_sentiments: tuple[str, ...]
    min_intensity: str = "low"  # low, moderate, high


RECOMMENDATION_CATALOG: tuple[CatalogItem, ...] = (
    CatalogItem(
        catalog_id="breath-box-4444",
        title="Try a 2-Minute Box Breathing Pause",
        description=(
            "When feelings of worry, stress, or tension rise, slowing your breathing can help "
            "create a brief moment of calm. Inhale gently for 4 seconds, hold for 4, exhale "
            "for 4, and pause for 4."
        ),
        category="breathing",
        optional_action="Take 4 slow cycles of box breathing at your own pace.",
        target_emotions=("fear", "anger", "sadness"),
        target_sentiments=("negative", "neutral"),
    ),
    CatalogItem(
        catalog_id="break-screen-stepaway",
        title="Take a Short Unplugged Break",
        description=(
            "Stepping away from screens or demanding tasks for 5–10 minutes can reduce mental "
            "fatigue and help you reset your focus without pressure."
        ),
        category="short_break",
        optional_action="Stand up, stretch your shoulders, and look away from screens for 5 minutes.",
        target_emotions=("anger", "fear", "disgust", "sadness"),
        target_sentiments=("negative", "neutral"),
    ),
    CatalogItem(
        catalog_id="mindful-54321",
        title="5-4-3-2-1 Grounding Check-In",
        description=(
            "A gentle sensory grounding exercise can anchor your attention in the present moment "
            "when thoughts feel scattered or overwhelming."
        ),
        category="mindfulness",
        optional_action="Notice 5 things you see, 4 you feel, 3 you hear, 2 you smell, and 1 you taste.",
        target_emotions=("fear", "surprise", "sadness"),
        target_sentiments=("negative", "neutral"),
    ),
    CatalogItem(
        catalog_id="journal-unfiltered-release",
        title="Write a Short Unfiltered Reflection",
        description=(
            "Putting heavy or frustrating thoughts onto paper without editing them can make "
            "them feel more manageable and easier to organize."
        ),
        category="journaling",
        optional_action="Spend 5 minutes writing one concrete thing weighing on you and one small next step.",
        target_emotions=("sadness", "anger", "disgust", "fear"),
        target_sentiments=("negative", "neutral"),
    ),
    CatalogItem(
        catalog_id="activity-gentle-walk",
        title="Consider a Gentle Walk or Light Stretch",
        description=(
            "Low-pressure physical movement—like a brief walk or gentle stretching—can help "
            "release built-up restlessness or low energy."
        ),
        category="gentle_activity",
        optional_action="Take a slow 10-minute walk indoors or outside if comfortable.",
        target_emotions=("anger", "sadness", "fear", "neutral"),
        target_sentiments=("negative", "neutral", "positive"),
    ),
    CatalogItem(
        catalog_id="social-trusted-person",
        title="Reach Out to Someone You Trust",
        description=(
            "Sharing how your day is going with a supportive friend, family member, or colleague "
            "can offer perspective and lighten a heavy moment."
        ),
        category="social_connection",
        optional_action="Send a brief message to a trusted friend or family member just to check in.",
        target_emotions=("sadness", "fear", "love", "joy"),
        target_sentiments=("negative", "positive"),
    ),
    CatalogItem(
        catalog_id="positive-savor-moment",
        title="Savor What Went Well Today",
        description=(
            "When you experience moments of gratitude, warmth, or calm, pausing to note what "
            "contributed to them can reinforce helpful routines."
        ),
        category="positive_activity",
        optional_action="Jot down one detail from today you appreciated and why it mattered.",
        target_emotions=("joy", "love", "surprise"),
        target_sentiments=("positive",),
    ),
    CatalogItem(
        catalog_id="reflective-values-prompt",
        title="Reflective Writing: Curiosity & Perspective",
        description=(
            "Taking a moment for open-ended reflection can help clarify priorities or notice "
            "subtle patterns in a neutral or mixed day."
        ),
        category="reflective_writing",
        optional_action="Ask yourself: 'What deserves my energy right now, and what can wait?'",
        target_emotions=("neutral", "surprise", "joy", "love"),
        target_sentiments=("neutral", "positive"),
    ),
    CatalogItem(
        catalog_id="fallback-neutral-checkin",
        title="Optional Gentle Check-In",
        description=(
            "Because text alone can be ambiguous, emotional signals in this entry look uncertain "
            "or balanced. A brief, pressure-free pause—like a sip of water or a short stretch—may "
            "still feel refreshing."
        ),
        category="general_check_in",
        optional_action="Pause for a glass of water and check in with your energy level.",
        target_emotions=("neutral",),
        target_sentiments=("neutral", "positive", "negative"),
    ),
    CatalogItem(
        catalog_id="support-human-care",
        title="Consider Connecting With Human Support",
        description=(
            "If you are going through intense distress or feeling overwhelmed for an extended "
            "period, you do not have to carry it alone. Reaching out to a trusted person, campus "
            "or workplace support service, or a qualified professional can provide real human care. "
            "If you are in immediate crisis, please contact local emergency services or a crisis "
            "helpline (such as 988 in the US/Canada or findahelpline.com internationally)."
        ),
        category="human_support",
        optional_action="Reach out to a trusted person, counselor, or local support helpline.",
        target_emotions=("sadness", "fear", "anger"),
        target_sentiments=("negative",),
        min_intensity="high",
    ),
)

CATALOG_BY_ID: dict[str, CatalogItem] = {item.catalog_id: item for item in RECOMMENDATION_CATALOG}

