"""Deterministic campaign, script, storyboard and caption planning for Media Studio.

This module creates reviewable creative plans only. It does not render, upload,
publish, invent evidence, or assert unverified product/brand claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Iterable


class CampaignPlanError(ValueError):
    """A campaign brief or creative plan is invalid."""


class PlatformFormat(str, Enum):
    REELS = "reels"
    TIKTOK = "tiktok"
    YOUTUBE_SHORTS = "youtube_shorts"
    WEBSITE_LANDSCAPE = "website_landscape"
    SQUARE_SOCIAL = "square_social"


@dataclass(frozen=True)
class VerifiedClaim:
    claim_id: str
    text: str
    evidence_ref: str

    def __post_init__(self) -> None:
        _identifier(self.claim_id, "claim_id")
        _bounded(self.text, "claim text", 500)
        _bounded(self.evidence_ref, "claim evidence reference", 512)


@dataclass(frozen=True)
class ScriptSegment:
    segment_id: str
    start_seconds: int
    end_seconds: int
    narration: str
    on_screen_text: str = ""
    claim_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.segment_id, "segment_id")
        if type(self.start_seconds) is not int or type(self.end_seconds) is not int:
            raise CampaignPlanError("Script timings must be integer seconds.")
        if self.start_seconds < 0 or self.end_seconds <= self.start_seconds:
            raise CampaignPlanError("Script segment timing must have a positive duration.")
        _bounded(self.narration, "narration", 1200)
        if not isinstance(self.on_screen_text, str) or len(self.on_screen_text) > 240:
            raise CampaignPlanError("on_screen_text must contain at most 240 characters.")
        if not isinstance(self.claim_ids, tuple) or len(self.claim_ids) > 20:
            raise CampaignPlanError("claim_ids must be a tuple of at most 20 IDs.")
        if len(self.claim_ids) != len(set(self.claim_ids)):
            raise CampaignPlanError("Claim IDs in a segment must be unique.")
        for claim_id in self.claim_ids:
            _identifier(claim_id, "claim_id")


@dataclass(frozen=True)
class StoryboardShot:
    shot_id: str
    start_seconds: int
    end_seconds: int
    visual_direction: str
    asset_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.shot_id, "shot_id")
        if type(self.start_seconds) is not int or type(self.end_seconds) is not int:
            raise CampaignPlanError("Shot timings must be integer seconds.")
        if self.start_seconds < 0 or self.end_seconds <= self.start_seconds:
            raise CampaignPlanError("Shot timing must have a positive duration.")
        _bounded(self.visual_direction, "visual_direction", 1000)
        if not isinstance(self.asset_ids, tuple) or len(self.asset_ids) > 30:
            raise CampaignPlanError("asset_ids must be a tuple of at most 30 IDs.")
        if len(self.asset_ids) != len(set(self.asset_ids)):
            raise CampaignPlanError("Asset IDs in a shot must be unique.")
        for asset_id in self.asset_ids:
            _identifier(asset_id, "asset_id")


@dataclass(frozen=True)
class CampaignBrief:
    campaign_id: str
    brand: str
    objective: str
    audience: str
    call_to_action: str
    duration_seconds: int
    platform: PlatformFormat
    claims: tuple[VerifiedClaim, ...] = ()
    assets: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.campaign_id, "campaign_id")
        _bounded(self.brand, "brand", 120)
        _bounded(self.objective, "objective", 500)
        _bounded(self.audience, "audience", 300)
        _bounded(self.call_to_action, "call_to_action", 240)
        if not isinstance(self.platform, PlatformFormat):
            raise CampaignPlanError("A supported platform format is required.")
        if type(self.duration_seconds) is not int or not 5 <= self.duration_seconds <= 180:
            raise CampaignPlanError("Campaign duration must be from 5 to 180 seconds.")
        if not isinstance(self.claims, tuple) or len(self.claims) > 30:
            raise CampaignPlanError("claims must be a tuple of at most 30 items.")
        if any(not isinstance(item, VerifiedClaim) for item in self.claims):
            raise CampaignPlanError("Every claim must include its evidence reference.")
        claim_ids = [item.claim_id for item in self.claims]
        if len(claim_ids) != len(set(claim_ids)):
            raise CampaignPlanError("Claim IDs must be unique.")
        if not isinstance(self.assets, tuple) or len(self.assets) > 100:
            raise CampaignPlanError("assets must be a tuple of at most 100 IDs.")
        if len(self.assets) != len(set(self.assets)):
            raise CampaignPlanError("Campaign asset IDs must be unique.")
        for asset_id in self.assets:
            _identifier(asset_id, "asset_id")


@dataclass(frozen=True)
class CampaignPlan:
    campaign_id: str
    brand: str
    platform: PlatformFormat
    aspect_ratio: str
    duration_seconds: int
    script: tuple[ScriptSegment, ...]
    storyboard: tuple[StoryboardShot, ...]
    caption_text: str
    claim_evidence: tuple[tuple[str, str], ...]
    review_required: bool = True
    render_enabled: bool = False
    publish_enabled: bool = False


def build_campaign_plan(
    brief: CampaignBrief,
    *,
    script: Iterable[ScriptSegment],
    storyboard: Iterable[StoryboardShot],
    caption_text: str,
) -> CampaignPlan:
    """Validate and package a human-reviewable campaign plan; never execute it."""
    if not isinstance(brief, CampaignBrief):
        raise CampaignPlanError("A CampaignBrief is required.")
    script_items = tuple(script)
    shot_items = tuple(storyboard)
    if not script_items or len(script_items) > 40:
        raise CampaignPlanError("A campaign needs 1-40 script segments.")
    if not shot_items or len(shot_items) > 60:
        raise CampaignPlanError("A campaign needs 1-60 storyboard shots.")
    if any(not isinstance(item, ScriptSegment) for item in script_items):
        raise CampaignPlanError("Every script item must be a ScriptSegment.")
    if any(not isinstance(item, StoryboardShot) for item in shot_items):
        raise CampaignPlanError("Every storyboard item must be a StoryboardShot.")
    if not isinstance(caption_text, str) or len(caption_text) > 2200:
        raise CampaignPlanError("caption_text must contain at most 2200 characters.")
    if not caption_text.strip():
        raise CampaignPlanError("caption_text is required.")

    _validate_timeline(
        [(item.start_seconds, item.end_seconds) for item in script_items],
        brief.duration_seconds, "script",
    )
    _validate_timeline(
        [(item.start_seconds, item.end_seconds) for item in shot_items],
        brief.duration_seconds, "storyboard",
    )
    claim_map = {item.claim_id: item for item in brief.claims}
    for segment in script_items:
        for claim_id in segment.claim_ids:
            if claim_id not in claim_map:
                raise CampaignPlanError(
                    f"Script segment {segment.segment_id} references an unverified claim."
                )
    allowed_assets = set(brief.assets)
    for shot in shot_items:
        if any(asset_id not in allowed_assets for asset_id in shot.asset_ids):
            raise CampaignPlanError(
                f"Storyboard shot {shot.shot_id} references an asset outside the campaign."
            )

    aspect = {
        PlatformFormat.REELS: "9:16",
        PlatformFormat.TIKTOK: "9:16",
        PlatformFormat.YOUTUBE_SHORTS: "9:16",
        PlatformFormat.WEBSITE_LANDSCAPE: "16:9",
        PlatformFormat.SQUARE_SOCIAL: "1:1",
    }[brief.platform]
    return CampaignPlan(
        campaign_id=brief.campaign_id,
        brand=brief.brand,
        platform=brief.platform,
        aspect_ratio=aspect,
        duration_seconds=brief.duration_seconds,
        script=script_items,
        storyboard=shot_items,
        caption_text=caption_text.strip(),
        claim_evidence=tuple((item.claim_id, item.evidence_ref) for item in brief.claims),
        review_required=True,
        render_enabled=False,
        publish_enabled=False,
    )


def _validate_timeline(
    intervals: list[tuple[int, int]], duration: int, label: str
) -> None:
    ordered = sorted(intervals)
    previous_end = 0
    for start, end in ordered:
        if end > duration:
            raise CampaignPlanError(f"{label} timing exceeds campaign duration.")
        if start < previous_end:
            raise CampaignPlanError(f"{label} timings must not overlap.")
        previous_end = end


def _identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", value):
        raise CampaignPlanError(f"{field} must be 1-128 safe characters.")


def _bounded(value: str, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise CampaignPlanError(f"{field} must contain 1-{limit} characters.")
    return value.strip()
