"""Deterministic, non-executing project and render planning for Professor Media Studio.

This foundation records creative intent and checks asset rights before a render
plan can be produced. It does not invoke codecs, models, uploaders, or external
services; execution belongs to separately authorised worker adapters.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Iterable


class MediaStudioError(ValueError):
    """A media project, asset, or render request is invalid."""


class MediaKind(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"
    GRAPHIC = "graphic"
    VOICEOVER = "voiceover"
    MUSIC = "music"


class RightsStatus(str, Enum):
    ORIGINAL = "original"
    OWNED = "owned"
    LICENSED = "licensed"
    PUBLIC_DOMAIN = "public_domain"
    UNKNOWN = "unknown"


class AspectRatio(str, Enum):
    VERTICAL_9_16 = "9:16"
    LANDSCAPE_16_9 = "16:9"
    SQUARE_1_1 = "1:1"


@dataclass(frozen=True)
class MediaAsset:
    asset_id: str
    kind: MediaKind
    filename: str
    rights: RightsStatus
    rights_evidence_ref: str | None = None
    attribution: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.asset_id, "asset_id")
        if not isinstance(self.kind, MediaKind):
            raise MediaStudioError("kind must be a MediaKind.")
        if not isinstance(self.rights, RightsStatus):
            raise MediaStudioError("rights must be a RightsStatus.")
        if not isinstance(self.filename, str) or not self.filename.strip() or len(self.filename) > 240:
            raise MediaStudioError("filename must contain 1-240 characters.")
        if any(ord(char) < 32 for char in self.filename):
            raise MediaStudioError("filename contains control characters.")
        if self.filename in {".", ".."} or "/" in self.filename or chr(92) in self.filename:
            raise MediaStudioError("filename must be a name, not a filesystem path.")
        if self.rights_evidence_ref is not None:
            _bounded(self.rights_evidence_ref, "rights_evidence_ref", 512)
        if self.attribution is not None:
            _bounded(self.attribution, "attribution", 500)


@dataclass(frozen=True)
class MediaProject:
    project_id: str
    title: str
    brand: str
    brief: str
    assets: tuple[MediaAsset, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.project_id, "project_id")
        for value, field, limit in (
            (self.title, "title", 160),
            (self.brand, "brand", 120),
            (self.brief, "brief", 4000),
        ):
            _bounded(value, field, limit)
        if not isinstance(self.assets, tuple) or len(self.assets) > 250:
            raise MediaStudioError("assets must be a tuple containing at most 250 items.")
        if any(not isinstance(item, MediaAsset) for item in self.assets):
            raise MediaStudioError("Every project asset must be a MediaAsset.")
        ids = [item.asset_id for item in self.assets]
        if len(ids) != len(set(ids)):
            raise MediaStudioError("Asset IDs must be unique within a project.")


@dataclass(frozen=True)
class RenderProfile:
    aspect_ratio: AspectRatio
    duration_seconds: int
    resolution: str = "1080p"
    container: str = "mp4"

    def __post_init__(self) -> None:
        if not isinstance(self.aspect_ratio, AspectRatio):
            raise MediaStudioError("A supported aspect ratio is required.")
        if type(self.duration_seconds) is not int or not 1 <= self.duration_seconds <= 600:
            raise MediaStudioError("duration_seconds must be an integer from 1 to 600.")
        if self.resolution not in {"720p", "1080p", "4k"}:
            raise MediaStudioError("resolution must be 720p, 1080p, or 4k.")
        if self.container not in {"mp4", "webm", "wav", "mp3"}:
            raise MediaStudioError("Unsupported output container.")


@dataclass(frozen=True)
class MediaRenderPlan:
    project_id: str
    brand: str
    profile: RenderProfile
    asset_ids: tuple[str, ...]
    required_tools: tuple[str, ...]
    execution_enabled: bool = False


def create_render_plan(
    project: MediaProject,
    profile: RenderProfile,
    *,
    selected_asset_ids: Iterable[str] | None = None,
) -> MediaRenderPlan:
    """Validate asset selection/rights and return a plan without executing it."""
    if not isinstance(project, MediaProject) or not isinstance(profile, RenderProfile):
        raise MediaStudioError("A MediaProject and RenderProfile are required.")
    by_id = {asset.asset_id: asset for asset in project.assets}
    selected = tuple(by_id) if selected_asset_ids is None else tuple(selected_asset_ids)
    if not selected or len(selected) > 250 or len(selected) != len(set(selected)):
        raise MediaStudioError("Select 1-250 unique project asset IDs.")
    if any(not isinstance(item, str) or item not in by_id for item in selected):
        raise MediaStudioError("Every selected asset must belong to this project.")
    for asset_id in selected:
        asset = by_id[asset_id]
        if asset.rights is RightsStatus.UNKNOWN:
            raise MediaStudioError(f"Asset {asset_id} has unverified usage rights.")
        if asset.rights is RightsStatus.LICENSED and not asset.rights_evidence_ref:
            raise MediaStudioError(f"Licensed asset {asset_id} requires a rights evidence reference.")
        if asset.rights is RightsStatus.PUBLIC_DOMAIN and not asset.rights_evidence_ref:
            raise MediaStudioError(f"Public-domain asset {asset_id} requires a provenance reference.")
    kinds = {by_id[item].kind for item in selected}
    tools = ["ffmpeg"]
    if MediaKind.GRAPHIC in kinds or MediaKind.IMAGE in kinds:
        tools.append("gimp-or-inkscape")
    if MediaKind.AUDIO in kinds or MediaKind.MUSIC in kinds or MediaKind.VOICEOVER in kinds:
        tools.append("audacity-or-ardour")
    if MediaKind.VIDEO in kinds:
        tools.append("kdenlive-or-blender")
    return MediaRenderPlan(
        project_id=project.project_id,
        brand=project.brand,
        profile=profile,
        asset_ids=selected,
        required_tools=tuple(tools),
        execution_enabled=False,
    )


def _identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", value):
        raise MediaStudioError(f"{field} must be 1-128 safe characters.")


def _bounded(value: str, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise MediaStudioError(f"{field} must contain 1-{limit} characters.")
    return value.strip()
