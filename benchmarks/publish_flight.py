"""Build one offline, executable article from the two generated flight histories."""
from pathlib import Path
import hashlib,json,sys

def build(app,studies,output):
    html=app.read_text(encoding='utf8')
    if hashlib.sha256(app.read_bytes()).hexdigest()!='655e94f37fe8400dbeb19e4c6282f210eb71104a538be59a315a734a1c30286d':
        raise ValueError('Expected Fieldbook.html from the ecf7b84 browser build.')
    paths=sorted(studies.glob('windows-*.fieldbook.json'))
    inputs=[]
    for path in paths:
        if path.stat().st_size>131072:raise ValueError('history exceeds 128 KiB')
        inputs.append(path.read_text(encoding='utf8'))
    if len(inputs)!=2:raise ValueError('Supply the two V2_02_medium review histories.')
    def substitute(old,new):
        nonlocal html
        if html.count(old)!=1:raise ValueError('Browser source differs from pinned version')
        html=html.replace(old,new)
    substitute('<title>Eshkol Fieldbook · Experiments and comparisons</title>',
               '<title>Forecasting a flight · Eshkol Fieldbook</title>')
    a=html.index('<h1>Compare <em>revisions</em></h1>')
    b=html.index('<details id="rawBox"',a)
    substitute(html[a:b],'''<h1>Forecasting a <em>flight</em></h1>
<p class="lede">How often did a model miss by more than 5 cm? We split one flight into 115 one-second windows. Each fit sees eight positions along one axis and predicts the last two. Every point below is the average absolute error for that window.</p>
<p class="small">Source · <a target="_blank" rel="noopener noreferrer" href="https://github.com/rpng/open_vins/blob/efe488deb049f7915556e552df3519fe7105f0a0/ov_data/euroc_mav/V2_02_medium.csv">EuRoC V2_02_medium via OpenVINS</a> · <a target="_blank" rel="noopener noreferrer" href="https://github.com/tsotchke/eshkol-fieldbook/blob/892b0f4/benchmarks/FLIGHT.md">Method and replay instructions</a></p>
<section id="flight">
  <h2>Compare all 115 windows</h2>
  <div class="bar">
    <label>Mean error limit (m) <input type="text" id="flightLimit" value="0.05" maxlength="16" inputmode="decimal"></label>
    <button id="flightApply" class="main">Recalculate all three</button>
  </div>
  <p id="flightMessage" role="status">Starting Eshkol…</p>
  <div id="flightModels"></div>
  <div class="bar"><label>Inspect windows <select id="flightBatch"><option value="0">0–59</option><option value="1">60–114</option></select></label><strong id="flightWhich"></strong></div>
  <p class="small">The limit is illustrative. Choose a model to inspect its errors against zero below. The two batches keep the original time order. This is a retrospective test of one coordinate on one trajectory.</p>
</section>
''')
    substitute('</style>','''#flight{margin:18px 0;padding:16px;border:1px solid var(--rule);border-radius:12px;background:#fffef9}
#flight input{width:7em;padding:6px;border:1px solid var(--rule);border-radius:5px}
#flightModels{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin:12px 0;gap:9px}
#flightModels button{font-weight:500;text-align:left;min-width:0;overflow-wrap:anywhere}
#flightModels b{display:block;font:normal 28px Georgia,serif;margin-top:6px}
#flightModels [aria-pressed=true]{color:white;background:var(--ink)}
@media(max-width:600px){#flightModels{grid-template-columns:1fr}#flightModels b{font-size:22px}}
</style>''')
    script=r'''
const flightFiles=@@BATCHES@@;
const flight=id=>$('flight'+id);
let batches=[],selectedModel=2;
function chooseModel(index){
  if(!batches.length||!reviewCanReplace())return;
  const batch=batches[Number(flight('Batch').value)];
  selectedModel=index;
  reviewInstall(batch,false);
  reviewShow(index);
  reviewMessage('Eshkol recalculated this batch. Save history to take the readings and current limit with you.');
  flight('Which').textContent=batch.results[index].name;
  [...flight('Models').children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)))
}
async function calculateFlight(){
  if(!reviewCanReplace()||reviewState.busy)return;
  flight('Limit').readOnly=true;flight('Apply').disabled=true;flight('Batch').disabled=true;
  flight('Message').textContent='Calculating…';
  try{
    const limit=micro(flight('Limit').value.trim());
    checkRule(limit,0);
    const loaded=[];
    for(const file of flightFiles){
      const {doc}=decodeReview(file);
      for(const r of doc.revisions)r.atol=decimalText(limit);
      loaded.push(await evaluateHistory(JSON.stringify(doc)))
    }
    const count=loaded.reduce((n,item)=>n+item.doc.baseline.values.length,0);
    reviewNeed(count===115 && loaded.every(item=>item.results.length===3),'Expected the complete flight study.');
    batches=loaded;
    const buttons=batches[0].results.map((r,i)=>{
      const n=batches.reduce((sum,b)=>sum+b.results[i].comparison.outside,0);
      const b=document.createElement('button'),num=document.createElement('b');
      b.textContent=r.name;
      num.textContent=n+' / '+count;
      b.append(num);b.onclick=()=>chooseModel(i);return b
    });
    flight('Models').replaceChildren(...buttons);
    flight('Message').textContent='Windows exceeding '+decimalText(limit)+' m, calculated in Eshkol.';
    chooseModel(selectedModel)
  }catch(error){flight('Message').textContent=error.message}
  finally{flight('Limit').readOnly=false;flight('Apply').disabled=false;flight('Batch').disabled=!batches.length}
}
flight('Limit').oninput=()=>{
  batches=[];flight('Models').replaceChildren();flight('Batch').disabled=true;
  flight('Message').textContent='Recalculate to apply this limit. The table below still shows the previous comparison.'
};
flight('Batch').onchange=()=>chooseModel(selectedModel);
flight('Apply').onclick=calculateFlight;
'''
    script=script.replace('@@BATCHES@@',json.dumps(inputs).replace('<','\\u003c'))
    substitute('start().then(()=>{',script+'\nstart().then(()=>{')
    substitute("  if(location.hash==='#compare'&&!$('compareMode').disabled)mode(true)",
               "  if(location.hash!=='#project'&&!$('compareMode').disabled){mode(true);calculateFlight()}")
    output.write_text(html,encoding='utf8',newline='\n')

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('Usage: publish_flight.py Fieldbook.html studies-folder flight.html')
    build(*map(Path,sys.argv[1:]))
