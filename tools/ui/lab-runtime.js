const $=id=>document.getElementById(id);
const kernel=@@KERNEL@@;
const fail=(ok,msg)=>{if(!ok)throw Error(msg)};
const output=[],errors=[];
let vm;
const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function boot(){
  vm=await EshkolVM({wasmBinary:bytes('@@WASM@@'),eshkolModulePackBytes:bytes('@@MODULES@@'),
    stdout:v=>output.push(v),stderr:v=>errors.push(v)});
  vm.ccall('repl_init',null,[],[]);
  $('engine').textContent='Eshkol WebAssembly · offline'
}
function evaluate(source){
  fail(vm,'Wait for Eshkol to finish starting.');
  vm.ccall('repl_reset',null,[],[]);output.length=errors.length=0;
  vm.ccall('repl_eval',null,['string'],[source]);
  const decode=arr=>new TextDecoder().decode(Uint8Array.from(arr)).trim();
  if(errors.length)throw Error(decode(errors).slice(0,220));
  return JSON.parse(decode(output).split(/\r?\n/)[0])
}
function save(name,content,mime='text/plain'){
  const a=document.createElement('a'),url=URL.createObjectURL(new Blob([content],{type:mime}));
  a.download=name;a.href=url;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)
}
function showError(e){$('error').hidden=false;$('error').textContent=e.message}
function cell(row,values){
  for(const value of values){
    const td=document.createElement('td');td.textContent=value;row.append(td)
  }
  return row
}
async function read(input,maxBytes){
  const file=input.files[0];input.value='';
  if(!file)return null;
  fail(file.size>0&&file.size<=maxBytes,'File size outside the supported range.');
  return new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
}
