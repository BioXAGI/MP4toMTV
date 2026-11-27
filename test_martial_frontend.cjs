const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('action-transfer/martial.html','utf8'),js=html.split('<script>')[1].split('</script>')[0];
const element=()=>({value:'',textContent:'',hidden:false,disabled:false,dataset:{},attrs:{},replaceChildren(...c){this.children=c},getAttribute(k){return this.attrs[k]},removeAttribute(k){delete this.attrs[k]},set src(v){this.attrs.src=v},get src(){return this.attrs.src}});
const els=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(x=>[x[1],element()]));
for(const [k,v] of Object.entries({preset:'wushu_v5',people:'single',prompt:'Preserve the red robe and tied hair. Perform a controlled kick.',strength:'.5',steps:'20',seed:'42',resolution:'512x288'}))els[k].value=v;
const storage=new Map([['actionTransferForm','unchanged transfer draft'],['actionTransferJob','old-transfer']]);let missing=true,offline=false,jobs=[],calls=[],pending={},gate=null;
const context=vm.createContext({console,URLSearchParams,Date,Math,JSON,Promise,encodeURIComponent,document:{getElementById:k=>els[k],createElement:element},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},crypto:{randomUUID:()=> 'a'.repeat(32)},setInterval:()=>0,fetch:async(path,opts={})=>{
 calls.push({path,opts});if(offline)throw Error('offline');let d;
 if(path==='/api/state')d={token:'t',jobs};
 else if(path.startsWith('/api/martial/preflight'))d={ready:!missing,error:missing?'Missing installed model: wushu adapter':''};
 else if(path==='/api/martial/drafts/green-armored-corrected')d={parameters:{image:'green',preset:'wushu_v5',people:'single',prompt:'Preserve the green armor and long black beard.',strength:.5,steps:20,seed:42,width:1280,height:736}};
 else if(path==='/api/asset/green')d={id:'green',name:'green.png',width:1456,height:816};
 else if(path==='/api/import')d=await new Promise((resolve,reject)=>pending[JSON.parse(opts.body).path]={resolve,reject});
 else if(path==='/api/run'){if(gate)await gate;d={id:'job',state:'queued',parameters:{pipeline:'martial',preset:'wushu_v5',strength:.5,frames:124,seed:42},created:1};jobs=[d];}
 else throw Error('Unexpected request '+path);return {ok:true,json:async()=>d};
}});
const run=s=>vm.runInContext(s,context),settle=()=>new Promise(r=>setImmediate(r));
(async()=>{run(js);await settle();await settle();assert.equal(els.run.disabled,true);assert.match(els.requirements.textContent,/Missing installed/);
 run("showImage({id:'image',name:'user.png',width:1584,height:752})");assert.equal(els.run.disabled,true);
 const originalDraft=storage.get('martialArtsForm');const runCount=calls.filter(x=>x.path==='/api/run').length;await els.loadCorrectedDraft.onclick();assert.equal(run('image.id'),'green');assert.equal(els.resolution.value,'1280x736');assert.match(els.prompt.value,/green armor/);assert.equal(JSON.stringify(JSON.parse(storage.get('martialArtsDraftBackups'))[0].draft),originalDraft);assert.equal(calls.filter(x=>x.path==='/api/run').length,runCount);els.restoreDraft.onclick();assert.equal(storage.get('martialArtsForm'),originalDraft);assert.equal(JSON.parse(storage.get('martialArtsDraftBackups')).length,2);
 const prompt=els.prompt.value;
 const beforeRuns=calls.filter(x=>x.path==='/api/run').length;
 for(const size of ['1024x576','1280x736']){els.resolution.value=size;els.resolution.oninput();assert.equal(els.prompt.value,prompt);assert.equal(JSON.parse(storage.get('martialArtsForm')).resolution,size);}
 assert.equal(calls.filter(x=>x.path==='/api/run').length,beforeRuns,'Tier changes must never submit');
els.preset.value='kungfu_4500';els.preset.oninput();await settle();assert.equal(els.prompt.value,prompt);assert.match(els.fullPrompt.value,/^kungfu combat,/);
 els.people.value='two';els.people.oninput();assert.match(els.fullPrompt.value,/Exactly two/);assert.equal(storage.get('actionTransferForm'),'unchanged transfer draft');assert.equal(storage.get('actionTransferJob'),'old-transfer');
 missing=false;await run('check()');assert.equal(els.run.disabled,false);
 // Out-of-order imports cannot replace the latest selection; failure clears persistence.
 els.imagePath.value='old';const old=run('load()');els.imagePath.value='new';const newer=run('load()');pending.new.resolve({id:'new',name:'new.png',width:512,height:288});await newer;pending.old.resolve({id:'old',name:'old.png',width:512,height:288});await old;assert.equal(run('image.id'),'new');
 els.imagePath.value='bad';const bad=run('load()');pending.bad.reject(Error('Unsupported image'));await bad;assert.equal(JSON.parse(storage.get('martialArtsForm')).image,null);assert.equal(els.run.disabled,true);
 run("showImage({id:'image',name:'user.png',width:512,height:288})");offline=true;await run('check()');assert.equal(els.run.disabled,true);offline=false;await run('check()');
 jobs=[{id:'transfer',state:'running',parameters:{mode:'human'}}];await run('poll()');assert.equal(els.run.disabled,true);assert.equal(els.cancel.hidden,false);assert.equal(run('current'),null); // no unrelated job adopted
 jobs=[];await run('poll()');let release;gate=new Promise(r=>release=r);const first=els.run.onclick();await els.run.onclick();assert.equal(calls.filter(x=>x.path==='/api/run').length,1);release();await first;
 const body=JSON.parse(calls.find(x=>x.path==='/api/run').opts.body);assert.equal(body.width,1280);assert.equal(body.height,736);assert.equal(body.pipeline,'martial');assert.equal(body.video,undefined);assert.equal(body.prompt,prompt);assert.equal(body.preset,'kungfu_4500');
 console.log('PASS: missing/offline gating, independent persistence, preset prompt preservation, performer composition, import race/failure, global job lock, duplicate Run and exact martial payload.');
})().catch(e=>{console.error(e);process.exit(1)});
