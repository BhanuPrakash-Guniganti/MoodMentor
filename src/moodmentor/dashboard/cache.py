"""User-scoped, mutation-aware Streamlit caching helpers for read-only API calls."""

from __future__ import annotations

import hashlib
from threading import Lock
from typing import TYPE_CHECKING, Any

import streamlit as st

if TYPE_CHECKING:
    from moodmentor.dashboard.api_client import MoodMentorApiClient

_EPOCH_LOCK = Lock()
_USER_EPOCHS: dict[str, int] = {}
_GLOBAL_ADMIN_EPOCH = 0
_GLOBAL_EPOCH = 0


def get_user_cache_scope(token: str | None) -> str:
    """Return a non-reversible per-token cache scope identifier (never exposes raw JWT)."""
    if not token:
        return "anon"
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]


def _get_epochs(scope: str, *, is_admin: bool) -> tuple[int, int]:
    with _EPOCH_LOCK:
        user_ep = _GLOBAL_ADMIN_EPOCH if is_admin else _USER_EPOCHS.get(scope, 0)
        return user_ep, _GLOBAL_EPOCH


def invalidate_user_cache(token: str | None) -> None:
    """Invalidate cached dashboard reads for this user and Admin analytics after mutations."""
    global _GLOBAL_ADMIN_EPOCH
    scope = get_user_cache_scope(token)
    with _EPOCH_LOCK:
        _USER_EPOCHS[scope] = _USER_EPOCHS.get(scope, 0) + 1
        _GLOBAL_ADMIN_EPOCH += 1
        if len(_USER_EPOCHS) > 256:
            _USER_EPOCHS.clear()


def invalidate_admin_cache(*, clear_user_views: bool = False) -> None:
    """Invalidate Admin caches (and optionally User caches when shared catalog/status changes)."""
    global _GLOBAL_ADMIN_EPOCH, _GLOBAL_EPOCH
    with _EPOCH_LOCK:
        _GLOBAL_ADMIN_EPOCH += 1
        if clear_user_views:
            _GLOBAL_EPOCH += 1


@st.cache_data(ttl=20, show_spinner=False)
def _cached_get_20(
    scope_hash: str,
    scope_epoch: int,
    global_epoch: int,
    base_url: str,
    path: str,
    params_items: tuple[tuple[str, Any], ...],
    _client: MoodMentorApiClient,
) -> Any:
    del scope_hash, scope_epoch, global_epoch, base_url
    params_dict = dict(params_items) if params_items else None
    return _client._request("GET", path, params=params_dict)


@st.cache_data(ttl=30, show_spinner=False)
def _cached_get_30(
    scope_hash: str,
    scope_epoch: int,
    global_epoch: int,
    base_url: str,
    path: str,
    params_items: tuple[tuple[str, Any], ...],
    _client: MoodMentorApiClient,
) -> Any:
    del scope_hash, scope_epoch, global_epoch, base_url
    params_dict = dict(params_items) if params_items else None
    return _client._request("GET", path, params=params_dict)


def cached_api_get(
    client: MoodMentorApiClient,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    ttl: int = 20,
    is_admin: bool = False,
) -> Any:
    """Fetch a read-only GET endpoint through a strictly user-scoped short-TTL cache."""
    scope = get_user_cache_scope(client.token)
    scope_ep, global_ep = _get_epochs(scope, is_admin=is_admin)
    clean_items = tuple(
        sorted(
            (str(k), v)
            for k, v in (params or {}).items()
            if v is not None and v != ""
        )
    )
    fn = _cached_get_30 if ttl >= 30 else _cached_get_20
    return fn(
        scope,
        scope_ep,
        global_ep,
        client.base_url,
        path,
        clean_items,
        client,
    )
