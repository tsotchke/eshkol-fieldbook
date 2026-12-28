const examples=@@SNAPSHOTS@@,calibration=@@DERIVATIVES@@;
const shell='<!doctype html>\n'+document.documentElement.outerHTML;
const exact=(o,fields)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===fields.split(' ').length&&fields.split(' ').every(k=>Object.hasOwn(o,k));
const plain=(s,n=80)=>typeof s==='string'&&s===s.trim()&&s.length>0&&s.length<=n&&/^[\x20-\x7e]+$/.test(s);
const valid=x=>typeof x==='number'&&(x===0||(Math.abs(x)>=1e-100&&Math.abs(x)<=1e100));
const format=n=>Number(n.toPrecision(7)).toString();
const equal=(a,b)=>{
  if(a===b)return true;
  if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
  return Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&equal(a[k],b[k]))
};
// Preserve integer tokens until we can check their range. JSON.parse alone
// rounds 9007199254740993 to 9007199254740992 before calling a reviver.
const jsonTokens=/"(?:[^"\\]|\\.)*"|:|-?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?/g;
function checkInteger(t){
  if(/^-?\d+$/.test(t))fail(Number.isSafeInteger(Number(t)),'Integer outside the exact range −9007199254740991 to 9007199254740991.');
}
function encode(data,indent){
  // JSON.stringify can turn a big *float* into a plain integer token.
  // Keep it in scientific notation for both readers. Leave strings alone.
  return JSON.stringify(data,null,indent).replace(jsonTokens,t=>
    /^-?\d+$/.test(t)&&!Number.isSafeInteger(Number(t))?Number(t).toExponential():t)
}
function decode(text){
  let fields=0;
  const data=JSON.parse(text,(key,v)=>{
    if(v&&typeof v==='object'&&!Array.isArray(v))fields+=Object.keys(v).length;
    return v
  });
  const tokens=text.match(jsonTokens)||[];
  fail(fields===tokens.filter(t=>t===':').length,'Duplicate JSON field.');
  for(const t of tokens)if(/^-?\d/.test(t)){
    checkInteger(t);
    if(Number(t)===0)fail(!/[1-9]/.test(t.split(/[eE]/)[0]),'A nonzero value is too small for the numerical engine.')
  }
  return data
}
function validate(doc){
  fail(exact(doc,'schema label cases tensors')&&doc.schema==='eshkol.tensor-run/1'&&plain(doc.label,100),'Expected a named tensor snapshot.');
  const {cases,tensors}=doc;
  fail(Array.isArray(cases)&&cases.length>=1&&cases.length<=64&&new Set(cases).size===cases.length&&cases.every(c=>plain(c)),'Use 1–64 distinct, nonempty case IDs.');
  fail(Array.isArray(tensors)&&tensors.length>=3&&tensors.length<=16,'Use 3–16 tensors.');
  const index=new Map(),kinds=new Set();
  let count=0;
  for(const t of tensors){
    fail(exact(t,'name kind shape dtype values')&&plain(t.name)&&plain(t.dtype,32),'Invalid tensor fields, name or dtype.');
    const {name,kind,shape,values}=t;
    fail(!index.has(name),'Duplicate tensor name.');
    fail(['loss','output','gradient'].includes(kind)&&(name==='loss')===(kind==='loss'),'Include a tensor named loss and name each output and gradient.');
    fail(Array.isArray(shape)&&shape.length>=1&&shape.length<=5&&shape[0]===cases.length&&
      shape.every(v=>Number.isInteger(v)&&v>0&&v<=4096)&&(kind!=='loss'||shape.length===1),'Invalid batch dimension or shape for '+name+'.');
    fail(Array.isArray(values)&&values.length===shape.reduce((a,b)=>a*b,1)&&values.every(valid),'Invalid value or element count for '+name+'.');
    count+=values.length;
    fail(count<=4096,'Limit each snapshot to 4,096 elements.');
    kinds.add(kind);index.set(name,t)
  }
  fail(kinds.size===3,'Include a loss, an output and a gradient.');
  return index
}
function align(a,b,policy){
  const first=validate(a),second=validate(b);
  fail(equal(a.cases,b.cases),'Case IDs and order must match exactly.');
  fail(first.size===second.size,'Different tensor counts.');
  fail(exact(policy,'schema limits')&&policy.schema==='eshkol.tensor-limits/1'&&policy.limits&&
    typeof policy.limits==='object'&&!Array.isArray(policy.limits)&&Object.keys(policy.limits).length===first.size,'Use one policy entry for every tensor.');
  for(const [name,ref] of first){
    const obj=second.get(name);
    fail(obj&&obj.kind===ref.kind&&equal(ref.shape,obj.shape),'Shape, kind or name mismatch for '+name+'.');
    const limit=policy.limits[name];
    fail(Object.hasOwn(policy.limits,name)&&exact(limit,'atol rtol')&&valid(limit.atol)&&valid(limit.rtol)&&
      limit.atol>=0&&limit.rtol>=0&&limit.rtol<=1,'Use a nonnegative absolute limit and a relative fraction from 0 to 1 for '+name+'.')
  }
  return [first,second]
}
function position(shape,i){
  const out=[];
  for(const n of [...shape].reverse()){out.unshift(i%n);i=Math.floor(i/n)}
  return out
}
function literal(n){
  fail(valid(n),'Invalid numeric constant.');
  // Only number tokens and fixed identifiers are inserted into the Eshkol program.
  return n.toExponential(17)
}
function blockSource(left,right,limit,start){
  const vec=(id,values)=>'(define '+id+' (vector '+values.slice(start,start+64).map(literal).join(' ')+'))';
  return ['(define absolute-limit '+literal(limit.atol)+')','(define relative-limit '+literal(limit.rtol)+')',
    vec('reference-values',left.values),vec('candidate-values',right.values),kernel].join('\n')
}
function analyzeRow(cases,left,right,i,row){
  fail(Array.isArray(row)&&row.length===5&&row.every(Number.isFinite),'Incomplete kernel response.');
  const [delta,allowed,flag,flip,loss]=row,index=position(left.shape,i),before=left.values[i],after=right.values[i];
  fail(delta>=0&&allowed>=0&&flag===Number(delta>allowed)&&flip===Number(before*after<0)&&loss===Number(before!==0&&after===0),'Inconsistent kernel flags.');
  return {case:cases[index[0]],index,before,after,delta,allowed,outside:!!flag,flipped:!!flip,lost:!!loss}
}
let version=0,active=null,basePolicy=null,pair=null,selection=0,offset=0;
function reset(status){
  active=null;$('detail').hidden=$('exports').hidden=true;
  $('headline').textContent=status;$('explanation').textContent='';$('error').hidden=true;
  $('verdict').classList.remove('warn');
}
function mode(id){
  for(const button of document.querySelectorAll('nav button')){
    button.classList.toggle('go',button.id===id);
    button.setAttribute('aria-pressed',String(button.id===id))
  }
}
function filesMode(){
  mode('own');
  const supplied=$('limitsFile').files.length>0;
  $('load').textContent=supplied?'Compare with limits':'Compare exactly';
  $('clearLimits').hidden=!supplied;
  $('intro').textContent=supplied?'Compare the two runs against your limits.':'Choose a reference and a candidate. An exact comparison flags every change in the recorded values.'
}
function invalidate(){
  filesMode();
  version++;reset('Inputs changed. Compare both runs again.');
  pair=null;basePolicy=null;$('mainGrid').hidden=true;
}
function runError(e){
  $('headline').textContent='No verdict';$('explanation').textContent='Check the issue above.';
  showError(e)
}
async function compute(left,right,policy,ticket,expected=null,focus=null){
  reset('Checking every element…');
  const [a,b]=align(left,right,policy),tensors=[];
  for(const [name,src] of a){
    const candidate=b.get(name),limit=policy.limits[name],rows=[];
    for(let i=0;i<src.values.length;i+=64){
      if(ticket!==version)return;
      const result=evaluate(blockSource(src,candidate,limit,i));
      fail(result.schema==='eshkol.tensor-block/1'&&Array.isArray(result.rows)&&result.rows.length===Math.min(64,src.values.length-i),'Missing results for '+name+'.');
      for(const row of result.rows)rows.push(analyzeRow(left.cases,src,candidate,rows.length,row));
      if(i+64<src.values.length)await new Promise(resolve=>setTimeout(resolve,0))
    }
    let first=null,worst=null,outside=0;
    for(const [i,r] of rows.entries())if(r.outside){
      outside++;if(first===null)first=i;
      if(worst===null||r.delta-r.allowed>rows[worst].delta-rows[worst].allowed)worst=i
    }
    tensors.push({name,kind:src.kind,shape:src.shape,reference_dtype:src.dtype,candidate_dtype:candidate.dtype,
      status:outside?'review':'pass',outside,first,worst,sign_changes:rows.filter(r=>r.flipped).length,
      lost_to_zero:rows.filter(r=>r.lost).length,rows})
  }
  if(ticket!==version)return;
  const flagged=tensors.filter(t=>t.outside);
  const doc={schema:'eshkol.tensor-check/1',status:flagged.length?'review':'pass',before:left.label,after:right.label,
    cases:left.cases,limits:policy.limits,tensors};
  if(expected)fail(equal(doc,expected),'Saved results differ from fresh Eshkol calculations. Check the input files.');
  pair={before:left,after:right,policy};active=doc;
  if(!basePolicy)basePolicy=policy;
  $('discard').hidden=true;
  $('mainGrid').hidden=$('exports').hidden=false;
  $('pairLabel').textContent=left.label+' → '+right.label;
  $('headline').textContent=flagged.length?'Review '+flagged.length+' of '+tensors.length+' tensors':'All '+tensors.length+' tensors pass';
  const misses=flagged.reduce((s,t)=>s+t.outside,0);
  const strict=Object.values(policy.limits).every(v=>v.atol===0&&v.rtol===0);
  $('explanation').textContent=(strict?'Exact comparison. ':'')+(misses?misses+(misses===1?' element':' elements')+' outside the limits.':'Every recorded value fits its allowance.');
  $('verdict').classList.toggle('warn',!!flagged.length);
  $('picks').replaceChildren(...tensors.map((t,i)=>{
    const button=document.createElement('button'),label=document.createElement('strong'),badge=document.createElement('span'),sub=document.createElement('small');
    label.textContent=t.name;badge.textContent=t.status;badge.className=t.outside?'bad':'';
    sub.textContent=t.kind+' · '+t.outside+' / '+t.rows.length+' outside';
    button.append(label,badge,sub);button.onclick=()=>show(i);return button
  }));
  show(focus??Math.max(0,tensors.findIndex(t=>t.outside)))
}

function show(i){
  if(!active)return;
  selection=i;
  const t=active.tensors[i],policy=active.limits[t.name];
  $('atol').value=encode(policy.atol);$('rtol').value=encode(policy.rtol);
  $('policyName').textContent='Limits for '+t.name;
  $('outside').textContent=t.outside+' / '+t.rows.length;
  $('flips').textContent=String(t.sign_changes);$('lost').textContent=String(t.lost_to_zero);
  $('name').textContent=t.name;
  $('shape').textContent='Shape ['+t.shape.join(', ')+'] · '+t.reference_dtype+' → '+t.candidate_dtype;
  const worst=t.rows[t.worst];
  $('caption').textContent=worst?'Largest excess at '+worst.case+' ['+worst.index.join(', ')+']. The change is '+format(worst.delta)+' against an allowance of '+format(worst.allowed)+'.':
    'No limit exceeded. Largest absolute change: '+format(Math.max(...t.rows.map(r=>r.delta)))+'.';
  $('raster').replaceChildren(...t.rows.map(row=>{
    const box=document.createElement('span');
    box.className=row.outside?'out':row.delta===0?'equal':'';
    box.title=row.case+' ['+row.index.join(', ')+'] · '+format(row.delta);
    return box
  }));
  $('jumps').hidden=t.outside===0;
  $('firstcase').textContent=t.outside?'First miss · '+t.rows[t.first].case:'All elements within limits';
  [...$('picks').children].forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
  $('detail').hidden=false;$('only').checked=false;offset=0;
  drawRows()
}
function drawRows(){
  if(!active)return;
  const display=$('full').checked?String:format;
  const t=active.tensors[selection],page=t.rows.slice(offset,offset+64);
  const entries=page.filter(r=>!$('only').checked||r.outside);
  $('elements').replaceChildren(...entries.map(r=>{
    const pairDisplay=r.before!==r.after&&format(r.before)===format(r.after)?String:display;
    const ruleDisplay=r.delta!==r.allowed&&format(r.delta)===format(r.allowed)?String:display;
    const tr=cell(document.createElement('tr'),[r.case,'['+r.index.join(', ')+']',pairDisplay(r.before),pairDisplay(r.after),ruleDisplay(r.delta),ruleDisplay(r.allowed),
      [r.outside?'outside':'pass',r.flipped?'sign flip':'',r.lost?'to zero':''].filter(s=>s).join(' · ')]);
    tr.tabIndex=-1;tr.dataset.index=String(t.rows.indexOf(r,offset));
    if(r.outside){tr.className='cross';tr.lastElementChild.className='over'}
    return tr
  }));
  $('window').textContent=(offset+1)+'–'+(offset+page.length)+' of '+t.rows.length+($('only').checked?' · '+entries.length+' outside here':'');
  $('prev').disabled=offset===0;$('next').disabled=offset+64>=t.rows.length;
  $('table').parentElement.scrollTop=0
}
function action(fn){
  return async()=>{
    const ticket=++version;
    try{
      fail(vm,'Wait for Eshkol.');
      $('error').hidden=true;
      await fn(ticket)
    }catch(e){if(ticket===version){reset('No decision');runError(e)}}
  }
}
function decisionValue(id){
  const s=$(id).value.trim();
  checkInteger(s);
  fail(/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(s)&&valid(Number(s))&&
       (Number(s)!==0||!/[1-9]/.test(s.split(/[eE]/)[0])),'Use a nonnegative decimal or scientific notation.');
  return Number(s)
}
function example(which,ticket){
  basePolicy=null;pair=null;
  mode(({detached:'detached',float32:'precision',reference:'clean'})[which]);
  $('mainGrid').hidden=true;$('files').open=false;
  $('intro').textContent=which==='detached'?'The load-cell model makes the same predictions. One term lost its gradient. Inspect which cases changed.':
    which==='float32'?'The same coefficients and inputs were cast to float32. The example limits are illustrative.':'Both sides use the same float64 snapshot. Every change should be zero.';
  return compute(examples.reference,examples[which],examples.policy,ticket)
}
for(const [id,key] of [['detached','detached'],['precision','float32'],['clean','reference']])
  $(id).onclick=action(ticket=>example(key,ticket));
$('derivativeSource').textContent=calibration;
$('saveModel').onclick=()=>save('pontius.esk',calibration);
$('recompute').onclick=action(ticket=>{
  basePolicy=null;pair=null;$('mainGrid').hidden=true;$('files').open=false;
  mode('recompute');
  const d=evaluate(calibration);
  fail(d.schema==='eshkol.pontius-derivatives/1'&&d.rows?.length===examples.reference.cases.length&&
    d.rows.every(r=>r.length===4&&r.every(Number.isFinite)),'Could not calculate the reference derivatives.');
  const cols={deflection:0,loss:1,output_slope:2,loss_slope:3};
  const other={...examples.reference,label:'Eshkol AD',tensors:examples.reference.tensors.map(t=>({
    ...t,values:d.rows.map(r=>r[cols[t.name]])}))};
  $('intro').textContent='Eshkol just differentiated the fitted model and squared loss at each held-out load. Compare the values with the PyTorch reference.';
  return compute(examples.reference,other,examples.policy,ticket,null,2)
});
$('own').onclick=()=>{
  invalidate();$('files').open=true;
  $('headline').textContent='Choose your runs';
  $('files').scrollIntoView({block:'nearest'})
};
for(const key of ['leftFile','rightFile','limitsFile'])$(key).onchange=invalidate;
async function loadFile(key){
  const file=$(key).files[0];
  fail(file&&file.size>0&&file.size<=1048576,'Choose '+$(key).parentElement.textContent.trim()+' JSON, up to 1 MiB.');
  return decode(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()))
}
function downloadJSON(name,data){save(name,encode(data,2)+'\n','application/json')}
function exactPolicy(left){
  return {schema:'eshkol.tensor-limits/1',
    limits:Object.fromEntries([...validate(left).keys()].map(name=>[name,{atol:0,rtol:0}]))}
}
$('clearLimits').onclick=()=>{$('limitsFile').value='';invalidate()};
$('draft').onclick=action(async ticket=>{
  const policy=exactPolicy(await loadFile('leftFile'));
  if(version===ticket)downloadJSON('limits.json',policy)
});
$('load').onclick=action(async ticket=>{
  basePolicy=null;pair=null;$('mainGrid').hidden=true;
  filesMode();
  const [before,after,limits]=await Promise.all([loadFile('leftFile'),loadFile('rightFile'),
    $('limitsFile').files.length?loadFile('limitsFile'):undefined]);
  const policy=limits===undefined?exactPolicy(before):limits;
  if(ticket!==version)return;
  $('intro').textContent='Recomputed from the supplied snapshots. Confirm matching input IDs and units before interpreting these results.';
  await compute(before,after,policy,ticket)
});
for(const id of ['atol','rtol'])$(id).oninput=()=>{
  version++;reset('Apply or discard your changes to continue.');
  $('discard').hidden=false;
  for(const button of $('picks').children)button.disabled=true
};
$('discard').onclick=action(ticket=>compute(pair.before,pair.after,pair.policy,ticket,null,selection));
$('rerun').onclick=action(ticket=>{
  const t=pair.before.tensors[selection],policy=JSON.parse(JSON.stringify(pair.policy));
  policy.limits[t.name]={atol:decisionValue('atol'),rtol:decisionValue('rtol')};
  return compute(pair.before,pair.after,policy,ticket,null,selection)
});
$('undo').onclick=action(ticket=>compute(pair.before,pair.after,basePolicy,ticket,null,selection));
function jump(index){
  offset=Math.floor(index/64)*64;
  drawRows();
  const target=$('elements').querySelector('[data-index="'+index+'"]');
  if(target){target.scrollIntoView({block:'nearest'});target.focus({preventScroll:true})}
}
$('firstMiss').onclick=()=>jump(active.tensors[selection].first);
$('largest').onclick=()=>jump(active.tensors[selection].worst);
$('only').onchange=$('full').onchange=drawRows;
$('prev').onclick=()=>{offset-=64;drawRows()};
$('next').onclick=()=>{offset+=64;drawRows()};
$('savePolicy').onclick=()=>downloadJSON('limits.json',pair.policy);
$('saveData').onclick=()=>downloadJSON('results.json',active);
$('saveCode').onclick=()=>{
  const left=pair.before.tensors[selection],right=pair.after.tensors.find(t=>t.name===left.name);
  save('block.esk',blockSource(left,right,pair.policy.limits[left.name],offset))
};
$('saveReport').onclick=()=>{
  const json=encode({...pair,expected:active}).replace(/</g,'\\u003c');
  const page=shell.replace(/(<script id="pair" type="application\/json">)[^<]*/,(_,s)=>s+json);
  save('tensor-report.html',page,'text/html')
};
(async()=>{
  try{
    await boot();
    const data=decode($('pair').textContent);
    if(data===null){await example('detached',++version);return}
    fail(exact(data,'before after policy expected')&&data.expected,'Invalid saved report.');
    mode(null);
    $('intro').textContent='This page reruns every comparison in Eshkol and checks it against the saved report. Restore all limits to return to the saved policy.';
    await compute(data.before,data.after,data.policy,++version,data.expected)
  }catch(e){runError(e)}
})();
