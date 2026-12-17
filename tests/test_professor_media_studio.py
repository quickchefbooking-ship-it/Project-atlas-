import pytest

from atlas_engine.professor_media_studio import (
    AspectRatio, MediaAsset, MediaKind, MediaProject, MediaStudioError,
    RenderProfile, RightsStatus, create_render_plan,
)


def asset(asset_id, kind, rights=RightsStatus.ORIGINAL, evidence=None):
    return MediaAsset(asset_id, kind, asset_id + ".mp4", rights, evidence)


def project(*assets):
    return MediaProject("quickchef-launch", "QuickChef launch", "QuickChef",
                        "Promotional campaign assets.", tuple(assets))


def test_quickchef_vertical_promo_plan_is_non_executing_and_selects_tools():
    p = project(
        asset("chef-footage", MediaKind.VIDEO),
        asset("logo", MediaKind.GRAPHIC),
        asset("voice", MediaKind.VOICEOVER),
        asset("music-bed", MediaKind.MUSIC),
    )
    plan = create_render_plan(
        p, RenderProfile(AspectRatio.VERTICAL_9_16, 30)
    )
    assert plan.brand == "QuickChef"
    assert plan.profile.aspect_ratio is AspectRatio.VERTICAL_9_16
    assert set(plan.required_tools) == {
        "ffmpeg", "gimp-or-inkscape", "audacity-or-ardour", "kdenlive-or-blender"
    }
    assert plan.execution_enabled is False


def test_unknown_rights_block_render_plan():
    p = project(asset("music", MediaKind.MUSIC, RightsStatus.UNKNOWN))
    with pytest.raises(MediaStudioError, match="unverified usage rights"):
        create_render_plan(p, RenderProfile(AspectRatio.SQUARE_1_1, 15))


def test_licensed_and_public_domain_assets_need_provenance():
    for status in (RightsStatus.LICENSED, RightsStatus.PUBLIC_DOMAIN):
        p = project(asset("asset", MediaKind.AUDIO, status))
        with pytest.raises(MediaStudioError, match="evidence reference|provenance reference"):
            create_render_plan(p, RenderProfile(AspectRatio.LANDSCAPE_16_9, 20))


def test_asset_selection_cannot_escape_project_or_duplicate_ids():
    p = project(asset("owned", MediaKind.IMAGE))
    profile = RenderProfile(AspectRatio.VERTICAL_9_16, 20)
    with pytest.raises(MediaStudioError, match="belong to this project"):
        create_render_plan(p, profile, selected_asset_ids=["other"])
    with pytest.raises(MediaStudioError, match="unique"):
        create_render_plan(p, profile, selected_asset_ids=["owned", "owned"])


def test_project_rejects_duplicate_asset_ids():
    with pytest.raises(MediaStudioError, match="unique"):
        project(asset("same", MediaKind.IMAGE), asset("same", MediaKind.VIDEO))


def test_render_profile_rejects_unbounded_duration():
    with pytest.raises(MediaStudioError):
        RenderProfile(AspectRatio.VERTICAL_9_16, 601)


@pytest.mark.parametrize("filename", ["../outside.mp4", "folder/clip.mp4", r"folder\\clip.mp4", ".", ".."])
def test_media_asset_rejects_filesystem_paths_as_filenames(filename):
    with pytest.raises(MediaStudioError, match="filesystem path"):
        MediaAsset(
            "unsafe-file", MediaKind.VIDEO, filename, RightsStatus.ORIGINAL
        )


def test_media_asset_accepts_a_plain_filename():
    item = MediaAsset(
        "safe-file", MediaKind.VIDEO, "chef-profile.mp4", RightsStatus.ORIGINAL
    )
    assert item.filename == "chef-profile.mp4"
