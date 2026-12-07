"""ChatGPT-friendly high-level tools layered over the existing AutoClip pipeline."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from backend.mcp_server import server, start_quick_output


@server.tool(
    name="create_youtube_clips",
    description=(
        "Fully automatically turn a public YouTube URL into short vertical videos. "
        "Fixed editorial target: every selected clip should be 60–90 seconds. "
        "Creates platform-ready outputs for YouTube Shorts, TikTok, and Instagram Reels. "
        "Returns a project_id; poll get_quick_output_status until completed, then request export_kits=true."
    ),
)
def create_youtube_clips(
    youtube_url: str,
    max_clips: int = 5,
    platforms: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Start the fully automatic YouTube-to-clips workflow.

    Args:
        youtube_url: Public HTTPS YouTube video URL.
        max_clips: Maximum number of clips to create (1–10).
        platforms: Target platform IDs. Defaults to YouTube Shorts, TikTok, and Instagram Reels.
    """
    parsed = urlparse((youtube_url or "").strip())
    host = (parsed.hostname or "").lower()
    allowed = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}
    if parsed.scheme != "https" or host not in allowed or parsed.username or parsed.password:
        return {"ok": False, "error_code": "invalid_input",
                "error": "Masukkan URL YouTube HTTPS yang valid (youtube.com atau youtu.be)."}
    if not 1 <= int(max_clips) <= 10:
        return {"ok": False, "error_code": "invalid_input", "error": "max_clips harus 1–10."}

    # AutoClip's canonical strategy identifiers are shorts, tiktok, and reels.
    targets = platforms or ["shorts", "tiktok", "reels"]
    instruction = (
        "FULLY AUTOMATIC WORKFLOW. Analyze the complete video, find the strongest self-contained "
        "moments, and create no more than the requested number of clips. STRICT DURATION TARGET: "
        "each final clip must be 60 to 90 seconds inclusive; prefer 65–80 seconds. Reject moments "
        "that cannot form a coherent 60–90 second clip. Preserve enough lead-in and payoff, avoid "
        "mid-sentence cuts, prioritize a compelling opening hook and a clear ending. Automatically "
        "transcribe, select highlights, reframe vertically, add readable burned-in captions, and "
        "prepare platform-specific titles, descriptions, and tags. Do not publish automatically."
    )
    return start_quick_output(
        source=youtube_url.strip(),
        platforms=targets,
        instruction=instruction,
        goal="auto",
        max_clips=int(max_clips),
        portrait_layout="auto",
        portrait_style="auto",
    )
