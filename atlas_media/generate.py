import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import List, Optional

import struct
import zlib

from .audio import collect_media_assets, download_file
from .video import synthesize_voice

OUTPUT_DIR = Path(os.getenv("ATLAS_MEDIA_OUTPUT_DIR", "./output"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _resolve_output_path(output_path: Optional[str], default_name: str) -> Path:
    """Keep generated files inside the configured media output directory."""
    root = OUTPUT_DIR.resolve()
    candidate = (root / default_name) if output_path is None else Path(output_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("Output path must remain inside the configured media output directory")
    if resolved == root:
        raise ValueError("Output path must name a file inside the media output directory")
    return resolved


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def _local_placeholder(prompt: str, output_path: Path) -> str:
    """Create a deterministic PNG fallback using only Python standard-library modules."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 1280, 720
    rows = []
    for y in range(height):
        blend = y / max(height - 1, 1)
        red, green, blue = int(18 + 30 * blend), int(32 + 42 * blend), int(58 + 65 * blend)
        row = bytearray([0])
        for x in range(width):
            edge = 70 <= x < width - 70 and 70 <= y < height - 70 and (
                x < 73 or x >= width - 73 or y < 73 or y >= height - 73
            )
            row.extend((190, 205, 225) if edge else (red, green, blue))
        rows.append(bytes(row))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (
        bytes((137, 80, 78, 71, 13, 10, 26, 10))
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(b"".join(rows), level=6))
        + _png_chunk(b"IEND", b"")
    )
    output_path.write_bytes(png)
    return str(output_path)


def generate_image_from_prompt(prompt: str, output_path: Optional[str] = None) -> str:
    if not prompt or not prompt.strip():
        raise ValueError("Prompt is required")
    target = _resolve_output_path(output_path, f"atlas-image-{uuid.uuid4().hex[:10]}.png")
    target.parent.mkdir(parents=True, exist_ok=True)

    # Try a public image source first; always retain a local fallback.
    try:
        assets = collect_media_assets(prompt.strip(), image_limit=1, video_limit=0)
        images = assets.get("images", [])
        if images:
            url = images[0].get("image_url") or images[0].get("thumb_url")
            if url:
                return download_file(url, str(target))
    except Exception:
        pass
    return _local_placeholder(prompt.strip(), target)


def create_video_from_images(
    image_paths: List[str],
    output_path: str,
    duration_per_image: float = 3.0,
    audio_path: Optional[str] = None,
) -> str:
    if not image_paths:
        raise ValueError("No images supplied for video generation")
    if not _ffmpeg_available():
        raise RuntimeError("ffmpeg is required to create video output")
    final_path = _resolve_output_path(output_path, f"atlas-video-{uuid.uuid4().hex[:10]}.mp4")
    final_path.parent.mkdir(parents=True, exist_ok=True)
    concat_file = OUTPUT_DIR / f"concat-{uuid.uuid4().hex[:10]}.txt"
    clip_paths = []
    try:
        for idx, image in enumerate(image_paths):
            clip = OUTPUT_DIR / f"clip-{uuid.uuid4().hex[:10]}-{idx}.mp4"
            command = [
                "ffmpeg", "-y", "-loop", "1", "-i", str(image),
                "-t", str(duration_per_image),
                "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
                "-pix_fmt", "yuv420p", "-c:v", "libx264", str(clip),
            ]
            subprocess.run(command, check=True, capture_output=True)
            clip_paths.append(clip)
        with concat_file.open("w", encoding="utf-8") as handle:
            for clip in clip_paths:
                handle.write(f"file '{clip.as_posix()}'\n")
        command = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file)]
        if audio_path and Path(audio_path).exists():
            command += ["-i", str(audio_path), "-shortest"]
        command += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        if audio_path and Path(audio_path).exists():
            command += ["-c:a", "aac"]
        command += [str(final_path)]
        subprocess.run(command, check=True, capture_output=True)
        return str(final_path)
    finally:
        concat_file.unlink(missing_ok=True)
        for clip in clip_paths:
            clip.unlink(missing_ok=True)


def generate_video_from_prompt(
    prompt: str,
    output_path: Optional[str] = None,
    narration: Optional[str] = None,
) -> str:
    if not prompt or not prompt.strip():
        raise ValueError("Prompt is required")
    image_path = generate_image_from_prompt(prompt)
    audio_path = None
    if narration and narration.strip():
        audio_path = str(OUTPUT_DIR / f"atlas-voice-{uuid.uuid4().hex[:10]}.mp3")
        synthesize_voice(narration.strip(), audio_path)
    target = str(_resolve_output_path(output_path, f"atlas-video-{uuid.uuid4().hex[:10]}.mp4"))
    return create_video_from_images([image_path], target, audio_path=audio_path)
