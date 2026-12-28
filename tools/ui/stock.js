@@DXF@@
const fmt=n=>Number(n.toPrecision(8)).toString();
const plain=n=>n.toFixed(6).replace(/0+$/,'').replace(/\.$/,'');
let result=null,rows=[],generation=0;
function clear(){
  generation++;
  result=null;$('error').hidden=$('result').hidden=true;
  $('verdict').textContent='Run the search after editing.';$('code').textContent=''
}
function number(s){
  fail(/^[+-]?(?:\d{1,6}(?:\.\d{1,6})?|\.\d{1,6})$/.test(s.trim()),'Use plain decimals with up to six places.');
  return Number(s)
}
function draw(d,err){
  const inner=Math.abs(d.a_mm-d.b_mm)+2*err,outer=d.a_mm+d.b_mm-2*err;
  const scale=156/Math.max(outer,inner,...rows.map(([x,y])=>Math.hypot(x,y)));
  let svg='<circle cx="275" cy="182" r="'+scale*outer+'" fill="#aed9cd" stroke="#137865" stroke-width="1.5"/>'+
    '<circle cx="275" cy="182" r="'+scale*inner+'" fill="#eff6f3" stroke="#137865"/>'+
    '<path d="M30 182H520M275 12V352" stroke="#7a9c98" stroke-dasharray="4 4"/>';
  for(const [i,[x,y]] of rows.entries()){
    const u=275+x*scale,v=182-y*scale;
    svg+='<circle cx="'+u+'" cy="'+v+'" r="'+(i===d.limiting_index?7:5)+'" fill="'+(i===d.limiting_index?'#bd4b12':'#123238')+'"><title>Target '+(i+1)+'</title></circle>';
    if(rows.length<=12)svg+='<text x="'+(u+10)+'" y="'+(v+5)+'" fill="#213f44" font-size="15">'+(i+1)+'</text>'
  }
  $('map').innerHTML=svg
}
function run(){
  clear();
  try{
    const ls=$('lengths').value.split(',').map(number),err=number($('bound').value);
    fail(ls.length<=24&&ls.every((v,i)=>v>=1&&v<=10000&&(!i||v>ls[i-1])),'Use 1–24 increasing lengths between 1 and 10000 mm.');
    fail(err>=0&&err<ls[0],'The error must be nonnegative and smaller than the shortest link.');
    const lines=$('points').value.trim().split(/\r?\n/);
    if(['x_mm,y_mm','x,y'].includes(lines[0].replace(/\s/g,'').toLowerCase()))lines.shift();
    fail(lines.length>=1&&lines.length<=60,'Use 1–60 targets.');
    rows=lines.map(line=>line.split(',').map(number));
    fail(rows.every(r=>r.length===2),'Expected coordinate pairs.');
    const vec=(name,values)=>'(define '+name+' (vector '+values.map(n=>n.toFixed(6)).join(' ')+'))';
    const src=[vec('xs',rows.map(r=>r[0])),vec('ys',rows.map(r=>r[1])),vec('lengths',ls),'(define err '+err.toFixed(6)+')',kernel].join('\n');
    const d=evaluate(src);
    fail(d.schema==='eshkol.stock/1'&&['feasible','infeasible'].includes(d.status)&&ls.includes(d.a_mm)&&ls.includes(d.b_mm)&&
      Number.isFinite(d.margin_mm)&&d.pair_count===ls.length*(ls.length+1)/2&&d.limiting_index>=0&&d.limiting_index<rows.length,
      'The Eshkol search did not return a valid pair.');
    const ok=d.status==='feasible';
    $('verdict').textContent=(ok?'Shortest pair':'Closest pair, still out of reach')+' · '+d.a_mm+' + '+d.b_mm+' mm';
    $('summary').classList.toggle('warn',!ok);
    $('summary').textContent=d.feasible_count+' of '+d.pair_count+' pairs work. Target '+(d.limiting_index+1)+' has '+
      fmt(Math.abs(d.margin_mm))+' mm '+(ok?'of clearance.':'of shortfall.');
    draw(d,err);
    $('dxf').disabled=!ok||d.a_mm<=5;
    $('cadNote').textContent=!ok?'No drawing for an infeasible pair.':d.a_mm<=5?'The example holes would touch or overlap.':'Check the dimensions and hole sizes before fabrication.';
    $('code').textContent=src;$('result').hidden=false;result=d
  }catch(e){showError(e)}
}
for(const id of ['lengths','bound','points'])$(id).oninput=clear;
function example(short){
  $('lengths').value=short?'60,70,80':'60,70,80,90,100,110';
  $('bound').value=1;$('points').value='40,10\n120,20\n-60,150\n0,-140';run()
}
$('example').onclick=()=>example(false);$('short').onclick=()=>example(true);
$('run').onclick=run;$('open').onclick=()=>$('file').click();
$('file').onchange=async()=>{
  clear();const id=generation;
  try{
    const data=await read($('file'),16384);
    if(id===generation&&data!==null){$('points').value=data;run()}
  }catch(e){if(id===generation)showError(e)}
};
$('targets').onclick=()=>save('targets.csv','x_mm,y_mm\n'+rows.map(r=>r.map(plain).join(',')).join('\n')+'\n','text/csv');
$('dxf').onclick=()=>save('links.dxf',profiles(result.a_mm,result.b_mm),'application/dxf');
$('json').onclick=()=>save('pair.json',JSON.stringify(result,null,2)+'\n','application/json');
$('source').onclick=()=>save('stock.esk',$('code').textContent);
boot().then(()=>example(false)).catch(showError);
