// A measured path is aligned to the current design before any model is run.
let sampleRequest=0,measurement=null,measuredProgram='';
if(!motion){
  if(location.hash==='#observations')el('observations').open=true;
  const measureHeader='target_x_mm,target_y_mm,actual_x_mm,actual_y_mm';
  const measurementMessage=(s,grade='')=>{
    text('measureState',s);
    el('measureState').dataset.result=grade
  };
  function invalidateMeasurement(){
    sampleRequest++;
    measurement=null;measuredProgram='';
    el('measurementReport').hidden=true;
    measurementMessage('Run a new check after changing the design, readings or error limits.')
  }
  function measure(){
    invalidateMeasurement();
    try{
      if(!result)throw Error('Calculate the design before checking its measurements.');
      const lines=el('measureRows').value.trim().split(/\r?\n/);
      if(lines[0].split(',').map(s=>s.trim()).join(',')===measureHeader)lines.shift();
      if(lines.length!==input.length)throw Error('Use one row per target, in design order.');
      const rows=lines.map((line,i)=>{
        const cells=line.split(',');
        if(cells.length!==4)throw Error('Expected four measurements in row '+(i+1)+'.');
        const row=cells.map(number);
        if(row[0]!==input[i][0]||row[1]!==input[i][1])throw Error('Target mismatch at row '+(i+1)+'. Compare against the same design.');
        return row
      });
      const limit=number(el('measureLimit').value),bound=number(el('measureBound').value);
      if(limit<0||bound<0)throw Error('Enter nonnegative limits.');
      const src=['(define limit-mm '+tidy(limit)+')','(define bound-mm '+tidy(bound)+')',
        ...['tx','ty','mx','my'].map((key,i)=>'(define '+key+' (vector '+rows.map(r=>tidy(r[i])).join(' ')+'))'),spec.measured].join('\n');
      vm.ccall('repl_reset',null,[],[]);stdout=[];stderr=[];
      vm.ccall('repl_eval',null,['string'],[src]);
      const decode=a=>new TextDecoder().decode(Uint8Array.from(a));
      if(stderr.length)throw Error(decode(stderr).slice(0,180));
      const d=JSON.parse(decode(stdout).trim().split(/\r?\n/)[0]);
      const valid=['pass','inconclusive','review'];
      if(d.schema!=='eshkol.measured/1'||!valid.includes(d.status)||d.rows.length!==rows.length||
        d.rows.some((r,i)=>r.length!==8||!r.slice(0,7).every(Number.isFinite)||!valid.includes(r[7])||
              r.slice(0,4).some((v,j)=>v!==rows[i][j]))||!d.rows[d.worst])
        throw Error('The endpoint check returned an incomplete result.');
      const phrase={pass:'Every measured interval is inside the limit.',review:'At least one measured interval is outside the limit.',
        inconclusive:'Measurement uncertainty prevents a decision.'};
      measurementMessage(phrase[d.status],d.status);
      text('measureSummary',d.misses+' outside · '+d.uncertain+' inconclusive · largest miss '+fmt(d.rows[d.worst][4])+' mm at target '+(d.worst+1));
      el('measuredBody').innerHTML=d.rows.map(([x,y,u,v,e,low,high,grade],i)=>
        '<tr><td><button data-point="'+i+'">'+(i+1)+'</button></td><td>'+fmt(u-x)+'</td><td>'+fmt(v-y)+'</td><td>'+fmt(e)+'</td><td>'+fmt(low)+' – '+fmt(high)+'</td><td data-result="'+grade+'">'+grade+'</td></tr>').join('');
      measurement=d;measuredProgram=src;
      el('measurementReport').hidden=false;
      el('slider').value=d.worst+1;draw()
    }catch(e){measurementMessage(e.message,'invalid')}
  }
  window.invalidateMeasurement=invalidateMeasurement;
  el('measuredBody').onclick=e=>{
    const i=e.target.dataset.point;
    if(i!==undefined&&measurement&&result){el('slider').value=Number(i)+1;draw();el('chart').scrollIntoView({block:'center'})}
  };
  for(const k of ['measureRows','measureLimit','measureBound'])el(k).oninput=invalidateMeasurement;
  el('measureRun').onclick=measure;
  el('template').onclick=()=>{
    if(!result)return measurementMessage('Calculate your design first.','invalid');
    save('target-measurements.csv',measureHeader+'\n'+input.map(r=>r.map(tidy).join(',')+',,').join('\n')+'\n','text/csv')
  };
  el('loadMeasurements').onclick=()=>el('measurementFile').click();
  el('measurementFile').onchange=async e=>{
    const file=e.target.files[0];if(!file)return;
    e.target.value='';invalidateMeasurement();const ticket=sampleRequest;
    try{
      if(file.size>32768)throw Error('Use a CSV of at most 32 KiB.');
      const data=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if(ticket!==sampleRequest)return;
      el('measureRows').value=data.trim();measurementMessage('Loaded '+file.name+'. Check both limits before running.')
    }catch(error){if(ticket===sampleRequest)measurementMessage(error.message,'invalid')}
  };
  el('measurementExample').onclick=()=>{
    if(!result||!fixture||el('data').value.trim()!==spec.example.trim()){
      invalidateMeasurement();
      return measurementMessage('This sample uses the starting design. Reset the design or import your own measurements.','invalid')
    }
    el('measureRows').value=spec.measuredExample.trim();
    el('measureLimit').value='1';el('measureBound').value='0.1';measure()
  };
  el('measureJSON').onclick=()=>save('endpoint-errors.json',JSON.stringify(measurement,null,2)+'\n','application/json');
  el('measureCSV').onclick=()=>save('endpoint-errors.csv',measureHeader+',miss_mm,lower_mm,upper_mm,status\n'+measurement.rows.map(r=>r.join(',')).join('\n')+'\n','text/csv');
  el('measureSource').onclick=()=>save('endpoint-errors.esk',measuredProgram)
}
