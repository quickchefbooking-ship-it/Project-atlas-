import pytest

from atlas_engine.professor_media_campaigns import (
    CampaignBrief, CampaignPlanError, PlatformFormat, ScriptSegment,
    StoryboardShot, VerifiedClaim, build_campaign_plan,
)


def brief(**overrides):
    values = dict(
        campaign_id="qc-awareness-01",
        brand="QuickChef",
        objective="Introduce the chef booking service.",
        audience="People looking to book a chef.",
        call_to_action="Explore QuickChef.",
        duration_seconds=30,
        platform=PlatformFormat.REELS,
        claims=(VerifiedClaim("claim-booking", "Explore chef booking options.", "approved-copy-01"),),
        assets=("logo-approved", "chef-footage-approved"),
    )
    values.update(overrides)
    return CampaignBrief(**values)


def make_plan(b=None, **overrides):
    b = b or brief()
    script = overrides.get("script", (
        ScriptSegment("intro", 0, 8, "Looking for a chef?", "Find your next chef."),
        ScriptSegment("service", 8, 22, "Explore chef booking options.", "Discover QuickChef.", ("claim-booking",)),
        ScriptSegment("close", 22, 30, "Explore QuickChef today.", "Explore QuickChef"),
    ))
    shots = overrides.get("storyboard", (
        StoryboardShot("opening", 0, 8, "Approved brand opener.", ("logo-approved",)),
        StoryboardShot("middle", 8, 22, "Use approved chef footage.", ("chef-footage-approved",)),
        StoryboardShot("end-card", 22, 30, "Show approved logo and call to action.", ("logo-approved",)),
    ))
    return build_campaign_plan(
        b, script=script, storyboard=shots,
        caption_text=overrides.get("caption_text", "Explore QuickChef."),
    )


def test_quickchef_reels_plan_is_review_only_and_vertical():
    plan = make_plan()
    assert plan.brand == "QuickChef"
    assert plan.aspect_ratio == "9:16"
    assert plan.duration_seconds == 30
    assert plan.review_required is True
    assert plan.render_enabled is False
    assert plan.publish_enabled is False
    assert plan.claim_evidence == (("claim-booking", "approved-copy-01"),)


def test_platform_format_sets_landscape_and_square():
    landscape = make_plan(brief(platform=PlatformFormat.WEBSITE_LANDSCAPE))
    square = make_plan(brief(platform=PlatformFormat.SQUARE_SOCIAL))
    assert landscape.aspect_ratio == "16:9"
    assert square.aspect_ratio == "1:1"


def test_script_cannot_reference_unverified_claim():
    with pytest.raises(CampaignPlanError, match="unverified claim"):
        make_plan(script=(
            ScriptSegment("bad", 0, 30, "Guaranteed results.", claim_ids=("not-approved",)),
        ))


def test_storyboard_cannot_reference_asset_outside_campaign():
    with pytest.raises(CampaignPlanError, match="outside the campaign"):
        make_plan(storyboard=(
            StoryboardShot("bad", 0, 30, "Use an unapproved image.", ("unknown-image",)),
        ))


def test_timelines_cannot_overlap_or_exceed_duration():
    with pytest.raises(CampaignPlanError, match="must not overlap"):
        make_plan(script=(
            ScriptSegment("one", 0, 16, "First segment."),
            ScriptSegment("two", 15, 30, "Second segment."),
        ))
    with pytest.raises(CampaignPlanError, match="exceeds campaign duration"):
        make_plan(storyboard=(
            StoryboardShot("late", 0, 31, "Too long."),
        ))


def test_empty_caption_is_rejected():
    with pytest.raises(CampaignPlanError, match="caption_text is required"):
        make_plan(caption_text=" ")
