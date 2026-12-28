const fmt=n=>Number(n.toPrecision(7)).toString();
let result=null,source='',editing=0;
function clear(){
  editing++;result=null;source='';
  $('result').hidden=$('tables').hidden=$('error').hidden=true;
  $('call').textContent='Run the fit to check the latest readings.';
  $('code').textContent=''
}
function chart(rows,split){
  const vs=rows.flatMap(r=>r.slice(1)),lo=Math.min(...vs),hi=Math.max(...vs);
  const x=t=>85+535*(t-rows[0][0])/(rows.at(-1)[0]-rows[0][0]);
  const y=v=>lo===hi?135:251-(v-lo)*226/(hi-lo);
  const start=(x(rows[split-1][0])+x(rows[split][0]))/2;
  let svg='<rect x="'+start+'" y="8" width="'+(635-start)+'" height="258" fill="#fcebd3"/>';
  for(const v of new Set([lo,(hi+lo)/2,hi])){
    svg+='<path stroke="#d0dfdc" d="M85 '+y(v)+'H620"/><text x="77" y="'+(y(v)+5)+'" font-size="13" text-anchor="end">'+Number(v.toPrecision(4))+'</text>'
  }
  for(const i of [2,3]){
    svg+='<polyline fill="none" stroke="'+(i===2?'#a84016':'#006860')+'" stroke-width="3" points="'+rows.map(r=>x(r[0])+','+y(r[i])).join(' ')+'"/>'
  }
  for(const [t,v] of rows)svg+='<circle cx="'+x(t)+'" cy="'+y(v)+'" r="4.5" fill="#344864" stroke="white" stroke-width="1.3"/>';
  $('chart').innerHTML=svg+'<text x="85" y="288" font-size="15">'+fmt(rows[0][0])+' s</text><text x="620" y="288" text-anchor="end" font-size="15">'+fmt(rows.at(-1)[0])+' s</text>'
}
function fit(){
  clear();
  try{
    const lines=$('samples').value.trim().split(/\r?\n/);
    if(lines[0].replace(/\s/g,'')==='time_s,position_m')lines.shift();
    fail(lines.length>=5&&lines.length<=60,'Use 5–60 readings.');
    const rows=lines.map((line,i)=>{
      const pair=line.split(',').map(t=>t.trim());
      fail(pair.length===2&&pair.every(t=>/^[+-]?(?:\d{1,6}(?:\.\d{1,6})?|\.\d{1,6})$/.test(t)),'Use two plain decimals on row '+(i+1)+'.');
      return pair.map(Number)
    });
    const n=$('field').valueAsNumber,cut=rows.length-n;
    fail(Number.isInteger(n)&&n>0&&cut>=4,'Set aside at least one reading and leave at least four for fitting.');
    fail(rows.every((r,i)=>i===0||rows[i-1][0]<r[0]),'Use strictly increasing times.');
    const vector=(name,i)=>'(define '+name+' (vector '+rows.map(r=>r[i].toFixed(6)).join(' ')+'))';
    const program=[vector('xs',0),vector('ys',1),'(define holdout '+n+')',kernel].join('\n');
    const d=evaluate(program);
    fail(d.schema==='eshkol.drag/1'&&['ok','abstain'].includes(d.status)&&d.train===cut&&d.holdout===n&&
      d.rows.length===rows.length&&d.rows.every((r,i)=>r.length===4&&r.every(Number.isFinite)&&r[0]===rows[i][0]&&r[1]===rows[i][1])&&
      d.grid.length===7&&d.grid.every(g=>Number.isFinite(g.rate_s_inv)&&Number.isFinite(g.training_mae_m))&&
      Number.isFinite(d.line_mae_m)&&Number.isFinite(d.drag_mae_m)&&
      (d.status==='abstain'?d.rate_s_inv===null:Number.isFinite(d.rate_s_inv)),'No stable estimate for these readings.');
    chart(d.rows,cut);
    const skip=d.status==='abstain',edge=d.grid_status==='edge';
    $('call').textContent=skip?'No rate resolved':edge?'Best fit at the grid edge':'Estimated decay rate';
    $('rate').textContent=skip?'—':fmt(d.rate_s_inv);
    $('straight').textContent=fmt(d.line_mae_m);$('curve').textContent=fmt(d.drag_mae_m);
    $('caption').textContent='Fit '+cut+' readings. Both errors are mean absolute errors on the last '+n+' shaded readings.';
    $('verdict').classList.toggle('warn',edge||d.drag_mae_m>d.line_mae_m);
    $('verdict').textContent=skip?'These measurements give no clear training advantage to a positive drag rate. The selected fit uses the line.':
      (edge?'The rate is at the edge of the search. ':'')+(d.drag_mae_m<d.line_mae_m?'The selected curve predicted the held-out positions more closely.':d.drag_mae_m>d.line_mae_m?'The line predicted the held-out positions more closely.':'Both fits have equal held-out error.');
    $('rates').replaceChildren(...[{rate_s_inv:0,training_mae_m:d.training_line_mae_m},...d.grid].map(g=>cell(document.createElement('tr'),[fmt(g.rate_s_inv),fmt(g.training_mae_m)])));
    $('points').replaceChildren(...d.rows.map((r,i)=>{
      const tr=cell(document.createElement('tr'),r.map(fmt));tr.classList.toggle('hold',i>=cut);return tr
    }));
    result=d;source=program;$('code').textContent=program;
    $('result').hidden=$('tables').hidden=false
  }catch(e){showError(e)}
}
function example(id){
  const lines=Array.from({length:12},(_,i)=>{
    const value=id==='line'?i*1.5:2+7*(1-Math.exp(-i/8))+(id==='push'&&i>=9?(i-8)*1.4:0);
    return i+','+value.toFixed(6)
  });
  $('samples').value=lines.join('\n');$('field').value=3;
  $('note').textContent=id==='push'?'The cart gets an extra push after the ninth reading. The fit cannot see the push.':
    id==='line'?'Synthetic trace at a steady speed.':'Synthetic cart coasting on a straight track.';
  fit()
}
for(const id of ['coast','line','push'])$(id).onclick=()=>example(id);
$('samples').oninput=()=>{clear();$('note').textContent='Custom readings.'};
$('field').oninput=clear;
$('run').onclick=fit;
$('load').onclick=()=>$('file').click();
$('file').onchange=async()=>{
  clear();const ticket=editing;
  try{
    const text=await read($('file'),16384);if(ticket!==editing||text===null)return;
    $('samples').value=text;$('note').textContent='Custom recording. Check the held-out count.';fit()
  }catch(e){if(ticket===editing)showError(e)}
};
$('export').onclick=()=>save('coast-check.esk',source);
$('json').onclick=()=>save('coast.json',JSON.stringify(result,null,2)+'\n','application/json');
$('trace').onclick=()=>save('coast.csv','time_s,position_m\n'+result.rows.map(r=>r.slice(0,2).map(x=>x.toFixed(6)).join(',')).join('\n')+'\n','text/csv');
boot().then(()=>example('coast')).catch(showError);
