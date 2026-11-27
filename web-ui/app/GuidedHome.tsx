"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import "./guided.css";
import Link from "next/link";
import Image from "next/image";
import CreativePanel from "./CreativePanel";

type Info = {production_hold?:string;folder:string;audio:string[];images:string[];lyrics:string[];captions:string[];manifests:string[];notices:string[];styles:string[];missing_tools:string[]};
type Shot = {id:string;state:string;output_hash:string;error?:string};
type Job = {production_hold?:string;id:string;folder:string;mode:string;state:string;error?:string;output?:string;output_hash?:string;attempts?:number;shots?:Shot[];approved?:number;total?:number};
const api = "/api/bridge/guided/";
async function request<T = unknown>(path:string, body?:object): Promise<T> {
  const response=await fetch(api+path,{method:body?"POST":"GET",headers:body?{"Content-Type":"application/json"}:undefined,body:body?JSON.stringify(body):undefined,cache:"no-store"});
  if(response.status>=500)throw new Error("The local production service is not reachable. Saved jobs are preserved; reconnect before trying again.");
  if(!response.headers.get("content-type")?.includes("application/json"))throw new Error("The guided service is not active on this bridge yet. Use the tested preview or activate the updated bridge after production is safe.");
  const data=await response.json() as T & {error?:string};if(!response.ok)throw new Error(data.error||"The local bridge could not complete this action.");return data;
}
const labels:Record<string,string>={queued:"Waiting to start",approved:"Approved plan · waiting for media",rendering:"Rendering your still-image MV",submitting:"Confirming submission",uncertain:"Submission needs recovery · do not start again",visual_hold:"Visual review needed",technical_hold:"Technical check needs attention",final_review:"Your preview is ready for review",media_approved:"Visual review approved",assembly_hold:"Assembly needs attention",assembling:"Assembling approved clips",completed:"Ready in your finished folder",finished:"Ready in your finished folder",failed:"Production stopped · see the reason below",interrupted:"Worker stopped · resume safely",input_hold:"An approved input changed",collection_hold:"Output download needs attention",rejected:"Workflow needs correction",generated:"Checking the generated video"};
const one=(values:string[])=>values.length===1?values[0]:"";
export default function GuidedHome({onAdvanced}:{onAdvanced:()=>void}) {
  const [pastedPath,setPastedPath]=useState("");
  const [creativeReady,setCreativeReady]=useState(false);
  const [folders,setFolders]=useState<string[]>([]),[folder,setFolder]=useState(""),[info,setInfo]=useState<Info|null>(null),[mode,setMode]=useState("still");
  const [audio,setAudio]=useState(""),[image,setImage]=useState(""),[lyrics,setLyrics]=useState(""),[captions,setCaptions]=useState(""),[manifest,setManifest]=useState(""),[style,setStyle]=useState("neon-particles");
  const [jobs,setJobs]=useState<Job[]>([]),[selected,setSelected]=useState(""),[reviewer,setReviewer]=useState(""),[reviewed,setReviewed]=useState(false),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState(""),[gpu,setGpu]=useState(false),[preview,setPreview]=useState("");
  const [reviewShot,setReviewShot]=useState<Shot|null>(null),[outputReviewed,setOutputReviewed]=useState(false);
  const inFlight=useRef(false),generation=useRef(0);
  const job=jobs.find(j=>j.id===selected);
  const loadFolders=useCallback(async()=>{try{const data=await request<{projects:string[];gpu_enabled:boolean}>("projects");setFolders(data.projects);setGpu(data.gpu_enabled);setError("");}catch(e){setError("The guided bridge is unavailable. "+(e as Error).message);}},[]);
  useEffect(()=>{void loadFolders();},[loadFolders]);
  const loadJobs=useCallback(async(name:string)=>{const current=generation.current;const data=await request<{jobs:Job[]}>("jobs?folder="+encodeURIComponent(name));if(current===generation.current)setJobs(data.jobs);},[]);
  useEffect(()=>{if(!folder)return;const timer=setInterval(()=>{void loadJobs(folder).catch(e=>setError("Progress connection lost. Your job may still be running. Reconnect before retrying. "+e.message));},3000);return()=>clearInterval(timer);},[folder,loadJobs]);
  async function chooseFolder(name:string){const current=++generation.current;setFolder("");setInfo(null);setCreativeReady(false);setJobs([]);setSelected("");setConfirm(false);setReviewed(false);setPreview("");setError("");setNotice("");if(!name)return;
    try{const data:Info=await request<Info>("project?folder="+encodeURIComponent(name));if(current!==generation.current)return;setInfo(data);setFolder(data.folder);setFolders(old=>old.includes(data.folder)?old:[...old,data.folder]);setPastedPath(data.folder);setAudio(one(data.audio));setImage(one(data.images));setLyrics(one(data.lyrics));setCaptions(one(data.captions));setManifest(one(data.manifests));await loadJobs(data.folder);}catch(e){if(current===generation.current)setError((e as Error).message);}}
  async function action(fn:()=>Promise<void>){if(inFlight.current)return;inFlight.current=true;setBusy(true);setError("");setNotice("");try{await fn();}catch(e){setError((e as Error).message);}finally{inFlight.current=false;setBusy(false);}}
  function changed(setter:(v:string)=>void,value:string){setter(value);setReviewed(false);setConfirm(false);}
  const asset=(name:string)=>api+"asset?folder="+encodeURIComponent(folder)+"&name="+encodeURIComponent(name);
  const stillReady=!!(audio&&(image||creativeReady)&&lyrics&&captions.endsWith(".srt"));
  const nativeReady=!!(audio&&manifest&&gpu);
  const ready=!!info&&!info.production_hold&&!info.missing_tools.length&&(mode==="still"?stillReady:nativeReady);
  async function start(){await action(async()=>{const result=await request<Job>("start",{folder,mode,audio,image,lyrics,captions,manifest,style,reviewer,reviewed,creative:creativeReady&&mode==="still"});setSelected(result.id);setJobs(old=>[result,...old.filter(j=>j.id!==result.id)]);setConfirm(false);setNotice("Production request saved. Repeated clicks use the same approved input version.");});}
  async function approve(){if(!job)return;await action(async()=>{await request("approve",{id:job.id,shot:reviewShot?.id,sha256:reviewShot?.output_hash||job.output_hash,reviewer,reviewed:outputReviewed});setOutputReviewed(false);setReviewShot(null);await loadJobs(folder);setNotice("Your review was saved for this exact video version.");});}
  const select=(label:string,value:string,values:string[],setter:(v:string)=>void)=><label className="g-field">{label}<select aria-label={label} value={value} onChange={e=>changed(setter,e.target.value)}><option value="">{values.length?"Choose a file…":"No matching file found"}</option>{values.map(x=><option key={x}>{x}</option>)}</select></label>;
  return <main className="guided">
    <header className="g-header"><Link href="/" aria-label="MP4MTV home"><b>MP4<span>MTV</span></b></Link><span>YOUR LOCAL MUSIC VIDEO WORKSHOP</span><Link href="/actions">Action library</Link><button onClick={onAdvanced}>Professional workspace ↗</button></header>
    <section className="g-hero"><div><span className="g-eyebrow">LESS SETUP. MORE MUSIC.</span><h1>Your song.<br/><em>Your next music video.</em></h1><p>Choose a song folder, keep the visuals you approved, and make a video. We’ll stop whenever your review is needed.</p></div><div className="g-note"><span>LOCAL & IN YOUR CONTROL</span><strong>Pick → Make → Review</strong><p>Original files stay untouched.<br/>No publishing. No surprise AI calls.</p></div></section>
    {error&&<div role="alert" className="g-alert"><strong>Let’s fix this first</strong><p>{error}</p><button onClick={()=>void action(async()=>{await loadFolders();if(folder){await chooseFolder(folder);}})}>Reconnect / refresh</button></div>}
    {notice&&<p role="status" className="g-notice">{notice}</p>}
    <div className="g-layout"><section className="g-panel"><div className="g-step"><span>01</span><div><h2>Choose your song folder</h2><p>Audio, lyrics and images are discovered together.</p></div></div>
      <label className="g-field">Song folder<select aria-label="Song folder" value={folder} onChange={e=>void chooseFolder(e.target.value)}><option value="">Choose a folder…</option>{folders.map(x=><option key={x}>{x}</option>)}</select></label>
      <label className="g-field">Or paste a song folder path<input aria-label="Song folder path" value={pastedPath} onChange={e=>setPastedPath(e.target.value)} placeholder="Full path or nested folder inside MP4MTV/input"/></label><button disabled={!pastedPath.trim()||busy} onClick={()=>void chooseFolder(pastedPath)}>Open folder path</button>
      <div className="g-inline"><small>Folders and subfolders inside MP4MTV / input</small><button onClick={()=>void loadFolders()}>Refresh folders</button></div>
      {info&&<><div className="g-counts"><span>{info.audio.length} recordings</span><span>{info.lyrics.length} lyric files</span><span>{info.images.length} images</span></div>
        {info.notices.map(n=><p key={n} className="g-explain">{n}</p>)}
        {select("Song recording",audio,info.audio,setAudio)}{audio&&<audio aria-label="Selected song recording" controls preload="metadata" src={asset(audio)}/>}
        {select("Lyric text",lyrics,info.lyrics,setLyrics)}<CreativePanel key={folder} folder={folder} audio={audio} lyrics={lyrics} images={info.images} onReady={setCreativeReady} onAdvanced={onAdvanced}/>
        <div className="g-step g-divider"><span>03</span><div><h2>Choose how it moves</h2><p>Reuse your images or your approved native-video plan.</p></div></div>
        <div className="g-modes"><button aria-pressed={mode==="still"} onClick={()=>changed(setMode,"still")}><b>Still-image MV</b><span>Your artwork + music + reviewed lyrics</span></button><button aria-pressed={mode==="native"} onClick={()=>changed(setMode,"native")}><b>Native-video MV</b><span>Approved AI shots + visual review</span></button></div>
        {mode==="still"?<><div className="g-grid">{!creativeReady&&select("Approved image",image,info.images,setImage)}{creativeReady&&<p className="g-notice">Using your complete approved shot-image sequence.</p>}{select("Reviewed timed captions",captions,info.captions,setCaptions)}{select("Still-image style",style,info.styles,setStyle)}</div>
          {image&&<figure className="g-art"><Image unoptimized width={1280} height={720} src={asset(image)} alt="Selected artwork to reuse without identity or outfit changes"/><figcaption>Reused as-is. Approve the character, outfit and composition below.</figcaption></figure>}
          {captions&&<a href={asset(captions)} target="_blank" rel="noreferrer">Open timed captions for review ↗</a>}
          {!stillReady&&<p className="g-explain">To render: choose a recording, image, lyric text and a reviewed SRT. Untimed lyrics alone are not ready to render.</p>}
        </>:<>{select("Approved native-video plan",manifest,info.manifests,setManifest)}<p className="g-explain">Characters, outfits, styles and shot order stay locked to this approved plan. Change them in the professional workflow and approve a new version.</p>{!gpu&&<p className="g-hold">Native production is paused until the current production owner hands over the GPU. This page will not queue a competing batch.</p>}{!manifest&&<button onClick={onAdvanced}>Prepare a native plan in Advanced ↗</button>}</>}
        {info.missing_tools.length>0&&<p className="g-hold">Missing local prerequisites: {info.missing_tools.join(", ")}. Production cannot start yet.</p>}
        <div className="g-step g-divider"><span>04</span><div><h2>Review, then start</h2><p>Save one input version. Continue safely after a disconnect.</p></div></div>
        <label className="g-field">Reviewer name<input aria-label="Reviewer name" value={reviewer} onChange={e=>setReviewer(e.target.value)} placeholder="Your name"/></label>
        <label className="g-check"><input type="checkbox" checked={reviewed} onChange={e=>setReviewed(e.target.checked)}/>I reviewed the recording, caption timing, and selected visual identity/outfit. {mode==="native"&&"The native plan and GPU handoff are approved."}</label>
        {!confirm?<button className="g-primary" disabled={!ready||!reviewed||!reviewer.trim()||busy} onClick={()=>setConfirm(true)}>Start production →</button>:<div className="g-confirm"><strong>Make this {mode==="still"?"still-image":"native-video"} MV?</strong><p>{folder} · {audio}<br/>Your originals will be preserved. A new input version creates a separate result.</p><button className="g-primary" disabled={busy} onClick={()=>void start()}>{busy?"Saving request…":"Confirm and start"}</button><button disabled={busy} onClick={()=>setConfirm(false)}>Cancel / back to choices</button></div>}
      </>}
      <details className="g-advanced"><summary>Advanced · existing professional tools</summary><p>Storyboards, character and costume registries, model/workflow controls, subtitle timing and existing projects remain in the professional workspace. No existing settings are changed by switching views.</p><button onClick={onAdvanced}>Open professional workspace</button></details>
    </section><aside className="g-panel g-progress"><span className="g-eyebrow">YOUR PRODUCTION</span><h2>Pick up where you left off.</h2>
      {!folder?<p>Choose a folder to see its guided jobs.</p>:!jobs.length?<p>No guided production yet. Existing legacy batches are kept separate and are never adopted automatically.</p>:<><label className="g-field">Saved production<select aria-label="Saved production" value={selected} onChange={e=>{setSelected(e.target.value);setPreview("");setReviewShot(null);setOutputReviewed(false);}}><option value="">Choose a saved production…</option>{jobs.map(j=><option value={j.id} key={j.id}>{j.mode==="still"?"Still-image":"Native"} · {labels[j.state]||j.state} · {j.id.slice(-8)}</option>)}</select></label></>}
      {job&&<><div className="g-status" role="status"><span>{job.mode==="still"?"STILL-IMAGE MV":"NATIVE-VIDEO MV"}</span><h3>{labels[job.state]||job.state}</h3>{job.total!==undefined&&<p>{job.approved} of {job.total} clips visually approved</p>}</div>{job.production_hold&&<p role="status" className="g-hold">{job.production_hold}</p>}{job.error&&<p role="alert" className="g-hold">{job.error}</p>}
        {job.shots?.map(shot=><article key={shot.id} className="g-shot"><b>{shot.id}</b><p>{labels[shot.state]||shot.state}</p>{shot.error&&<small>{shot.error}</small>}{shot.output_hash&&<button onClick={()=>{setPreview(api+"media?id="+encodeURIComponent(job.id)+"&shot="+encodeURIComponent(shot.id));setReviewShot(shot);setOutputReviewed(false);}}>Preview / review this shot</button>}</article>)}
        {job.output&&<button onClick={()=>{setPreview(api+"media?id="+encodeURIComponent(job.id));setReviewShot(null);setOutputReviewed(false);}}>Preview video</button>}
        {!['completed','finished','final_review'].includes(job.state)&&<button disabled={busy||!!job.production_hold} onClick={()=>void action(async()=>{await request("resume",{id:job.id});await loadJobs(folder);setNotice("Recovery requested. Existing submissions are reconciled; uncertain jobs are never blindly resubmitted.");})}>Resume / reconcile</button>}
        {preview&&<div className="g-preview"><video aria-label="Production preview" src={preview} controls preload="metadata"/><button onClick={()=>{setPreview("");setReviewShot(null);setOutputReviewed(false);}}>Close preview / back</button></div>}
        {preview&&(job.state==="final_review"||reviewShot?.state==="visual_hold")&&<div className="g-review"><h3>Your review is required</h3><p>Check identity, anatomy, outfit, caption timing{reviewShot?" and the seam with the preceding shot":" and framing"}. Technical checks cannot approve these for you.</p><label className="g-check"><input type="checkbox" checked={outputReviewed} onChange={e=>setOutputReviewed(e.target.checked)}/>I inspected this exact video and approve these checks.</label><button disabled={!outputReviewed||!reviewer.trim()||busy} onClick={()=>void approve()}>Approve this video version</button><small>Enter your reviewer name in step 4. Closing this panel leaves the hold in place.</small></div>}
        {['completed','finished'].includes(job.state)&&<button className="g-primary" disabled={busy} onClick={()=>void action(async()=>{const data=await request<{message:string}>("open",{id:job.id});setNotice(data.message);})}>Open finished folder ↗</button>}
        <small className="g-id">Version: {job.id}</small>
      </>}
      <div className="g-help"><b>Safe to leave this page.</b><p>The worker runs locally. Reopen this folder and choose the saved production to check progress or resume. Uncertain submissions and unreviewed clips remain held.</p></div>
    </aside></div><footer>MP4MTV · Local creation, deliberate review.</footer>
  </main>;
}
