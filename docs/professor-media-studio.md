# Professor Media Studio — architecture and delivery plan

## Mission

A first-party AtlasOnePro production centre for short-form and long-form video,
audio, music, graphics, brand assets, campaign planning, editing and export.
QuickChef is the first production brand and the acceptance-test use case.

## Product areas

1. **Studio dashboard** — projects, drafts, render queue, recent exports and
   storage/worker health.
2. **Campaign desk** — brief, audience, offer, call to action, channels,
   campaign calendar and approval status.
3. **Video workshop** — storyboard, shot list, captions, aspect-ratio variants,
   timeline/edit decision list, preview and export.
4. **Music and sound desk** — licensed/original music catalogue, voice-over,
   sound effects, audio cleanup, mixing and loudness checks.
5. **Graphics desk** — logos, thumbnails, posters, lower thirds, social tiles
   and reusable brand templates.
6. **Asset library** — searchable media, versions, metadata, provenance,
   consent/releases, licence evidence, attribution and retention.
7. **Publishing pack** — platform-specific title, description, caption,
   thumbnail, subtitles and export files. Publishing remains a separate,
   explicitly approved action.

## Free-first production stack

Use local/open-source tools behind replaceable adapters:
- FFmpeg for media probing, transcoding, audio/video assembly and subtitles.
- Kdenlive or Blender for timeline/video editing and compositing.
- Audacity or Ardour for audio recording, editing and mixing.
- GIMP and Inkscape for raster/vector graphics.
- Local storage with generated thumbnails and metadata indexing.

Optional local generative models may be evaluated later, but must run on the
user-controlled host, be disabled by default, and pass model, hardware,
licensing and output-quality checks. No paid model API is required or assumed.
Do not silently substitute a hosted paid generator.

## QuickChef first campaign

Create reusable templates for:
- 15-second vertical chef/customer booking awareness clip.
- 30-second vertical chef profile / trust-building clip.
- 30-second horizontal website explainer.
- Square social announcement.
- Story/reel cut-downs with captions and safe-area-aware text.

Each campaign begins with an approved brief and brand assets. The workflow is:
brief → script → storyboard/shot list → asset selection → rights check →
edit decision list → preview → human review → export pack. Never invent
customer testimonials, chef credentials, ratings, availability or results.
Use only supplied/verified QuickChef claims and approved images/releases.

## Core safety and rights rules

- Unknown rights block render planning; licensed/public-domain assets require
  evidence/provenance references.
- Store asset origin, creator, licence, attribution, consent/release and expiry.
- Do not train or fine-tune on customer/chef media without explicit permission.
- Keep music rights separate from video rights; platform music libraries may
  not permit reuse outside their platform.
- Protect private client media with tenant and owner boundaries.
- Keep draft generation separate from publishing. No auto-posting, external
  uploads, paid services or public release without explicit approval.
- No executable worker is enabled by the planning foundation.

## Delivery stages

A. Project/asset/rights manifest and deterministic render planning (this PR).
B. Tenant-scoped asset library, upload limits, metadata, versioning and access.
C. Storyboard/script/campaign data model and QuickChef brand templates.
D. Local FFmpeg worker adapter with sandboxing, quotas, timeouts and job ledger.
E. Preview UI, captions/subtitles and export presets.
F. Audio workstation integration and rights-aware music catalogue.
G. Human approval workflow, publishing integrations and audit trail.

## Acceptance criteria

- A QuickChef 9:16 campaign can be planned from verified project assets.
- Unknown or unprovenanced licensed assets are blocked.
- Render plans are deterministic and non-executing until a separately reviewed
  worker exists.
- Tenant isolation, owner permissions, auditability, file-size limits, malware
  checks, retention and cancellation are tested before uploads or workers go live.
- A human reviews every public-facing export before publication.
