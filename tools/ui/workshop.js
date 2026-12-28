const library=@@LIBRARY@@;
const originalHTML='<!doctype html>\n'+document.documentElement.outerHTML;
const ops={'+':'add','-':'sub','*':'mul','/':'div',sqrt:'sqrt',abs:'abs',exp:'exp',sin:'sin',cos:'cos',log:'log'};
const fmt=n=>n===null?'—':Number(n.toPrecision(7)).toString();
const dec=n=>Number(n.toFixed(6)).toString();
const csv=rows=>rows.map(r=>r.map(dec).join(',')).join('\n');
const numeric=v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<1e6&&Number(v.toFixed(6))===v;
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.split(' ').length&&keys.split(' ').every(k=>Object.hasOwn(v,k));
const numberPattern=/^[+-]?(?:\d{1,6}(?:\.\d{1,6})?|\.\d{1,6})$/;
function number(s){
  fail(numberPattern.test(s.trim()),'Use a plain decimal with up to six digits on either side of the point.');
  return Number(s)
}
function label(s,n){
  fail(typeof s==='string'&&s.trim()!==''&&[...s].length<=n&&!/[\u0000-\u001f\u007f-\u009f]/.test(s),'Check the question, units and reason. Use one nonempty line for each.')
}
function parse(text){
  fail(typeof text==='string'&&text.length<=320&&/^[\x00-\x7f]+$/.test(text),'Use 1–320 ASCII characters for each equation.');
  const tokens=text.match(/[()]|[^\s()]+/g)||[];
  let i=0;
  function expr(depth){
    fail(depth<=12,'Equation nesting exceeds 12.');
    const t=tokens[i++];
    if(t==='x')return t;
    if(t&&numberPattern.test(t))return number(t).toFixed(6);
    fail(t==='(','Expected x, a number or an operation in parentheses.');
    const op=tokens[i++];
    fail(Object.hasOwn(ops,op),'Unknown arithmetic operation.');
    const args=[expr(depth+1)];
    if(['+','-','*','/'].includes(op))args.push(expr(depth+1));
    fail(tokens[i++]===')','Check the argument count and closing parentheses.');
    return '(w-'+ops[op]+' '+args.join(' ')+')'
  }
  const form=expr(0);
  fail(i===tokens.length,'Use one expression per model.');
  return form
}
function readPairs(text){
  if(!text.trim())return [];
  return text.trim().split(/\r?\n/).map(line=>line.split(',').map(number))
}
function pairs(rows,n){
  fail(Array.isArray(rows)&&rows.length<=n&&rows.every(r=>Array.isArray(r)&&r.length===2&&r.every(numeric)),
    'Use numeric pairs with a maximum of '+n+' rows.')
}
function validate(p){
  fail(exact(p,'schema title x_unit y_unit rows editions')&&p.schema==='eshkol.workshop/1','Open an Eshkol Workshop study.');
  label(p.title,250);label(p.x_unit,24);label(p.y_unit,24);pairs(p.rows,60);
  fail(Array.isArray(p.editions)&&p.editions.length>=1&&p.editions.length<=8,'Use 1–8 editions.');
  let last=0;
  for(const ed of p.editions){
    fail(exact(ed,'a b reason limit offers start'),'Invalid edition fields.');
    label(ed.reason,240);parse(ed.a);parse(ed.b);
    fail(numeric(ed.limit)&&ed.limit>=0,'Use a nonnegative allowed error.');
    pairs(ed.offers,12);
    fail(ed.offers.length>0&&new Set(ed.offers.map(a=>a[0])).size===ed.offers.length&&ed.offers.every(r=>r[1]>0),
      'Use distinct candidate values and a positive cost for each.');
    fail(Number.isInteger(ed.start)&&last<=ed.start&&ed.start<=p.rows.length,'Invalid edition boundary.');
    last=ed.start
  }
}
function codeFor(p,ed){
  const vec=(name,items)=>'(define '+name+' (vector '+(items.map(n=>n.toFixed(6)).join(' ')||'0.0')+'))';
  const equations=['a','b'].map(k=>'(define (model-'+k+' x) '+parse(ed[k])+')').join('\n');
  return [vec('coords',[...p.rows,...ed.offers].map(r=>r[0])),vec('actual',p.rows.map(r=>r[1])),
    vec('prices',ed.offers.map(r=>r[1])),'(define recorded '+p.rows.length+')',
    '(define allowance '+ed.limit.toFixed(6)+')','(define held-start '+p.editions.at(-1).start+')',
    kernel.replace(';; @EQUATIONS@',equations)].join('\n')
}
function replay(p){
  validate(p);
  const editions=p.editions.map((ed,i)=>{
    const result=evaluate(codeFor(p,ed));
    fail(result.schema==='eshkol.workshop-score/1'&&result.status==='ok',
      'Edition '+(i+1)+' has an undefined or out-of-range calculation. Check readings and offered inputs.');
    for(const [inputs,rows,size] of [[p.rows,result.rows,7],[ed.offers,result.choices,5]])
      fail(Array.isArray(rows)&&rows.length===inputs.length&&rows.every((r,j)=>r.length===size&&r.every(Number.isFinite)&&
        r[0]===inputs[j][0]&&r[1]===inputs[j][1]),'Eshkol returned incomplete measurements.');
    return result
  });
  return {schema:'eshkol.workshop-results/1',start:p.editions.at(-1).start,editions}
}
function readJSON(text){
  fail(text.length<=65536,'Study exceeds 64 KiB.');
  let keys=0;
  const data=JSON.parse(text,(k,v)=>{if(v&&typeof v==='object'&&!Array.isArray(v))keys+=Object.keys(v).length;return v});
  const tokens=text.match(/"(?:[^"\\]|\\.)*"|:/g)||[];
  fail(tokens.filter(t=>t===':').length===keys,'Duplicate field in study.');
  return data
}
let current=null,results=null,ticket=0;
function action(fn){
  return async()=>{
    const id=++ticket;$('error').hidden=true;
    try{fail(vm,'Wait for Eshkol to start.');await fn(id)}
    catch(e){if(ticket===id){showError(e);$('error').scrollIntoView({block:'nearest'})}}
  }
}
function draw(rows,start){
  if(!rows.length){$('plot').replaceChildren();$('plot').hidden=true;return}
  $('plot').hidden=false;
  const values=rows.flatMap(row=>row.slice(1,4)),lo=Math.min(...values),hi=Math.max(...values);
  const x=i=>98+670*i/Math.max(rows.length-1,1);
  const y=v=>hi===lo?115:210-184*(v-lo)/(hi-lo);
  let svg='';
  for(const n of new Set([lo,(lo+hi)/2,hi])){
    svg+='<path d="M98 '+y(n)+'H780" stroke="#c8d8d1"/><text x="90" y="'+(y(n)+5)+'" font-size="13" text-anchor="end">'+Number(n.toPrecision(4))+'</text>'
  }
  if(start>0&&start<rows.length)svg+='<path d="M'+x(start-.5)+' 8v219" stroke="#007268" stroke-dasharray="5 4"/>';
  for(const k of [2,3,1]){
    const colour=['','#123238','#2668a2','#b74f0c'][k];
    for(const [i,row] of rows.entries())svg+='<circle cx="'+(x(i)+(k===2?-4:k===3?4:0))+'" cy="'+y(row[k])+'" r="4.2" fill="'+colour+'"/>'
  }
  $('plot').innerHTML=svg
}
function inspect(){
  const i=Number($('edition').value),ed=current.editions[i],result=results.editions[i];
  $('inspected').textContent='Edition '+(i+1)+' · A = '+ed.a+' · B = '+ed.b+' · limit ±'+dec(ed.limit)+' '+current.y_unit;
  $('code').textContent=codeFor(current,ed);
  $('rowCaption').textContent='All observations · x in '+current.x_unit+' · y in '+current.y_unit;
  $('rows').replaceChildren(...result.rows.map(([x,y,a,b,ea,eb,miss],j)=>{
    const row=cell(document.createElement('tr'),[j+1,dec(x),dec(y),fmt(a),fmt(b),['Both','B','A','Neither'][miss]]);
    if(miss===3)row.className='warn';
    if(results.start===j&&j)row.classList.add('breakpoint');
    return row
  }));
  draw(result.rows,results.start)
}
function dirty(changed){
  for(const k of ['record','append','project','program','report','download','lesson','edition'])$(k).disabled=changed;
  $('apply').disabled=!changed;
  $('editNote').textContent=changed?'Save this edition before adding readings. Earlier results stay unchanged.':'Edit either equation, the error limit or the offers. Give a reason to keep the change as a new edition.'
}
function planNext(){
  const d=results.editions.at(-1),budget=$('budget').value.trim();
  const valid=numberPattern.test(budget)&&Number(budget)>=0;
  const rows=d.choices;
  const eligible=rows.filter(r=>valid&&r[4]>0&&r[1]<=Number(budget));
  const best=eligible.reduce((a,b)=>!a||a[4]<b[4]?b:a,null);
  const aOK=d.rows.every(r=>!(r[6]&1)),bOK=d.rows.every(r=>!(r[6]&2));
  const pick=aOK&&bOK?best:null;
  $('choiceRows').replaceChildren(...rows.map(pair=>{
    const row=cell(document.createElement('tr'),pair.map(fmt));
    if(pair===pick)row.className='best';return row
  }));
  const untried=rows.filter(r=>!current.rows.some(p=>p[0]===r[0]));
  const half=Math.max(0,...untried.map(r=>Math.abs(r[2]-r[3])/2));
  $('recommend').classList.toggle('warn',!pick);
  $('recommend').textContent=!valid?'Enter a nonnegative budget.':
    !aOK&&!bOK?'Both models missed. Check the meter or revise a model.':
    !aOK||!bOK?'Only '+(aOK?'A':'B')+' still fits. Try a new reading to challenge it.':
    !untried.length?'All candidate inputs were measured. Offer a new input.':
    !rows.some(r=>r[4]>0)?(half>0?'The meter cannot distinguish these predictions. An error below '+fmt(half)+' '+current.y_unit+' could separate them.':'The models agree at these inputs. Change the offers or the instrument.'):
    !pick?'No separating experiment fits this budget.':
    'Best separation per cost at '+dec(pick[0])+' '+current.x_unit+'. A predicts '+fmt(pick[2])+' and B predicts '+fmt(pick[3])+' '+current.y_unit+'.';
  $('addX').value=pick?dec(pick[0]):''
}
$('budget').oninput=()=>{if(current)planNext()};
function commit(p){
  const answer=replay(p);
  current=p;results=answer;
  const ed=p.editions.at(-1),d=answer.editions.at(-1);
  $('draft').hidden=true;$('titleText').textContent=p.title;
  $('identity').textContent='Edition '+p.editions.length+' · '+p.rows.length+' readings';
  $('revision').textContent=ed.reason;
  $('why').value='';$('formulaA').value=ed.a;$('formulaB').value=ed.b;
  $('options').value=csv(ed.offers);$('limit').value=dec(ed.limit);
  $('apply').textContent='Save new edition';$('revert').disabled=false;
  dirty(false);
  const left=60-p.rows.length;
  $('record').disabled=$('append').disabled=left===0;
  $('nextHint').textContent=left?left+' spaces left. Readings are appended in entry order.':'Study full. Save it before starting another.';
  planNext();
  $('addY').value='';
  const missesA=d.rows.filter(r=>r[6]&1).length,missesB=d.rows.filter(r=>r[6]&2).length;
  $('outcome').textContent=p.rows.length?'A missed '+missesA+' · B missed '+missesB+' out of '+p.rows.length:'No readings yet';
  $('diagnosis').textContent=!p.rows.length?'Record the first reading to test both explanations.':
    missesA&&missesB?'Neither model explains every reading. Check the instrument and assumptions before proposing another equation.':
    missesA||missesB?'Only model '+(missesA?'B':'A')+' fits all the readings within this limit.':'Both models fit the observations so far. Look for a reading that separates them.';
  const n=p.rows.length-answer.start;
  $('counter').textContent=n?'Both models in every edition are scored on the same '+n+' readings added after the latest revision.':
    'No readings have been added since the latest revision. Earlier data can help you invent a rule. Test it on new observations.';
  $('editionBody').replaceChildren(...answer.editions.map((r,i)=>{
    const [size,a,b,ma,mb]=r.later;
    return cell(document.createElement('tr'),[String(i+1)+' · '+p.editions[i].reason,fmt(a),fmt(b),size?ma:'—',size?mb:'—'])
  }));
  $('edition').replaceChildren(...p.editions.map((ed,i)=>new Option('Edition '+(i+1),String(i))));
  $('edition').value=String(p.editions.length-1);inspect();
  $('scoreArea').hidden=$('saveArea').hidden=$('logCard').hidden=false
}
function append(rows){fail(rows.length,'Add a reading.');commit({...current,rows:current.rows.concat(rows)})}
$('record').onclick=action(()=>append([[number($('addX').value),number($('addY').value)]]));
$('append').onclick=()=>$('csvFile').click();
$('csvFile').onchange=action(async id=>{
  const data=await read($('csvFile'),65536);
  if(data===null||ticket!==id)return;
  const [header,...lines]=data.trim().split(/\r?\n/);
  fail(header==='x,y'||(header==='time_s,position_m'&&current.x_unit==='s'&&current.y_unit==='m'),
    'Use x,y or match time_s,position_m to s and m units.');
  append(readPairs(lines.join('\n')))
});
$('apply').onclick=action(()=>{
  const creating=!$('draft').hidden;
  const p=creating?{schema:'eshkol.workshop/1',title:$('question').value.trim(),x_unit:$('xUnit').value.trim(),
    y_unit:$('yUnit').value.trim(),rows:readPairs($('initialRows').value),editions:[]}:current;
  const ed={a:$('formulaA').value.trim(),b:$('formulaB').value.trim(),reason:$('why').value.trim(),
    limit:number($('limit').value),offers:readPairs($('options').value),start:p.rows.length};
  fail(ed.reason,'Give a reason or explain the assumption behind this edition.');
  commit({...p,editions:[...p.editions,ed]})
});
$('new').onclick=action(()=>{
  $('draft').hidden=false;$('scoreArea').hidden=$('saveArea').hidden=$('logCard').hidden=true;
  $('titleText').textContent='New study';$('identity').textContent=$('revision').textContent='';
  $('question').value=$('initialRows').value=$('why').value='';
  $('xUnit').value='s';$('yUnit').value='m';
  $('formulaA').value='x';$('formulaB').value='(* x x)';$('limit').value='0.1';$('options').value='2,1\n3,2';
  $('apply').textContent='Create study';dirty(true);$('question').focus()
});
$('revert').onclick=action(()=>commit(current));
for(const id of ['formulaA','formulaB','limit','why','options','question','xUnit','yUnit','initialRows']){
  $(id).oninput=()=>{ticket++;dirty(true)}
}
$('open').onclick=()=>$('file').click();
$('file').onchange=action(async id=>{
  const data=await read($('file'),65536);
  if(ticket===id&&data!==null)commit(readJSON(data))
});
$('edition').onchange=inspect;
$('openExample').onclick=action(()=>commit(library[$('library').value]));
$('project').onclick=()=>save('study.json',JSON.stringify(current,null,2)+'\n','application/json');
$('report').onclick=()=>save('edition-results.json',JSON.stringify(results,null,2)+'\n','application/json');
$('program').onclick=()=>save('edition.esk',$('code').textContent);
$('download').onclick=()=>save('observations.csv','x,y\n'+csv(current.rows)+'\n','text/csv');
$('lesson').onclick=()=>{
  const data=JSON.stringify(current).replace(/</g,'\\u003c');
  const page=originalHTML.replace(/(<script id="incoming" type="application\/json">)[^<]*/,(_,start)=>start+data);
  save('lesson.html',page,'text/html')
};
// Only read after an explicit user gesture. No writes or background reconnects.
let reading=null;
function serialLock(locked){
  for(const node of document.querySelectorAll('main button, main select, main textarea, main input')){
    if(!['stop','saveLive'].includes(node.id))node.disabled=locked
  }
  $('stop').disabled=!locked;
  $('saveLive').disabled=!locked||!current.rows.length;
  if(!locked){dirty(false);$('record').disabled=$('append').disabled=current.rows.length===60}
}
function serialLine(text){
  const values=text.split(',').map(number);
  fail(values.length===2&&values[0]>=0,'Expected seconds,metres with no header.');
  const last=current.rows.at(-1);
  fail(last?values[0]>last[0]:values[0]===0,'Start at zero seconds and increase the time on every reading.');
  append([values]);serialLock(true);
  const lastScore=results.editions.at(-1).rows.at(-1);
  $('portStatus').textContent=current.rows.length+' received. At '+dec(values[0])+' s, '+dec(values[1])+' m. Within limit: '+['both','B','A','neither'][lastScore[6]]+'.'
}
$('saveLive').onclick=()=>save('recording.json',JSON.stringify(current,null,2)+'\n','application/json');
$('stop').onclick=async()=>{
  if(reading){
    reading.stop=true;
    if(reading.reader)await reading.reader.cancel().catch(()=>{})
  }
};
$('connect').onclick=async()=>{
  if(!vm||reading)return;
  let port=null,opened=false;
  const state={reader:null,stop:false};
  try{
    fail(navigator.serial,'Use the Python recorder or append CSV on this browser.');
    fail(current&&$('draft').hidden&&$('apply').disabled&&current.x_unit==='s'&&current.y_unit==='m'&&current.rows.length<60,
      'Use the monitor study or a saved edition with s and m, and room for another reading.');
    ticket++;
    reading=state;serialLock(true);
    port=await navigator.serial.requestPort();
    if(state.stop)return;
    await port.open({baudRate:Number($('baud').value)});
    opened=true;
    fail(port.readable,'This device did not provide a readable stream.');
    state.reader=port.readable.getReader();
    $('portStatus').textContent='Connected. Waiting for a complete line…';
    const decoder=new TextDecoder('utf-8',{fatal:true});
    let partial='';
    while(!state.stop&&current.rows.length<60){
      const {value,done}=await state.reader.read();
      if(done||state.stop)break;
      partial+=decoder.decode(value,{stream:true});
      const lines=partial.split('\n');partial=lines.pop();
      for(const line of lines){
        if(current.rows.length>=60)break;
        fail(line.length<=4096,'Input line exceeds 4,096 characters.');
        serialLine(line.trim())
      }
      fail(partial.length<=4096,'Waiting for a line break after 4,096 characters.')
    }
    if(!state.stop&&current.rows.length<60)fail(!(partial+decoder.decode()).trim(),'Incomplete final line. Last value was not accepted.');
    $('portStatus').textContent='Stopped with '+current.rows.length+' readings. Save the study to keep them.'
  }catch(e){
    $('portStatus').textContent='Stopped. '+e.message+' Accepted readings remain in the study.'
  }finally{
    if(state.reader){
      await state.reader.cancel().catch(()=>{});
      state.reader.releaseLock()
    }
    if(opened)await port.close().catch(()=>{$('portStatus').textContent+=' The port did not close cleanly.'});
    if(reading===state){reading=null;serialLock(false)}
  }
};
$('portStatus').textContent=navigator.serial?'Choose a port to start. Stop at any time. Capture stops at 60 rows.':'This browser has no Web Serial. Use acquire.py and Append CSV.';

(async()=>{
  try{
    const first=location.hash.slice(1);
    await boot();
    $('library').replaceChildren(...Object.entries(library).map(([k,v])=>new Option(v.title,k)));
    $('library').value=Object.hasOwn(library,first)?first:'cart';
    commit(readJSON($('incoming').textContent)||library[$('library').value])
  }catch(e){showError(e);$('engine').textContent='Study failed to load'}
})();
