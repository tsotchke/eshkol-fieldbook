const examples=@@CASES@@;
const shell='<!doctype html>\n'+document.documentElement.outerHTML;
const scale=1000000;
@@FIXED@@
@@REDUCE@@
let stored=null,active=null,choice='',generation=0;
function setPolicy(a,r){
  $('policy').value='(define atol '+a+')\n(define rtol '+r+')'
}
function limits(){
  const txt=$('policy').value;
  const match=txt.replace(/;[^\r\n]*/g,'').match(/^\s*\(\s*define\s+atol\s+([0-9]{1,15})\s*\)\s*\(\s*define\s+rtol\s+([0-9]{1,7})\s*\)\s*$/);
  fail(txt.length<=4096&&match,'Use two nonnegative integer definitions, atol and rtol.');
  const a=Number(match[1]),r=Number(match[2]);checkRule(a,r);
  return [a,r]
}
function ruleText(d){return ';; Absolute millionths and relative parts per million.\n(define atol '+d.atol+')\n(define rtol '+d.rtol+')\n'}
function dirty(msg,inputs=false){
  active=null;
  if(inputs)stored=null;
  $('status').textContent=msg;$('detail').textContent='';$('verdict').classList.remove('warn');
  $('channels').replaceChildren();$('focus').hidden=true;$('code').textContent='';
  $('actions').hidden=true;$('error').hidden=true;
  $('policyState').textContent='Run the rule to calculate the new limits.'
}
function inside(fn){
  try{fn()}catch(e){dirty('No decision');showError(e)}
}
function inputs(){
  const x=$('xName').value.trim(),ys=$('names').value.split(',').map(s=>s.trim());
  fail(ys.length>=1&&ys.length<=16&&new Set(ys).size===ys.length,'Choose 1–16 distinct channels.');
  const tables=['before','after'].map(k=>{
    fail(new TextEncoder().encode($(k).value).length<=2097152,'Choose a file up to 2 MiB.');
    return parseRaw($(k).value)
  });
  const [a,b]=tables;
  fail(a.names.length===b.names.length&&a.names.every(n=>b.names.includes(n)),'The headers must have the same column names.');
  fail([x,...ys].every(n=>a.names.includes(n)),'Check the coordinate and channel names against the headers.');
  const metrics=Object.create(null);
  for(const y of ys){
    const left=reduceRuns(a,x,y),right=reduceRuns(b,x,y);
    fail(left.length===right.length&&left.every((g,i)=>g.x===right[i].x),'Both runs need the same coordinates.');
    for(const [i,r] of left.entries()){
      fail(r.n===right[i].n&&[...r.ids].every(id=>right[i].ids.has(id)),'Repeat count or iteration mismatch at '+decimalText(r.x)+'.')
    }
    const pairs=rows=>rows.map(r=>[decimalText(r.x),decimalText(r.median)]);
    metrics[y]={before:pairs(left),after:pairs(right),counts:left.map(g=>g.n)}
  }
  return {schema:'fieldbook.series/1',x,metrics}
}
function run(data,verifySaved=false){
  const [a,r]=limits(),metrics=Object.create(null);
  fail(data?.schema==='fieldbook.series/1'&&typeof data.x==='string','Expected a numerical review.');
  const names=Object.keys(data.metrics);
  fail(names.length>0&&names.length<=16,'Expected 1–16 channels.');
  for(const name of names){
    const {before,after,counts,comparison:saved}=data.metrics[name];
    const ref=parseRows(before),next=parseRows(after);
    fail(ref.length===next.length&&ref.every((v,i)=>v[0]===next[i][0]),'Grid mismatch.');
    fail(Array.isArray(counts)&&counts.length===ref.length&&counts.every(n=>Number.isInteger(n)&&n>0&&n<=20000),'Invalid group counts.');
    const pair={ref,next,a,r};
    const result=evaluate(sourceFor(pair,false));verify(result,pair);
    if(verifySaved)verify(saved,pair);
    metrics[name]={before,after,counts,comparison:result}
  }
  const bad=names.filter(k=>metrics[k].comparison.status==='review');
  const status=bad.length?'review':'pass';
  if(verifySaved)fail(status===data.status,'Saved verdict differs from Eshkol.');
  if(!stored)stored={data,a,r};
  active={schema:'fieldbook.series/1',status,x:data.x,metrics};
  $('error').hidden=true;
  $('status').textContent=bad.length?'Review '+bad.length+' of '+names.length+' channels':'All '+names.length+' channels pass';
  $('detail').textContent=bad.length?'Outside the current limits: '+bad.join(', ')+'.':'Every change fits within the current limits.';
  $('verdict').classList.toggle('warn',!!bad.length);
  $('policyState').textContent='Allowed change = '+decimalText(a)+' + '+decimalText(r)+' × |baseline|';
  $('channels').replaceChildren(...names.map(name=>{
    const b=document.createElement('button'),tag=document.createElement('small');
    b.textContent=name;tag.textContent=metrics[name].comparison.status;b.append(tag);
    b.onclick=()=>select(name);return b
  }));
  $('actions').hidden=false;
  select(bad[0]||names[0])
}
function select(name){
  choice=name;
  const {comparison:d,counts,before,after}=active.metrics[name];
  [...$('channels').children].forEach((b,i)=>b.setAttribute('aria-pressed',String(Object.keys(active.metrics)[i]===name)));
  $('focus').hidden=false;$('axis').textContent=active.x;$('runTitle').textContent=name;
  $('caption').textContent=d.outside===0?'All '+d.rows.length+' points fit the rule.':
    d.outside+' outside. First at '+active.x+' = '+decimalText(d.rows[d.first][0])+
    '. Largest excess '+decimalText(Math.abs(d.rows[d.worst][3])-d.rows[d.worst][4])+
    ' at '+active.x+' = '+decimalText(d.rows[d.worst][0])+'.';
  const excess=d.rows.map(row=>Math.abs(row[3])-row[4]);
  const max=Math.max(1,...excess.map(Math.abs)),step=584/d.rows.length;
  let svg='<path d="M18 77H602" stroke="#8aa39a"/>';
  $('rows').replaceChildren(...d.rows.map((values,i)=>{
    const tr=cell(document.createElement('tr'),[...values.map(decimalText),counts[i]]);
    const y=excess[i]/max*55;
    if(excess[i]>0)tr.className='warn';
    const x=18+step*(i+0.5),w=Math.min(55,step*.78);
    svg+='<rect x="'+(x-w/2)+'" y="'+(77-Math.max(0,y))+'" width="'+w+'" height="'+Math.max(1,Math.abs(y))+
      '" rx="1" fill="'+(excess[i]>0?'#ae481e':'#007268')+'"><title>'+decimalText(values[0])+' · '+decimalText(excess[i])+'</title></rect>';
    if(d.rows.length<=6)svg+='<text x="'+x+'" y="149" text-anchor="middle" font-size="12" fill="#345b5b">'+decimalText(values[0])+'</text>';
    return tr
  }));
  $('plot').innerHTML=svg;
  $('code').textContent=sourceFor({ref:parseRows(before),next:parseRows(after),a:d.atol,r:d.rtol},true)
}
function sample(key){
  generation++;stored=null;
  $('before').value=examples.baseline;$('after').value=examples[key];$('xName').value='x';
  $('names').value='loss, output_0, output_1, gradient_0';
  $('intro').textContent=key==='defect'?'The loss and both outputs are identical. A deliberate +0.01 shift affects one input gradient. Can you find it?':'The same model ran in float64 and float32. Compare the values recorded at six decimal places.';
  setPolicy(1,0);run(inputs())
}
$('defect').onclick=()=>inside(()=>sample('defect'));
$('control').onclick=()=>inside(()=>sample('control'));
$('own').onclick=()=>{
  generation++;$('inputs').open=true;
  for(const k of ['before','after','xName','names'])$(k).value='';
  $('intro').textContent='Use the same coordinates and units in both files. Only the selected channels will appear in the saved report.';
  dirty('Choose two files or paste the tables.',true);$('beforeFile').focus()
};
for(const id of ['before','after','xName','names'])$(id).oninput=()=>{
  generation++;dirty('Inputs changed. Compare again.',true)
};
const pending=new Set();
for(const key of ['before','after'])$(key+'File').onchange=async()=>{
  const version=generation;
  const marker={key};pending.add(marker);
  dirty('Reading measurements…',true);
  try{
    const text=await read($(key+'File'),2097152);
    if(text!==null&&version===generation)$(key).value=text
  }catch(e){if(version===generation){$(key).value='';showError(e)}}
  finally{
    pending.delete(marker);
    if(!pending.size&&version===generation)$('status').textContent='Ready to compare'
  }
};
$('policy').oninput=()=>dirty('Rule edited. Run it to check the result.');
function compare(){
  fail(!pending.size,'Wait for both files to finish loading.');
  stored=null;run(inputs());
  $('intro').textContent='These results use the selected columns and the current rule. Review the limits before changing them.'
}
$('compare').onclick=()=>inside(compare);
$('run').onclick=()=>inside(()=>stored?run(stored.data):compare());
$('reset').onclick=()=>inside(()=>{
  if(!stored){setPolicy(1,0);return}
  setPolicy(stored.a,stored.r);run(stored.data)
});
$('source').onclick=()=>save('check.esk',$('code').textContent);
$('rule').onclick=()=>save('policy.esk',ruleText(active.metrics[choice].comparison));
$('json').onclick=()=>save('review.json',JSON.stringify(active,null,2)+'\n','application/json');
$('snapshot').onclick=()=>{
  const json=JSON.stringify(active).replace(/</g,'\\u003c');
  const page=shell.replace(/(<script id="review-data" type="application\/json">)[^<]*/,(_,s)=>s+json);
  save('review.html',page,'text/html')
};
(async()=>{
  try{
    await boot();
    const data=JSON.parse($('review-data').textContent);
    if(data===null){sample('defect');return}
    $('names').value=Object.keys(data.metrics).join(', ');$('xName').value=data.x;
    const {atol,rtol}=Object.values(data.metrics)[0].comparison;
    setPolicy(atol,rtol);run(data,true);
    $('intro').textContent='Recomputed from the saved measurements. Change the rule to try a different limit. The original file stays unchanged.'
  }catch(e){dirty('Unable to verify this report');showError(e)}
})();
