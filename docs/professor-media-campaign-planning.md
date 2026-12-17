# Professor Media Studio — campaign planning

This layer follows the rights-aware render-planning foundation. It turns an approved
campaign brief into a deterministic script, storyboard and caption package.

## Supported outputs

- Reels, TikTok and YouTube Shorts: vertical 9:16.
- Website explainer: landscape 16:9.
- Square social post: 1:1.
- Bounded campaign length: 5–180 seconds.
- Timed narration/on-screen text segments and non-overlapping storyboard shots.
- Caption copy and explicit claim-to-evidence references.

## Claim and asset controls

A script segment may reference only a claim supplied in the campaign brief. Every
claim requires an evidence reference; the planner does not decide that evidence is
true or sufficient. Human review must confirm the source and wording before use.
Storyboard shots may reference only assets listed on that campaign. Asset rights
are separately checked by the Media Studio asset/render planning layer.

The initial QuickChef campaign can use neutral, factual copy such as inviting a
viewer to explore the service. Claims about chef numbers, qualifications, reviews,
prices, availability, geographic coverage, customer outcomes or guarantees must
not be added unless supported by approved evidence.

## Execution boundary

Every returned plan requires review. Rendering and publishing remain disabled.
This module does not call FFmpeg, create files, upload content, post to social
platforms, or contact customers. Captions are draft copy, not a publication action.

## Acceptance checks

- Valid 30-second QuickChef vertical campaign can be planned.
- Platform format determines the expected aspect ratio.
- Unverified claim references are rejected.
- Assets outside the campaign are rejected.
- Overlapping or out-of-range timelines are rejected.
- Render and publish flags remain false.
