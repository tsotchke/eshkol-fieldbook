"""Publish the frozen experiment and both independent scores in an offline page."""
import hashlib,json,sys
from pathlib import Path
from score import HERE,run,read,check,FROZEN,close

def make(native,template,dest):
    result=run(native,HERE)
    check(close(result,read(HERE/'results.json')),'Score changed')
    src=template.read_text(encoding='utf-8')
    check(hashlib.sha256(template.read_bytes()).hexdigest()=='4e08a25594fc8c4a60a584018ac295cfd91c5bb69b619e4866328a2a286faa0e','Use forecast.html from the pinned suite.')
    def replace(needle,part):
        nonlocal src
        check(src.count(needle)==1,'Missing template block')
        src=src.replace(needle,part)
    def encoded(x):return json.dumps(x,ensure_ascii=True).replace('<','\\u003c')
    doc=read(HERE/'before.json')
    data=encoded(doc)
    a=src.index('<h1>Which reading next?</h1>')
    b=src.index('<label>Question or instructions',a)
    top='''<h1>Two forecasts for New York Harbor</h1>
<p id="intro">On 28 December 2026 we published two short-range predictions for The Battery, New York. The models had seen only the 12 preliminary water levels through 04:00 UTC. Neither was refitted between observations.</p>
<p><a href="https://github.com/tsotchke/eshkol-fieldbook/commit/@@COMMIT@@">See the predictions published at 04:09 UTC</a> · <a href="https://tidesandcurrents.noaa.gov/stationhome.html?id=8518750">NOAA station 8518750</a> · <a href="https://fieldbook.eshkol.ai/tools/forecast">Use your own data</a></p>
<section class="study">
  <h2>Could either model beat the last reading?</h2>
  <p>Try to predict the level at each time. Reveal the observations to score the forecasts against the first available readings. All times are UTC. Heights are metres above Mean Lower Low Water.</p>
  <div class="row controls"><button id="blind">Show predictions only</button><button class="go" id="unblind">Reveal and score both</button></div>
  <div class="scroll"><table><thead><tr><th>Time</th><th>Last level</th><th>Linear</th><th>Quadratic</th><th>Observed</th></tr></thead><tbody id="frozenRows"></tbody></table></div>
  <p id="overall" class="outcome" role="status"></p>
  <small>Two points from one station cannot establish a general winner. The 2 cm limit is illustrative. These preliminary data may change. This exercise is unsuitable for navigation or safety decisions.</small>
</section>
<div id="cases" hidden><select id="gallery"></select><button id="reset"></button><button id="new"></button><button id="open"></button><input type="file" id="file"></div>
'''.replace('@@COMMIT@@',FROZEN)
    replace(src[a:b],top)
    replace('</style>','''.study{margin:16px 0}.study a,main a{color:#07675e}.study .controls{margin:12px 0}.study .outcome{margin-bottom:8px}
    .study button[aria-pressed=true]{background:#006860;color:white}
    main a{overflow-wrap:anywhere}
    #read,#record,#locked,#next,#lesson,#plan{display:none!important}
    </style>''')
    replace('The three starting examples are synthetic.','The times in the calculation below are seconds since 02:54 UTC.')
    replace('<title>Eshkol Forecast</title>','<title>The Battery · Eshkol Forecast</title>')
    replace('Question or instructions','Frozen question')
    replace('Predictions</h2>','Inspect one model comparison</h2>')
    replace('Time (s), position (m)','Seconds from the start, water level (m)')
    replace('4–60 rows, in time order. For a new experiment, paste numbers without a header.','The last input precedes both targets. The simple baseline repeats it.')
    start=src.index('<script id="initial" type="application/json">')+len('<script id="initial" type="application/json">')
    end=src.index('</script>',start)
    src=src[:start]+data+src[end:]
    script=r'''
const savedStudy=@@SAVED@@;
const frozenStudy=safe($('initial').textContent);
function present(reveal,chosen=0){
  const plan=replay(frozenStudy)[0].data;
  const last=frozenStudy.history.at(-1)[1];
  const abs=[0,0,0],n=plan.choices.length;
  const rows=plan.choices.map((choice,i)=>{
    const test=savedStudy[i],obs=test.observed_m;
    const r=document.createElement('tr'),td=document.createElement('td');
    const button=document.createElement('button');button.textContent=test.target_utc.slice(11)+' UTC';
    button.setAttribute('aria-pressed',String(i===chosen));button.onclick=()=>present(reveal,i);
    td.append(button);r.append(td);
    for(const value of [last,choice[2],choice[3],reveal?obs:null]){
      const cell=document.createElement('td');cell.textContent=value===null?'Hidden':value.toFixed(4);r.append(cell)
    }
    if(reveal){
      const project=copy(frozenStudy);
      project.rounds[0].observation={index:i,value_m:obs};
      const score=replay(project)[0].data.score;
      abs[0]+=Math.abs(obs-last);abs[1]+=score.linear_error_m;abs[2]+=score.accelerated_error_m
    }
    return r
  });
  $('frozenRows').replaceChildren(...rows);
  const project=copy(frozenStudy);
  if(reveal)project.rounds[0].observation={index:chosen,value_m:savedStudy[chosen].observed_m};
  commit(project);$('choice').value=String(chosen);draw();
  $('overall').textContent=reveal?'Mean absolute error · last level '+(abs[0]*100/n).toFixed(2)+' cm · linear '+(abs[1]*100/n).toFixed(2)+' cm · quadratic '+(abs[2]*100/n).toFixed(2)+' cm.':
      'The measurements are hidden. Select a time to inspect its two predictions below.';
  if(reveal&&savedStudy.some(v=>v.flagged))$('overall').textContent+=' A NOAA quality flag was set. Inspect the record before drawing conclusions.'
}
$('blind').onclick=guarded(()=>present(false));
$('unblind').onclick=guarded(()=>present(true));
'''.replace('@@SAVED@@',encoded(result['rows']))
    replace('function bytes(s){',script+'\nfunction bytes(s){')
    replace("commit(safe($('initial').textContent));$('engine')","present(false);$('engine')")
    dest.write_text(src,encoding='utf8',newline='\n')

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('Usage: publish.py NATIVE_FOLDER forecast.html output.html')
    make(*map(Path,sys.argv[1:]))
