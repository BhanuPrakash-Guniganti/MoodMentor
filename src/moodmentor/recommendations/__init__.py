"""Personalized, optional well-being recommendation package."""

from moodmentor.recommendations.recommendation_catalog import (
    CATALOG_BY_ID,
    RECOMMENDATION_CATALOG,
    CatalogItem,
    RecommendationCategory,
)
from moodmentor.recommendations.recommendation_engine import (
    RECOMMENDATION_DISCLAIMER,
    RecommendationInput,
    RecommendationOutput,
    generate_recommendations,
)

__all__ = [
    "CATALOG_BY_ID",
    "RECOMMENDATION_CATALOG",
    "RECOMMENDATION_DISCLAIMER",
    "CatalogItem",
    "RecommendationCategory",
    "RecommendationInput",
    "RecommendationOutput",
    "generate_recommendations",
]

