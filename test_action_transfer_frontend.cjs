// Static UI logic tests with a minimal in-memory DOM. No browser, no real HTTP.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('C:/Users/difen/MP4MTV/action-transfer/index.html','utf8');
const js=html.split('<script>')[1].split('</script>')[0];
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]);
function element(tag='div'){
  return {tag,value:'',textContent:'',hidden:false,disabled:false,dataset:{},children:[],attrs:{},
    replaceChildren(...children){this.children=children},
    getAttribute(k){return this.attrs[k]??null},removeAttribute(k){delete this.attrs[k]},
    set src(v){this.attrs.src=v;this.srcWrites=(this.srcWrites||0)+1},get src(){return this.attrs.src},
  };
}
const els=Object.fromEntries(ids.map(id=>[id,element()]));
Object.assign(els.start,{value:'0'});Object.assign(els.frames,{value:'124'});Object.assign(els.mode,{value:'human'});Object.assign(els.steps,{value:'20'});Object.assign(els.seed,{value:'42'});
Object.assign(els.ref_image_size,{value:'max'});
const storage=new Map();let calls=[],jobList=[],runResponse=null,runGate=null;
let importHandler=null;
const baselinePrompt=JSON.parse(fs.readFileSync('C:/Users/difen/MP4MTV/action-transfer/workflow-api.json','utf8'))['9'].inputs.prompt;
const context=vm.createContext({console,URLSearchParams,Date,JSON,Math,Promise,
 document:{getElementById(id){assert.ok(els[id],'Missing real HTML ID: '+id);return els[id]},createElement:element},
 localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},
 crypto:{randomUUID:()=> 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'},setInterval:()=>0,
 fetch:async(path,options={})=>{calls.push({path,options});let data;
  if(path==='/api/state')data={token:'test-token',jobs:jobList};
  else if(path==='/api/preflight')data={ready:true,running:0,queued:0};
  else if(path==='/api/example-prompt')data={name:'Specific Diaochan example',mode:'human',prompt:baselinePrompt};
  else if(path==='/api/import')data=await importHandler(JSON.parse(options.body));
  else if(path==='/api/run'){if(runGate)await runGate;data=runResponse;}
  else throw Error('Unexpected mock request '+path);
  return {ok:true,json:async()=>data};
 }
});
const evaluate=x=>vm.runInContext(x,context);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
async function main(){
 vm.runInContext(js,context);await settle();await settle();
 assert.equal(els.run.disabled,true);assert.match(els.prompt.value,/gaze/);
 evaluate("showMedia('video',{id:'video-id',name:'dance.mp4',width:910,height:512,duration:17.7});showMedia('image',{id:'image-id',name:'appearance.png',width:512,height:288});");
 assert.equal(els.run.disabled,false);
 assert.equal(els.ref_image_size.value,'max');
 els.mode.value='mannequin';els.mode.onchange();assert.match(els.prompt.value,/body movement and head direction only/);assert.match(els.prompt.value,/do not infer gaze/);
 els.mode.value='human';els.mode.onchange();
 assert.doesNotMatch(els.prompt.value,/red and gold|green chroma-key/,'General default must not hardcode Diaochan');
 els.prompt.value='My detailed target appearance and scene instructions with <Picture 1> and <Video 1>.';els.prompt.oninput();const custom=els.prompt.value;
 els.mode.value='mannequin';els.mode.onchange();assert.equal(els.prompt.value,custom);assert.match(els.promptNotice.textContent,/was kept/);
 assert.equal(JSON.parse(storage.get('actionTransferForm')).prompt,custom);assert.equal(JSON.parse(storage.get('actionTransferForm')).promptEdited,true);
 const imageBeforeExample=evaluate('media.image.id');await els.examplePrompt.onclick();assert.equal(els.prompt.value,baselinePrompt);assert.equal(els.mode.value,'human');assert.equal(evaluate('media.image.id'),imageBeforeExample,'Example must never replace the reference image');
 els.mode.value='mannequin';els.mode.onchange();assert.equal(els.prompt.value,baselinePrompt,'Mode change must preserve explicit example prompt');
 els.resetPrompt.onclick();assert.match(els.prompt.value,/body movement and head direction only/);assert.equal(JSON.parse(storage.get('actionTransferForm')).promptEdited,false);
 els.mode.value='human';els.mode.onchange();
 // Newer selection must win even when an older import completes last.
 const pending={};importHandler=d=>new Promise((resolve,reject)=>pending[d.path]={resolve,reject});
 els.imagePath.value='older.png';const oldLoad=evaluate("load('image')");
 assert.equal(JSON.parse(storage.get('actionTransferForm')).media.image,undefined,'Pending selection must not persist stale image');
 els.imagePath.value='newer.png';const newLoad=evaluate("load('image')");
 pending['newer.png'].resolve({id:'newer-image',name:'newer.png',width:512,height:288});await newLoad;
 pending['older.png'].resolve({id:'older-image',name:'older.png',width:512,height:288});await oldLoad;
 assert.equal(evaluate('media.image.id'),'newer-image');assert.equal(JSON.parse(storage.get('actionTransferForm')).media.image.id,'newer-image');
 els.imagePath.value='missing.png';const failedLoad=evaluate("load('image')");pending['missing.png'].reject(Error('File not found'));await failedLoad;
 assert.equal(JSON.parse(storage.get('actionTransferForm')).media.image,undefined);assert.equal(els.run.disabled,true);
 evaluate("showMedia('image',{id:'image-id',name:'appearance.png',width:512,height:288});");
 runResponse={id:'job-1',state:'preparing',message:'Preparing',parameters:{frames:124,seed:42},created:Date.now()/1000};
 let release;runGate=new Promise(r=>release=r);
 const first=els.run.onclick();const second=els.run.onclick();
 assert.equal(calls.filter(c=>c.path==='/api/run').length,1,'Repeated click must not dispatch twice');assert.equal(els.run.disabled,true);
 release();jobList=[runResponse];await Promise.all([first,second]);await settle();runGate=null;
 const request=JSON.parse(calls.find(c=>c.path==='/api/run').options.body);
 assert.equal(request.frames,'124');assert.equal(request.seed,'42');assert.equal(request.video,'video-id');assert.equal(request.mode,'human');
 assert.equal(request.ref_image_size,'max','Max must be in the real request body');
 assert.equal(storage.get('actionTransferJob'),'job-1');assert.equal(els.run.disabled,true);
 jobList=[{...runResponse,state:'running',prompt_id:'comfy-1',message:'Sampling 4 / 20',progress:{value:4,max:20}}];
 await evaluate('poll()');assert.equal(els.progress.value,4);assert.match(els.jobDetail.textContent,/comfy-1/);
 jobList=[{...runResponse,state:'complete',output:'C:\\result.mp4',message:'Video ready'}];await evaluate('poll()');
 assert.equal(els.result.hidden,false);assert.equal(els.result.src,'/result/job-1/video');assert.equal(els.download.hidden,false);
 const writes=els.result.srcWrites;await evaluate('poll()');assert.equal(els.result.srcWrites,writes,'Polling must not reset playback');
 assert.equal(els.run.disabled,false);assert.equal(els.cancel.hidden,true);
 jobList=[{id:'other-walking',state:'running',parameters:{pipeline:'walking',frames:81,seed:42},created:1},...jobList];await evaluate('poll()');assert.equal(els.run.disabled,true);assert.equal(storage.get('actionTransferJob'),'job-1');assert.equal(els.history.children.length,1);assert.equal(els.result.src,'/result/job-1/video');evaluate('showJob({id:"foreign",state:"running",parameters:{pipeline:"martial"}})');assert.equal(evaluate('current.id'),'job-1');
 assert.match(html,/\[hidden\]\{display:none!important\}/);
 console.log('PASS: static UI defaults including max request, last image selection wins during out-of-order imports, failed import removes stale persistence, example never replaces image, prompt preservation, explicit reset, duplicate lock, request defaults, persisted jobs, progress and output playback preservation.');
}
main().catch(e=>{console.error(e);process.exitCode=1});
