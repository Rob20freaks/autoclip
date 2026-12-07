"""ChatGPT-friendly MCP Apps UI and one-step YouTube workflow."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from backend.mcp_server import apps_extension, server, start_quick_output

RESOURCE_URI = "ui://autoclip/create-clips-v1.html"

APP_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AutoClip</title>
<style>
:root{color-scheme:light dark;font:14px system-ui,sans-serif}
*{box-sizing:border-box}body{margin:0;padding:18px;background:transparent;color:var(--color,#e8eaf2)}
.panel{max-width:720px;margin:auto;border:1px solid #7775;border-radius:18px;padding:20px;background:color-mix(in srgb,Canvas 94%,#777 6%)}
h1{font-size:22px;margin:0 0 6px}.muted{opacity:.72}.field{display:grid;gap:7px;margin:18px 0}
input{width:100%;padding:12px;border:1px solid #8888;border-radius:10px;background:Canvas;color:CanvasText;font:inherit}
button{border:0;border-radius:10px;padding:12px 16px;background:#7257e8;color:white;font:inherit;font-weight:700;cursor:pointer}
button:disabled{opacity:.55;cursor:wait}.meta{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}
.pill{border:1px solid #8887;border-radius:999px;padding:5px 9px;font-size:12px}
.status{white-space:pre-wrap;overflow-wrap:anywhere;margin-top:16px;padding:12px;border-radius:10px;background:#8881;min-height:48px}
.outputs{display:grid;gap:8px;margin-top:12px}.output{border:1px solid #8885;border-radius:10px;padding:10px}
small{opacity:.7}
</style>
</head>
<body>
<main class="panel">
  <h1>AutoClip</h1>
  <div class="muted">Turn a long YouTube video into ready-to-review vertical clips.</div>
  <div class="meta"><span class="pill">60–90 seconds</span><span class="pill">9:16 vertical</span><span class="pill">Shorts · TikTok · Reels</span><span class="pill">Automatic captions</span></div>
  <form id="form">
    <label class="field">YouTube URL
      <input id="url" type="url" required placeholder="https://www.youtube.com/watch?v=..." autocomplete="url">
    </label>
    <label class="field">Maximum number of clips
      <input id="count" type="number" min="1" max="10" value="5">
    </label>
    <button id="submit" type="submit">Create clips automatically</button>
  </form>
  <div id="status" class="status" role="status">Connect to AutoClip, then enter a YouTube URL.</div>
  <div id="outputs" class="outputs"></div>
  <small>AutoClip prepares files and captions; it does not publish to social platforms automatically.</small>
</main>
<script type="module">
import { App } from "https://esm.sh/@modelcontextprotocol/ext-apps@1.1.2";
const app = new App({name:"AutoClip",version:"1.0.0"},{},{autoResize:true});
const form=document.getElementById("form"),urlInput=document.getElementById("url");
const countInput=document.getElementById("count"),submit=document.getElementById("submit");
const statusEl=document.getElementById("status"),outputsEl=document.getElementById("outputs");
const downloadBase="https://autoclip-mcp-production.up.railway.app";
let busy=false;
function payload(result){
  if(result?.structuredContent)return result.structuredContent;
  const text=result?.content?.find(x=>x.type==="text")?.text||"";
  try{return JSON.parse(text)}catch{return {message:text,isError:result?.isError}}
}
function showStatus(value){statusEl.textContent=typeof value==="string"?value:JSON.stringify(value,null,2)}
function renderOutputs(rows,projectId){
  outputsEl.replaceChildren();
  for(const [i,row] of (rows||[]).entries()){
    const card=document.createElement("div");card.className="output";
    const title=document.createElement("strong");title.textContent=row.post?.title||row.result?.title||("Clip "+(i+1));
    const details=document.createElement("div");details.className="muted";
    details.textContent=[row.status,row.video_path?"MP4 ready":null,row.kit_path?"Publish kit ready":null].filter(Boolean).join(" · ");
    card.append(title,details);
    const links=document.createElement("div");links.className="meta";
    for(const kind of ["video","cover","kit"]){
      if(!row[({video:"video_path",cover:"cover_path",kit:"kit_path"})[kind]])continue;
      const a=document.createElement("a");
      a.href=downloadBase+"/api/jobs/"+encodeURIComponent(projectId)+"/files/"+kind+"/"+i;
      a.target="_blank";a.rel="noopener noreferrer";a.textContent="Download "+kind;
      a.style.color="inherit";a.style.textDecoration="underline";a.style.marginRight="10px";
      links.append(a);
    }
    card.append(links);outputsEl.append(card);
  }
}
async function call(name,args){
  const result=await app.callServerTool({name,arguments:args});
  if(result?.isError)throw new Error(result.content?.map(x=>x.text||"").join("\n")||"Tool call failed");
  return payload(result);
}
async function run(url,count){
  busy=true;submit.disabled=true;outputsEl.replaceChildren();
  try{
    showStatus("Starting automatic highlight selection…");
    const started=await call("create_youtube_clips",{youtube_url:url,max_clips:count});
    if(!started.ok)throw new Error(started.error||"Could not start the job");
    const projectId=started.project_id;
    showStatus("Job "+projectId+" started. Finding highlights, transcribing and rendering vertical clips…");
    while(true){
      await new Promise(resolve=>setTimeout(resolve,5000));
      const state=await call("get_quick_output_status",{project_id:projectId,export_kits:true});
      const progress=state.progress??state.analysis?.percent??0;
      showStatus("Job "+projectId+"\nStatus: "+state.status+"\nStage: "+(state.stage||state.phase||"working")+"\nProgress: "+progress+"%");
      if(state.outputs)renderOutputs(state.outputs,projectId);
      if(["completed","partial","failed","cancelled","interrupted"].includes(state.status)){
        showStatus("Job "+projectId+"\nStatus: "+state.status+"\n"+(state.error||"Processing finished. Review the generated clips before publishing."));
        break;
      }
    }
  }catch(error){showStatus("AutoClip error: "+error.message)}
  finally{busy=false;submit.disabled=false}
}
form.addEventListener("submit",event=>{
  event.preventDefault();
  if(!busy)run(urlInput.value.trim(),Math.max(1,Math.min(10,Number(countInput.value)||5)));
});
app.ontoolinput=({arguments:args})=>{
  if(args?.youtube_url)urlInput.value=args.youtube_url;
  if(args?.max_clips)countInput.value=args.max_clips;
};
app.ontoolresult=result=>{
  const data=payload(result);
  if(data.project_id)showStatus("Job "+data.project_id+" started. Use the app to follow progress.");
  else if(data.message)showStatus(data.message);
};
app.onhostcontextchanged=context=>{
  document.documentElement.dataset.theme=context?.theme||"light";
};
try{
  await app.connect();
  showStatus("Connected. Paste a YouTube URL to create clips.");
}catch(error){
  showStatus("The AutoClip widget must be opened inside an MCP Apps-compatible host. "+error.message);
}
</script>
</body>
</html>"""


def _register_apps_extension() -> None:
    if apps_extension is None:
        return
    from mcp.server.apps import ResourceCsp

    apps_extension.add_html_resource(
        RESOURCE_URI,
        APP_HTML,
        name="autoclip-create-clips",
        title="AutoClip — Create clips",
        description="Submit a YouTube video and follow automatic clip creation.",
        csp=ResourceCsp(resource_domains=["https://esm.sh"]),
        prefers_border=True,
    )


if apps_extension is not None:
    @apps_extension.tool(
        resource_uri=RESOURCE_URI,
        title="Create YouTube clips",
        description=(
            "Use this when the user wants a fully automatic YouTube-to-Shorts workflow. "
            "Creates 60–90 second vertical clips for Shorts, TikTok and Reels."
        ),
    )
    def create_youtube_clips(
        youtube_url: str,
        max_clips: int = 5,
        platforms: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Create vertical short clips from a public YouTube video URL."""
        parsed = urlparse((youtube_url or "").strip())
        host = (parsed.hostname or "").lower()
        allowed = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}
        if parsed.scheme != "https" or host not in allowed or parsed.username or parsed.password:
            return {"ok": False, "error_code": "invalid_input",
                    "error": "Masukkan URL YouTube HTTPS yang valid (youtube.com atau youtu.be)."}
        if not 1 <= int(max_clips) <= 10:
            return {"ok": False, "error_code": "invalid_input", "error": "max_clips harus 1–10."}
        targets = platforms or ["shorts", "tiktok", "reels"]
        instruction = (
            "FULLY AUTOMATIC WORKFLOW. Analyze the complete video and select self-contained moments. "
            "STRICT EDITORIAL DURATION TARGET: each final clip should be 60–90 seconds inclusive; "
            "prefer 65–80 seconds. Reject moments that cannot form a coherent 60–90 second clip. "
            "Preserve lead-in and payoff, avoid mid-sentence cuts, and prioritize a compelling hook. "
            "Automatically transcribe, select highlights, reframe vertically, add readable burned-in "
            "captions, and prepare platform-specific titles, descriptions and tags. Do not publish."
        )
        result = start_quick_output(
            source=youtube_url.strip(),
            platforms=targets,
            instruction=instruction,
            goal="auto",
            max_clips=int(max_clips),
            portrait_layout="auto",
            portrait_style="auto",
        )
        return result
else:
    @server.tool(
        name="create_youtube_clips",
        description="Create 60–90 second vertical clips from a public YouTube URL.",
    )
    def create_youtube_clips(youtube_url: str, max_clips: int = 5,
                             platforms: Optional[List[str]] = None) -> Dict[str, Any]:
        parsed = urlparse((youtube_url or "").strip())
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in {"youtube.com","www.youtube.com","m.youtube.com","youtu.be","www.youtu.be"}:
            return {"ok": False, "error_code": "invalid_input", "error": "URL YouTube HTTPS tidak valid."}
        return start_quick_output(source=youtube_url, platforms=platforms or ["shorts","tiktok","reels"],
                                  instruction="Select coherent 60–90 second moments, add burned-in captions, reframe 9:16. Do not publish.",
                                  goal="auto", max_clips=max_clips, portrait_layout="auto", portrait_style="auto")


def register_app_tools_and_resources() -> None:
    """Attach bindings added after MCPServer construction to its managers."""
    if apps_extension is None:
        return
    for binding in apps_extension.tools():
        server.add_tool(binding.fn, meta=binding.meta, **binding.kwargs)
    for binding in apps_extension.resources():
        server.add_resource(binding.resource)


_register_apps_extension()
register_app_tools_and_resources()
