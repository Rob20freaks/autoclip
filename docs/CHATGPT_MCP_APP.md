# AutoClip for ChatGPT (MCP)

This branch adds a remote MCP transport for the existing AutoClip pipeline.

## Defaults

- Input: public HTTPS YouTube URL
- Workflow: automatic highlight selection and rendering
- Clip target: 60–90 seconds (prefer 65–80 seconds)
- Outputs: YouTube Shorts, TikTok, Instagram Reels
- Layout: automatic vertical 9:16 reframing
- Captions and publish-kit metadata: enabled by the existing AutoClip pipeline
- Publishing: never automatic; the tool only prepares files and metadata

## Run locally

Install the repository's dependencies and FFmpeg, then run:

```bash
pip install .
uvicorn backend.mcp_http:app --host 0.0.0.0 --port 8000
```

- Web interface: `http://localhost:8000/`
- Health check: `http://localhost:8000/health`
- MCP Streamable HTTP endpoint: `http://localhost:8000/mcp`

## Railway

Create a Railway service from this repository branch and set the Dockerfile path to `Dockerfile.mcp`. Attach a persistent volume at `/data`. The app listens on port 8000.

AutoClip uses the existing model/provider settings. For production, configure the model provider credentials as Railway secrets and add authentication/rate limits in front of both the web UI and MCP endpoint before making the service publicly accessible.

## MCP tools

- `create_youtube_clips(youtube_url, max_clips=5, platforms=[...])`: one-step automatic workflow.
- `get_quick_output_status(project_id, export_kits=true)`: progress and completed output paths.
- Existing AutoClip MCP tools remain available.

## Duration note

The new high-level tool gives the selection engine an explicit 60–90 second editorial constraint. The underlying AutoClip pipeline still performs AI selection, so outputs must be reviewed before publishing; a hard media-duration validator should be added before production use if exact enforcement is mandatory.
