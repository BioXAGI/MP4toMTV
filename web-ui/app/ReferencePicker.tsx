"use client";
import {useState} from "react";
import Image from "next/image";
type Reference={id:string;kind:string;name:string;version:string;available:boolean;allowed:boolean;reason?:string;description?:string;role?:string};
function Preview({asset}:{asset:Reference}){
 const [state,setState]=useState<"loading"|"ready"|"error">("loading");
 const [attempt,setAttempt]=useState(0);
 return <aside className="g-reference-preview" aria-label="Asset preview">
 <h3>{asset.name}</h3><p>{asset.kind} · {asset.allowed?(asset.kind==="scene"||asset.kind==="pose"?"Reference use only · not identity/outfit approval":asset.kind==="costume"?"Approved costume reference · not an identity assignment":"Approved identity/outfit reference"):"Approval required · view only"}</p>
 <div className="g-reference-picture" aria-busy={asset.available&&state==="loading"}>
 {!asset.available?<p role="status">Local reference image is missing.</p>:<>
 {state==="loading"&&<p role="status">Loading image…</p>}
 {state==="error"&&<div role="alert"><p>Image could not load. Its file or version may have changed.</p><button onClick={()=>{setState("loading");setAttempt(n=>n+1);}}>Retry preview</button></div>}
 <Image key={attempt} unoptimized width={1000} height={1000} src={"/api/bridge/guided/reference-image?id="+encodeURIComponent(asset.id)+"&version="+encodeURIComponent(asset.version)+"&attempt="+attempt} alt={asset.name+" — "+asset.kind+" reference"} style={{display:state==="error"?"none":"block"}} onLoad={()=>setState("ready")} onError={()=>setState("error")}/>
 </>}
 </div><p>{asset.description||"No additional description recorded."}</p><p>{asset.role}</p>{asset.reason&&<p>{asset.reason}</p>}
 <small>Reference: {asset.id}<br/>Version: {asset.version}</small>
 </aside>;
}
export default function ReferencePicker({references,selected,disabled,onToggle}:{references:Reference[];selected:string[];disabled:boolean;onToggle:(id:string,selected:boolean)=>void}){
 const [viewing,setViewing]=useState<string|null>(null);
 const asset=references.find(r=>r.id===viewing);
 return <div className="g-reference-browser"><div className="g-reference-list" aria-label="Reference assets">
 {references.map(r=><div className="g-reference-row" key={r.id} title={!r.available?"Local file missing. Restore the registered image.":!r.allowed?r.reason:disabled?"Selection paused during an active request or project hold.":r.role}>
 <input type="checkbox" aria-label={"Select "+r.name+" ("+r.kind+")"} disabled={disabled||!r.allowed||!r.available} checked={selected.includes(r.id)} onChange={e=>onToggle(r.id,e.target.checked)}/>
 <button type="button" aria-pressed={viewing===r.id} onClick={()=>setViewing(r.id)}><span>{r.kind}: {r.name}</span><small>{r.version.slice(0,12)} · {!r.available?"File missing":r.allowed?(disabled?"Selection paused · active request or project hold":r.kind==="scene"||r.kind==="pose"?"Selectable · reference use only":"Available to select"):"View only · approval required"}</small></button>
 </div>)}
 </div>{asset?<Preview key={asset.id+asset.version} asset={asset}/>:<aside className="g-reference-preview" aria-label="Asset preview"><h3>Preview a reference</h3><p>Click an asset name to see its image here. Use its checkbox to add or remove it from your plan.</p></aside>}</div>;
}
