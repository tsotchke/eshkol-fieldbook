// Keep the raw device clock exact. Converting a nanosecond epoch to Number
// before subtraction can silently change the order of adjacent readings.
const separators={comma:',',semicolon:';',tab:'\t'};
const clockScales={s:0,ms:3,us:6,ns:9}, lengthScales={m:0,cm:2,mm:3,um:6};
function logFields(line,sep,lineNumber){
  const cells=[];
  const error='Malformed quoted field on line '+lineNumber+'.';
  for(let i=0;;){
    let cell='';
    if(line[i]==='"'){
      i++;
      while(true){
        const end=line.indexOf('"',i);
        demand(end>=0,error);
        cell+=line.slice(i,end);
        i=end+1;
        if(line[i]!=='"')break;
        cell+='"';i++
      }
      demand(i===line.length||line[i]===sep,error)
    }else{
      const end=line.indexOf(sep,i);
      cell=line.slice(i,end<0?line.length:end);
      demand(!cell.includes('"'),error);
      i+=cell.length
    }
    cells.push(cell.trim());
    demand(cells.length<=64,'Use at most 64 columns.');
    if(i===line.length)return cells;
    i++
  }
}
function parseInstrument(raw,delimiter){
  demand(!raw.includes('\0'),'Remove NUL characters from the file.');
  let lineCount=0;
  for(let i=0;i<raw.length;i++)if(raw[i]==='\n'||(raw[i]==='\r'&&raw[i+1]!=='\n')){
    demand(++lineCount<=50001,'Use a header followed by up to 50,000 data rows.')
  }
  const lines=raw.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').replace(/\n$/,'').split('\n');
  demand(lines.length>1&&lines.length<=50001,'Use a header followed by up to 50,000 data rows.');
  if(delimiter==='auto'){
    const valid=Object.keys(separators).filter(k=>{
      try{return logFields(lines[0],separators[k],1).length>=2}catch{return false}
    });
    demand(valid.length===1,'Choose the column separator above.');
    delimiter=valid[0]
  }
  demand(Object.hasOwn(separators,delimiter),'Choose a valid separator.');
  const sep=separators[delimiter], headers=logFields(lines.shift(),sep,1);
  demand(headers.length>=2&&new Set(headers).size===headers.length&&headers.every(h=>h&&[...h].length<=100),
    'Use 2–64 distinct column names, each up to 100 characters.');
  for(let i=0;i<lines.length;i++){
    demand(logFields(lines[i],sep,i+2).length===headers.length,'Line '+(i+2)+' has the wrong number of columns.')
  }
  return {headers,lines,delimiter}
}
function fixedLogValue(s,where){
  demand(/^[+-]?(?:\d{1,24}(?:\.\d{1,12})?|\.\d{1,12})$/.test(s),
    where+' needs a plain decimal with up to 24 whole and 12 fractional digits.');
  const [whole,frac='']=s.replace(/^[+-]/,'').split('.');
  return (s[0]==='-'?-1n:1n)*BigInt(whole+frac.padEnd(12,'0'))
}
function toMicro(value,scale){
  const divisor=10n**BigInt(6+scale),n=value<0n?-value:value;
  let integer=n/divisor;
  const extra=n%divisor;
  if(2n*extra>divisor||(2n*extra===divisor&&integer%2n===1n))integer++;
  demand(integer<1000000000000n,'Converted values must have an absolute value below 1,000,000.');
  return [Number(value<0n?-integer:integer)/1e6,Number(extra!==0n)]
}
function convertLog(table,options){
  const {time,position,time_unit,position_unit,start,count}=options;
  const tx=table.headers.indexOf(time),y=table.headers.indexOf(position);
  demand(tx>=0&&y>=0&&tx!==y,'Choose distinct columns for time and position.');
  demand(Object.hasOwn(clockScales,time_unit)&&Object.hasOwn(lengthScales,position_unit),
    'Choose a time unit and a length unit to preview your readings.');
  demand(Number.isInteger(count)&&count>=4&&count<=60,'Select 4–60 readings.');
  demand(Number.isInteger(start)&&start>=1&&start+count-1<=table.lines.length,'The selected rows must fit in this file.');
  const rows=[];
  let zero,time_origin,rounded_times=0,rounded_positions=0;
  for(let i=start-1;i<start-1+count;i++){
    const cells=logFields(table.lines[i],separators[table.delimiter],i+2);
    const x=fixedLogValue(cells[tx],'Time in data row '+(i+1));
    const z=fixedLogValue(cells[y],'Position in data row '+(i+1));
    if(!rows.length){zero=x;time_origin=cells[tx]}
    const [t,rt]=toMicro(x-zero,clockScales[time_unit]);
    const [m,rm]=toMicro(z,lengthScales[position_unit]);
    demand(!rows.length||t>rows.at(-1)[0],
      'Time must increase after rounding to microseconds. Check data row '+(i+1)+'.');
    rounded_times+=rt;rounded_positions+=rm;
    rows.push([t,m])
  }
  return {rows,start,count,time_origin,rounded_times,rounded_positions}
}
const recordedTag='Retrospective test · ';
let sourceLog='',sourceDescription='',logTable=null;
const selected=()=>({
  time:$('clockField').value,position:$('lengthField').value,
  time_unit:$('clockUnit').value,position_unit:$('lengthUnit').value,
  start:$('firstRow').valueAsNumber,count:$('rowCount').valueAsNumber
});
const mappingKeys=['clockField','clockUnit','lengthField','lengthUnit','firstRow','rowCount','reserved','logTolerance'];
function unitSuffix(name,scales){
  const suffix=name.toLowerCase().replace(/[µμ]/g,'u').replace(/[\]\)]$/,'').split(/[_\s[(]/).at(-1);
  return Object.hasOwn(scales,suffix)?suffix:''
}
function logIssue(e){
  $('importError').hidden=false;
  $('importError').textContent=e.message
}
function importAction(fn){
  return guarded(async ticket=>{
    $('importError').hidden=true;
    try{await fn(ticket)}catch(e){if(ticket===serial)logIssue(e)}
  })
}
function logPreview(){
  $('importError').hidden=true;
  $('importError').textContent='';
  $('tracePreview').hidden=true;
  $('normalized').disabled=$('startWithLog').disabled=$('saveMapping').disabled=$('backtest').disabled=true;
  if(!logTable)return;
  const options=selected(),{start,count}=options;
  $('previousRows').disabled=!Number.isInteger(start)||start<=1;
  $('nextRows').disabled=!Number.isInteger(start)||start+count>logTable.lines.length;
  try{
    const {rows,time_origin,rounded_times,rounded_positions}=convertLog(logTable,options);
    const end=start+count-1;
    const ys=rows.map(row=>row[1]),lo=Math.min(...ys),hi=Math.max(...ys);
    $('rangeSummary').textContent='Rows '+start+'–'+end+' · '+dec(rows.at(-1)[0])+' s elapsed · Clock zero '+time_origin+' '+options.time_unit;
    $('roundSummary').textContent='Position '+dec(lo)+' to '+dec(hi)+' m. Rounded '+rounded_times+' times and '+rounded_positions+' positions to six decimal places.';
    const coords=rows.map(([x,y])=>[7+586*x/rows.at(-1)[0],hi===lo?49:89-80*(y-lo)/(hi-lo)]);
    const hold=$('reserved').valueAsNumber,valid=Number.isInteger(hold)&&hold>=1&&hold<=Math.min(12,count-4);
    const split=valid?count-hold:count;
    $('logChart').innerHTML='<polyline points="'+coords.map(p=>p.join(',')).join(' ')+'" fill="none" stroke="#698286" stroke-width="2"/>'+
      coords.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="4.5" fill="'+(i>=split?'#b24c0d':'#00665f')+'"/>').join('');
    $('logChart').setAttribute('aria-label',count+' positions from '+dec(lo)+' to '+dec(hi)+' metres over '+dec(rows.at(-1)[0])+' seconds.');
    $('splitNote').textContent=valid?'Fit '+split+' readings. Test the last '+hold+' in orange.':'Choose at least 5 rows and hold out 1–12, leaving 4 to fit.';
    $('tracePreview').hidden=false;
    $('normalized').disabled=$('startWithLog').disabled=false;
    if(valid){$('backtest').disabled=false;$('saveMapping').disabled=false}
  }catch(e){logIssue(e)}
}
function mapTable(table){
  const headers=table.headers;
  for(const [field,scales] of [['clockField',clockScales],['lengthField',lengthScales]]){
    const sel=$(field);
    sel.replaceChildren(new Option('Choose column',''),...headers.map(h=>new Option(h,h)));
    const name=headers.find(h=>unitSuffix(h,scales));
    const guess=field==='clockField'?/^(?:#?time(?:stamp)?|clock|t)$/i:/^(?:position|distance|height|x|y|z)$/i;
    sel.value=name||headers.find(h=>guess.test(h))||'';
    $(field==='clockField'?'clockUnit':'lengthUnit').value=unitSuffix(sel.value,scales)
  }
  $('logStatus').textContent=sourceDescription+' · '+table.lines.length.toLocaleString('en-US')+' rows · '+table.headers.length+' columns · '+table.delimiter+' separated. Check the units before continuing.';
  $('firstRow').value='1';$('rowCount').value=String(Math.min(60,table.lines.length));
  $('firstRow').max=String(table.lines.length);
  $('reserved').value='2';$('logTolerance').value='0.02';
  logTable=table;$('mapping').hidden=false;
  logPreview()
}
function parseSource(){
  logTable=null;$('mapping').hidden=true;
  $('logStatus').textContent=sourceDescription;
  if(sourceLog)mapTable(parseInstrument(sourceLog,$('delimiter').value))
}
$('pickLog').onclick=()=>$('logFile').click();
$('logFile').onchange=importAction(async ticket=>{
  const file=$('logFile').files[0];$('logFile').value='';if(!file)return;
  sourceLog='';logTable=null;$('mapping').hidden=true;
  sourceDescription=file.name;$('logStatus').textContent=file.name;
  demand(file.size>0&&file.size<=8*1024*1024,'Choose a nonempty file up to 8 MiB.');
  const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
  if(ticket!==serial)return;
  sourceLog=text;parseSource()
});
$('sampleLog').onclick=importAction(()=>{
  const all=[...study.plan.project.history,...readSheet(study.readings)];
  sourceLog=['station,clock_ms,height_mm',...all.map(([t,y])=>['8518750',t*1000,Math.round(y*1000)].join(','))].join('\n');
  sourceDescription='The Battery · preliminary readings converted to ms and mm for this exercise';
  $('delimiter').value='auto';parseSource()
});
$('delimiter').onchange=importAction(parseSource);
for(const key of mappingKeys)$(key).addEventListener('input',()=>{
  serial++;
  if(key==='clockField')$('clockUnit').value=unitSuffix($(key).value,clockScales);
  if(key==='lengthField')$('lengthUnit').value=unitSuffix($(key).value,lengthScales);
  logPreview()
});
for(const [id,sign] of [['previousRows',-1],['nextRows',1]])$(id).onclick=importAction(()=>{
  const {start,count}=selected();
  demand(Number.isInteger(count)&&count>=4&&count<=60,'Select 4–60 readings.');
  $('firstRow').value=String(Math.max(1,Math.min(logTable.lines.length-count+1,start+sign*count)));
  logPreview()
});

function testOptions(map){
  const {reserved,tolerance_m}=map;
  demand(Number.isInteger(reserved)&&reserved>0&&reserved<=12&&map.count-reserved>=4,
    'Leave at least four training rows and hold out between one and twelve.');
  demand(numeric(tolerance_m)&&tolerance_m>=0,'Use a nonnegative error limit in metres.')
}
function settings(){
  const map={schema:'eshkol.instrument-map/1',separator:logTable.delimiter,...selected(),
    reserved:$('reserved').valueAsNumber,tolerance_m:number($('logTolerance').value)};
  convertLog(logTable,map);testOptions(map);return map
}
$('saveMapping').onclick=importAction(()=>save('instrument-settings.json',JSON.stringify(settings(),null,2)+'\n','application/json'));
$('openMapping').onclick=()=>$('mappingFile').click();
$('mappingFile').onchange=importAction(async ticket=>{
  const f=$('mappingFile').files[0];$('mappingFile').value='';if(!f)return;
  demand(f.size<=4096,'Use a settings file up to 4 KiB.');
  const text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
  if(ticket!==serial)return;
  const v=safe(text);
  demand(exact(v,'schema separator time position time_unit position_unit start count reserved tolerance_m')&&
    v.schema==='eshkol.instrument-map/1'&&v.separator===logTable.delimiter&&
    typeof v.time_unit==='string'&&typeof v.position_unit==='string','Check the settings format and separator.');
  convertLog(logTable,v);testOptions(v);
  const values=[v.time,v.time_unit,v.position,v.position_unit,v.start,v.count,v.reserved,dec(v.tolerance_m)];
  mappingKeys.forEach((k,i)=>$(k).value=String(values[i]));
  logPreview()
});
$('normalized').onclick=importAction(()=>{
  const data=convertLog(logTable,selected());
  save('motion-input.csv',sheetHeader+'\n'+csv(data.rows)+'\n','text/csv')
});
$('startWithLog').onclick=importAction(()=>{
  const {rows}=convertLog(logTable,selected());
  edit(false);
  $('history').value=csv(rows);$('instrument').open=false;
  $('question').focus()
});
$('backtest').onclick=importAction(()=>{
  const map=settings();
  const {rows}=convertLog(logTable,map),test=rows.slice(-map.reserved);
  const question=recordedTag+'Rows '+map.start+'–'+(map.start+map.count-1)+' of a recording. Fit the first '+
    (map.count-map.reserved)+' readings and check the last '+map.reserved+'. Time in seconds from the first selected reading, position in metres.';
  const project={schema:'eshkol.experiment/1',question,history:rows.slice(0,-map.reserved),
    rounds:[{offers:test.map(([x])=>[x,1]),tolerance_m:map.tolerance_m,observation:null}]};
  const predictions={schema:'eshkol.replay/1',rounds:replay(project).map(e=>e.data)};
  const plan={schema:planSchema,created_utc:new Date().toISOString(),project,predictions};
  commit(project,plan,sheetHeader+'\n'+csv(test)+'\n');
  $('instrument').open=false;
  $('batchResult').scrollIntoView({block:'start'})
});

// Standard ZIP store mode keeps the entire four-file handoff offline.
function studyArchive(files){
  const utf8=new TextEncoder(),parts=[],directory=[];
  let offset=0;
  for(const [key,value] of Object.entries(files)){
    const name=utf8.encode(key),data=utf8.encode(value);
    demand(data.length<=65536,'A file exceeds the 64 KiB receiver limit.');
    const local=new DataView(new ArrayBuffer(30));
    local.setUint32(0,0x04034b50,true);
    local.setUint16(4,20,true);
    local.setUint16(6,0x800,true);
    local.setUint16(12,33,true); // 1980-01-01, no file timestamp claim
    local.setUint32(14,crc32(data),true);
    local.setUint32(18,data.length,true);
    local.setUint32(22,data.length,true);
    local.setUint16(26,name.length,true);
    const entry=new DataView(new ArrayBuffer(46));
    entry.setUint32(0,0x02014b50,true);
    entry.setUint16(4,20,true);
    new Uint8Array(entry.buffer).set(new Uint8Array(local.buffer,4),6);
    entry.setUint32(42,offset,true);
    parts.push(local,name,data);
    directory.push(entry,name);
    offset+=30+name.length+data.length
  }
  const end=new DataView(new ArrayBuffer(22));
  end.setUint32(0,0x06054b50,true);
  end.setUint16(8,directory.length/2,true);end.setUint16(10,directory.length/2,true);
  end.setUint32(12,directory.reduce((n,b)=>n+b.byteLength,0),true);
  end.setUint32(16,offset,true);
  return new Blob([...parts,...directory,end],{type:'application/zip'})
}
$('packet').onclick=batchAction(()=>{
  demand(frozen&&scored,'Score your measurements before sharing them.');
  demand(entries.at(-1).trace.length+scored.rows.length<=60,'The receiver supports up to 60 rows in total.');
  const files={'plan.json':JSON.stringify(frozen)+'\n','observations.csv':completedCSV(),
    'trace.csv':fullTrace(),'scores.json':JSON.stringify(scored,null,2)+'\n'};
  save('forecast-data.zip',studyArchive(files),'application/zip')
});

// Read the four named data files directly into memory. This is deliberately
// limited to the ZIPs produced by Forecast and the published study fixture.
function crc32(data){
  let crc=0xffffffff;
  for(const byte of data){
    crc^=byte;
    for(let i=0;i<8;i++)crc=crc&1?(crc>>>1)^0xedb88320:crc>>>1
  }
  return (~crc)>>>0
}
async function unpackStudy(raw){
  const bad='Open an intact Forecast data ZIP containing the four original files.';
  const view=new DataView(raw);
  const word=i=>view.getUint16(i,true),long=i=>view.getUint32(i,true);
  const text=bytes=>new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  const end=raw.byteLength-22;
  demand(end>=0&&end<=270000&&long(end)===0x06054b50&&long(end+4)===0&&word(end+8)===4&&
    word(end+10)===4&&word(end+20)===0,bad);
  const boundary=long(end+16),names=new Set(['plan.json','trace.csv','observations.csv','scores.json']);
  demand(boundary+long(end+12)===end,bad);
  let local=0,entry=boundary;
  const contents=Object.create(null);
  for(let i=0;i<4;i++){
    demand(entry+46<=end&&long(entry)===0x02014b50&&long(entry+42)===local&&
      word(entry+30)===0&&word(entry+32)===0&&word(entry+34)===0,bad);
    const method=word(entry+10),crc=long(entry+16),length=long(entry+20),size=long(entry+24);
    const n=word(entry+28),start=local+30+n;
    demand([0,8].includes(method)&&[0,2048].includes(word(entry+8))&&
      size>0&&size<=65536&&entry+46+n<=end&&start+length<=boundary,bad);
    demand(long(local)===0x04034b50&&word(local+6)===word(entry+8)&&word(local+8)===method&&
      long(local+14)===crc&&long(local+18)===length&&long(local+22)===size&&
      word(local+26)===n&&word(local+28)===0,bad);
    const key=text(raw.slice(entry+46,entry+46+n));
    demand(names.delete(key)&&key.length===n&&key===text(raw.slice(local+30,start)),bad);
    let bytes=new Uint8Array(raw,start,length);
    if(method===8){
      demand(typeof DecompressionStream!=='undefined','Open this compressed example in a browser with Deflate support.');
      const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
      const reader=stream.getReader(),data=new Uint8Array(size);
      let offset=0;
      try{
        while(true){
          const {done,value}=await reader.read();if(done)break;
          demand(offset+value.length<=size,bad);
          data.set(value,offset);offset+=value.length
        }
      }finally{await reader.cancel()}
      demand(offset===size,bad);
      bytes=data
    }
    demand(bytes.length===size&&crc32(bytes)===crc,'The copy of '+key+' is damaged. Download the ZIP again.');
    contents[key]=text(bytes);
    local=start+length;entry+=46+n
  }
  demand(entry===end&&local===boundary&&names.size===0,bad);
  return contents
}
function checkPacket(doc){
  const plan=safe(doc['plan.json']),reported=safe(doc['scores.json']);
  const steps=replay(plan.project);
  validateFrozen(plan,steps);
  const result=scoreSheet(plan,steps,doc['observations.csv']);
  demand(agrees(result,reported)&&result.rows.every((r,i)=>r.observed_m===reported.rows[i].observed_m&&
    r.target_time_s===reported.rows[i].target_time_s),'The reported scores differ from the Eshkol calculation.');
  const trace=readSheet(doc['trace.csv']);
  const expected=[...steps.at(-1).trace,...result.rows.map(r=>[r.target_time_s,r.observed_m])];
  demand(trace.length===expected.length&&trace.length<=60&&trace.every(([x,y],i)=>x===expected[i][0]&&y===expected[i][1]),
    'The full trace differs from the plan or readings.');
  commit(plan.project,plan,doc['observations.csv']);
  $('packetCheck').hidden=false;
  $('instrument').open=false;
  $('batchResult').scrollIntoView({block:'start'})
}
$('returnToLog').onclick=()=>{
  $('instrument').open=true;$('instrument').scrollIntoView({block:'start'})
};
