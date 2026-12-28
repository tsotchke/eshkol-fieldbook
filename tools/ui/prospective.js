// Interoperable with the native prospective.py plan and result formats.
const planSchema='eshkol.prospective-plan/1',sheetHeader='time_s,position_m';
const study=@@STUDY@@;
let frozen=null,scored=null;
function agrees(a,b){
  if(a===b)return true;
  if(typeof a==='number'&&typeof b==='number')
    return Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=1e-9*Math.max(1,Math.abs(a),Math.abs(b));
  if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
  return Object.keys(a).length===Object.keys(b).length&&
    Object.keys(a).every(k=>Object.hasOwn(b,k)&&agrees(a[k],b[k]))
}
function utcDate(s){
  if(typeof s!=='string'||!/^(?!0000)\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(s))return false;
  const d=new Date(s);
  return Number.isFinite(d.valueOf())&&d.toISOString().slice(0,19)===s.slice(0,19)
}
function validateFrozen(plan,steps){
  demand(exact(plan,'schema created_utc project predictions')&&plan.schema===planSchema&&utcDate(plan.created_utc),
    'Use a saved plan with a UTC date.');
  demand(steps.at(-1).round.observation===null,'The last round must be open when you save the plan.');
  const check={schema:'eshkol.replay/1',rounds:steps.map(s=>s.data)};
  demand(agrees(check,plan.predictions),'The saved predictions differ from the Eshkol calculation. Check the original plan.');
  steps.forEach(({round},i)=>{
    const saved=plan.predictions.rounds[i];
    demand(saved.pick===check.rounds[i].pick&&round.offers.every(([t,c],j)=>saved.choices[j][0]===t&&saved.choices[j][1]===c),
      'The saved times or costs differ from the plan.')
  });
  demand(new TextEncoder().encode(JSON.stringify(plan)+'\n').length<=65536,'The plan exceeds 64 KiB.')
}
function readSheet(text){
  const lines=text.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').replace(/\n$/,'').split('\n');
  const fields=line=>line.split(',').map(v=>/^"[^"]*"$/.test(v)?v.slice(1,-1):v);
  const header=fields(lines.shift());
  demand(header.length===2&&header.join(',')===sheetHeader,'Use the header time_s,position_m.');
  return lines.map((line,i)=>{
    const cells=fields(line);
    demand(cells.length===2&&cells.every(s=>s.trim()),'Fill both columns on row '+(i+2)+'.');
    return cells.map(number)
  })
}
function scoreSheet(plan,steps,text){
  const rows=readSheet(text),{trace,round}=steps.at(-1);
  const choices=plan.predictions.rounds.at(-1).choices;
  demand(rows.length===choices.length,'Include one reading for each of the '+choices.length+' planned times.');
  demand(rows.every(([t],i)=>t===round.offers[i][0]),'Keep all the planned times in their original order.');
  const last=trace.at(-1)[1];
  const results=rows.map(([t,value],index)=>{
    // Start each forecast from the original measurements, even for later times.
    const {data}=evaluate(trace,{...round,observation:{index,value_m:value}});
    const s=data.score;
    demand(agrees(data.choices,choices)&&s&&Number.isFinite(s.linear_error_m)&&Number.isFinite(s.accelerated_error_m)
      &&['both','velocity','acceleration','neither'].includes(s.within_limit),'Eshkol could not reproduce this plan.');
    return {target_time_s:t,observed_m:value,predicted_m:{velocity:choices[index][2],acceleration:choices[index][3],last},
      absolute_error_m:{velocity:s.linear_error_m,acceleration:s.accelerated_error_m,last:Math.abs(last-value)},
      within_limit:s.within_limit}
  });
  const means={};
  for(const key of ['velocity','acceleration','last'])
    means[key]=results.reduce((sum,r)=>sum+r.absolute_error_m[key],0)/results.length;
  return {schema:'eshkol.prospective-result/1',rows:results,mean_absolute_error_m:means}
}
function clearReport(){
  scored=null;
  $('packetCheck').hidden=true;
  $('studyNote').hidden=true;
  if(frozen&&$('ledger').lastElementChild)
    $('ledger').lastElementChild.textContent='Round '+entries.length+' · Waiting for a complete sheet.';
  $('batchResult').hidden=$('scoreReport').disabled=true;
  $('batchRows').replaceChildren();$('means').replaceChildren();
  $('batchError').hidden=true;$('batchSummary').textContent=''
}
function fillBatch(plan){
  frozen=plan;
  clearReport();
  const round=entries.at(-1)?.round;
  $('batch').hidden=!round||!!round.observation;
  $('lesson').textContent=plan?'Save plan as offline lesson':'Save offline lesson';
  $('report').hidden=!!plan;
  $('read').hidden=$('record').hidden=!!plan;
  $('when').textContent=plan?'Saved at '+plan.created_utc+' · Predictions checked with Eshkol.':'Save or open a plan to enter readings.';
  $('freeze').textContent=plan?'Save plan again':'Save plan';
  $('locked').textContent=plan?'Use the sheet below to check every prediction in this plan.':'Save this round before you measure. To amend the inputs, start a new experiment.';
  $('observations').value=round?[sheetHeader,...round.offers.map(([t])=>dec(t)+',')].join('\n'):'';
  $('observations').readOnly=$('loadSheet').disabled=$('scoreAll').disabled=!plan
}
function presentReport(report){
  scored=report;
  const {rows,mean_absolute_error_m:mae}=report;
  $('studyNote').hidden=!agrees(study.plan,frozen)||study.readings.trim()!==completedCSV().trim();
  $('ledger').lastElementChild.textContent='Round '+entries.length+' · '+rows.length+(rows.length===1?' reading':' readings')+' scored from one fit.';
  $('batchSummary').textContent='Mean absolute error across '+rows.length+(rows.length===1?' reading':' readings');
  $('means').replaceChildren(...[['Linear',mae.velocity],['Quadratic',mae.acceleration],['Last reading',mae.last]].map(([name,value])=>{
    const cell=document.createElement('div'),label=document.createElement('small'),n=document.createElement('strong');
    label.textContent=name;n.textContent=fmt(value)+' m';cell.append(label,n);return cell
  }));
  const labels={velocity:'Linear',acceleration:'Quadratic',both:'Both',neither:'Neither'};
  $('batchRows').replaceChildren(...rows.map(r=>{
    const row=document.createElement('tr'),a=r.absolute_error_m;
    for(const value of [dec(r.target_time_s),dec(r.observed_m),fmt(a.velocity),fmt(a.acceleration),fmt(a.last),labels[r.within_limit]]){
      const cell=document.createElement('td');cell.textContent=value;row.append(cell)
    }
    return row
  }));
  const n=rows.length, count=entries.at(-1).trace.length+n;
  $('testBanner').hidden=!frozen.project.question.startsWith(recordedTag);
  $('returnToLog').hidden=$('testBanner').hidden||!logTable;
  $('packet').hidden=$('packetNote').hidden=count>60;
  $('traceHint').textContent=count<=60
    ? 'For a second check, open the full trace in Motion and hold out the last '+n+(n===1?' reading.':' readings.')
    : 'The full trace contains '+count+' readings. Motion can check up to 60. The CSV still includes every reading.';
  $('batchResult').hidden=$('scoreReport').disabled=false
}
function openDocument(data){
  if(data?.schema===planSchema){commit(data.project,data);return}
  if(data?.schema==='eshkol.forecast-lesson/1'){
    demand(exact(data,'schema plan readings')&&typeof data.readings==='string'&&data.plan?.schema===planSchema,'Incomplete lesson.');
    commit(data.plan.project,data.plan,data.readings);return
  }
  commit(data)
}
function completedCSV(){
  demand(scored,'Score the readings first.');
  return sheetHeader+'\n'+csv(scored.rows.map(r=>[r.target_time_s,r.observed_m]))+'\n'
}
function batchAction(fn){
  return guarded(async ticket=>{
    $('batchError').hidden=true;
    try{await fn(ticket)}
    catch(e){
      if(ticket===serial){$('batchError').hidden=false;$('batchError').textContent=e.message}
      throw e
    }
  })
}
async function csvFile(id){
  const f=$(id).files[0];$(id).value='';
  if(!f)return;
  demand(f.size<=65536,'CSV exceeds 64 KiB.');
  return new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())
}
$('freeze').onclick=batchAction(()=>{
  if(!frozen){
    const plan={schema:planSchema,created_utc:new Date().toISOString(),project:current,
      predictions:{schema:'eshkol.replay/1',rounds:entries.map(e=>e.data)}};
    validateFrozen(plan,entries);
    fillBatch(plan)
  }
  save('plan.json',JSON.stringify(frozen)+'\n','application/json')
});
$('sheet').onclick=batchAction(()=>{
  save('observations.csv',[sheetHeader,...entries.at(-1).round.offers.map(([t])=>dec(t)+',')].join('\n')+'\n','text/csv')
});
$('loadHistory').onclick=()=>$('historyFile').click();
$('historyFile').onchange=guarded(async ticket=>{
  const text=await csvFile('historyFile');
  if(text===undefined||ticket!==serial)return;
  demand(!$('history').readOnly,'Start a new experiment first.');
  const data=readSheet(text);checkPairs(data,4,60);$('history').value=csv(data)
});
$('history').addEventListener('input',()=>{serial++});
$('loadSheet').onclick=()=>$('readings').click();
$('readings').onchange=batchAction(async ticket=>{
  clearReport();
  $('observations').value='';
  const text=await csvFile('readings');
  if(text===undefined||ticket!==serial)return;
  demand(frozen,'Open or save a plan first.');
  $('observations').value=text
});
$('observations').oninput=()=>{serial++;clearReport();$('error').hidden=true};
$('scoreAll').onclick=batchAction(()=>{
  clearReport();
  demand(frozen,'Open or save a plan first.');
  const text=$('observations').value;
  demand(new TextEncoder().encode(text).length<=65536,'CSV exceeds 64 KiB.');
  presentReport(scoreSheet(frozen,entries,text))
});
$('filled').onclick=batchAction(()=>save('observations.csv',completedCSV(),'text/csv'));
function fullTrace(){
  demand(scored,'Score the readings first.');
  const trace=[...entries.at(-1).trace,...scored.rows.map(r=>[r.target_time_s,r.observed_m])];
  return sheetHeader+'\n'+csv(trace)+'\n'
}
$('traceCSV').onclick=batchAction(()=>save('trace.csv',fullTrace(),'text/csv'));
$('scoreReport').onclick=batchAction(()=>{
  demand(scored,'Score the readings first.');
  save('scores.json',JSON.stringify(scored,null,2)+'\n','application/json')
});
$('sendReplay').onclick=batchAction(()=>{
  const data={schema:'eshkol.forecast-lesson/1',plan:frozen,readings:completedCSV()};
  save('forecast-replay.html',lesson(data),'text/html')
});
$('tryStudy').onclick=batchAction(()=>openDocument(copy(study)));
