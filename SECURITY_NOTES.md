# Temporary dependency security note — CVE-2026-137940

**Status as of 22 December 2026: OPEN / MITIGATED IN APPLICATION USAGE, NOT PATCHED IN THE PINNED PACKAGE.**

The dependency audit flags `Pillow==13.0.0` for CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9). The defect is in the `ImageMath` integer divide/modulo operations when a signed 32-bit minimum pixel value is divided or reduced modulo -1.

The upstream fix is present in Pillow commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`, but the Pillow 13.1.0 release remains listed as unreleased and scheduled for 2 January 2027. The application must not claim the dependency is patched or pin a version that cannot be installed from the supported package index.

## Current application exposure

The current Atlas media code imports `PIL.Image` and `PIL.ImageDraw` only to create a new local RGB placeholder image, draw text/shapes, and save the result. Repository code does not import or call `PIL.ImageMath`, `ImageMath.lambda_eval`, integer image division, or integer image modulo. Downloaded source images are saved as files and are not opened through Pillow in the image-generation path.

This materially narrows the known CVE path in the current application, but does not remove the vulnerable library from the dependency graph. The dependency audit is intentionally left failing rather than suppressing the finding.

## Required follow-up

1. Recheck the official Pillow release and advisory after 2 January 2027, or earlier if a security release is published.
2. Upgrade to an installable upstream-fixed release and rerun dependency audit, full tests, and media tests.
3. Keep ImageMath and integer pixel arithmetic out of application code unless separately reviewed and tested.
4. Do not treat this temporary usage mitigation as closure of the dependency finding.

References:
- GitHub advisory: https://github.com/advisories/GHSA-rr9w-vmjp-9cg9
- Upstream fix commit: https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08
- Upstream release schedule: https://github.com/python-pillow/Pillow/issues/10276
