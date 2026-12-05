"""
User Preferences for Smart Notifications

Each user can configure:
  - threshold: minimum relevance score to receive a notification (0.0-1.0)
  - enabled: whether smart notifications are on at all
  - delivery_mode: "immediate" | "daily" | "weekly" | "off"
  - digest_time: "HH:MM" in user's timezone (for daily/weekly)
  - digest_day: "monday" | "tuesday" | ... (for weekly)
  - timezone: IANA timezone name (e.g., "America/New_York")
  - slack_enabled: whether to send to Slack
"""

import json
import logging
from typing import Any, Dict, Optional
from forge_api import storage

logger = logging.getLogger()


VALID_DELIVERY_MODES = {"immediate", "daily", "weekly", "off"}
VALID_DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}

DEFAULT_PREFERENCES = {
    "threshold": 0.5,
    "enabled": True,
    "slack_enabled": False,
    "delivery_mode": "immediate",      # 🆕
    "digest_time": "09:00",            # 🆕
    "digest_day": "monday",            # 🆕
    "timezone": "UTC",                 # 🆕
}


def get_user_preferences(user_id: str) -> Dict[str, Any]:
    """Returns the user's smart notification preferences."""
    key = f"smart_notif_prefs_{user_id}"
    raw = storage.get(key)
    if not raw:
        return DEFAULT_PREFERENCES.copy()
    try:
        prefs = json.loads(raw)
        merged = DEFAULT_PREFERENCES.copy()
        merged.update(prefs)
        return merged
    except json.JSONDecodeError:
        return DEFAULT_PREFERENCES.copy()


def set_user_preferences(
    user_id: str,
    threshold: Optional[float] = None,
    enabled: Optional[bool] = None,
    slack_enabled: Optional[bool] = None,
    delivery_mode: Optional[str] = None,     # 🆕
    digest_time: Optional[str] = None,       # 🆕
    digest_day: Optional[str] = None,        # 🆕
    timezone: Optional[str] = None,          # 🆕
) -> Dict[str, Any]:
    """Updates the user's smart notification preferences."""
    current = get_user_preferences(user_id)

    if threshold is not None:
        if not (0.0 <= threshold <= 1.0):
            raise ValueError("Threshold must be between 0.0 and 1.0")
        current["threshold"] = round(threshold, 2)

    if enabled is not None:
        current["enabled"] = bool(enabled)

    if slack_enabled is not None:
        current["slack_enabled"] = bool(slack_enabled)

    # 🆕 Digest settings
    if delivery_mode is not None:
        if delivery_mode not in VALID_DELIVERY_MODES:
            raise ValueError(f"delivery_mode must be one of {VALID_DELIVERY_MODES}")
        current["delivery_mode"] = delivery_mode

    if digest_time is not None:
        # Validate HH:MM format
        try:
            h, m = map(int, digest_time.split(":"))
            if not (0 <= h <= 23 and 0 <= m <= 59):
                raise ValueError()
            current["digest_time"] = f"{h:02d}:{m:02d}"
        except (ValueError, TypeError):
            raise ValueError("digest_time must be in HH:MM format")

    if digest_day is not None:
        if digest_day.lower() not in VALID_DAYS:
            raise ValueError(f"digest_day must be one of {VALID_DAYS}")
        current["digest_day"] = digest_day.lower()

    if timezone is not None:
        # Basic validation — must be a non-empty string
        # Full IANA validation happens at delivery time
        if not timezone or not isinstance(timezone, str):
            raise ValueError("timezone must be a non-empty string")
        current["timezone"] = timezone

    key = f"smart_notif_prefs_{user_id}"
    storage.set(key, json.dumps(current))

    logger.info(f"Updated smart notification preferences for {user_id}: {current}")
    return current


def apply_preset(user_id: str, preset_name: str) -> Dict[str, Any]:
    """Applies a preset preference level (only affects threshold)."""
    presets = {
        "low": {"threshold": 0.7},
        "medium": {"threshold": 0.5},
        "high": {"threshold": 0.3},
    }
    if preset_name not in presets:
        raise ValueError(f"Unknown preset: {preset_name}. Valid: {list(presets.keys())}")
    return set_user_preferences(user_id, **presets[preset_name])


PRESETS = {
    "low": {"threshold": 0.7, "description": "Only notify for high-impact changes"},
    "medium": {"threshold": 0.5, "description": "Balanced — notify for meaningful changes"},
    "high": {"threshold": 0.3, "description": "Notify for most changes (may be noisy)"},
}