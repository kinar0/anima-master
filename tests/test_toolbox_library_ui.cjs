// Maintenance responses must update the editor without another detail request.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const elements = new Map();
function node(id = '') {
  return {id, value:'', textContent:'', disabled:false, hidden:false, checked:false,
    children:[], handlers:{}, dataset:{}, classList:{toggle(){}},
    addEventListener(name, fn){this.handlers[name]=fn;},
    replaceChildren(){this.children=[];}, append(...children){this.children.push(...children);},
    querySelectorAll(){return [];}, focus(){}, select(){} };
}
const document = {handlers:{},
  getElementById(id){if(!elements.has(id)) elements.set(id,node(id));return elements.get(id);},
  createElement(){return node();}, addEventListener(name,fn){this.handlers[name]=fn;},
  querySelectorAll(){return [];} };
const $ = id => document.getElementById(id);
const row = {tag:'smile',count:100,aliases:['微笑'],definition:'嘴角上扬',trap:'',
  contrasts:[],categories:[],disabled:false,modified:false,custom:false,deprecated:''};
const original = structuredClone(row);
let stored = structuredClone(row), revision = 'r1', pending, fail = false;
const calls = [];
const snapshot = () => ({revision,total:1,page:1,pages:1,rows:[stored],categories:[],
  stats:{total:1,modified:stored.modified?1:0,disabled:0},mode:'reference',max_chars:1200,directory:'local'});
const bridge = { ready:async()=>{},
  apiGet:async(endpoint)=>{calls.push(endpoint);return endpoint==='toolbox/library'
    ? structuredClone(snapshot()) : {revision,entry:{...structuredClone(stored),original}};},
  apiPost:async(endpoint,payload)=>{
    calls.push(endpoint);
    if(fail) throw Error('词库已变化，请刷新后重试');
    assert.equal(payload.base_revision,revision);
    await new Promise(resolve=>{pending=resolve;});
    stored={...stored,...payload.entry,modified:true}; revision='r2';
    return {revision,tag:stored.tag,exists:true,entry:{...stored,original},message:'已保存'};
  }};
const context={document,window:{AstrBotPluginPage:bridge,addEventListener(){}},navigator:{},setTimeout,clearTimeout};
vm.createContext(context);
$('editor').elements=['aliases','definition','trap','contrasts','entry-categories','entry-disabled','tag','save','discard','restore'].map($);
$('state').value='all';
vm.runInContext(fs.readFileSync(path.join(__dirname,'../pages/wardrobe_toolbox/app.js'),'utf8'),context);
async function until(check) { for(let i=0;i<100;i++){if(check())return;await new Promise(setImmediate);}throw Error('UI did not settle'); }
async function run(){
  await until(()=>$('rows').children.length===1);
  $('rows').children[0].handlers.click();
  await until(()=>$('tag').value==='smile');
  $('aliases').value='笑容\n微微笑'; $('aliases').handlers.input();
  let prevented=false;
  document.handlers.keydown({ctrlKey:true,key:'s',preventDefault(){prevented=true;}});
  await until(()=>pending);
  assert.ok(prevented);
  assert.ok($('aliases').disabled);
  pending();
  await until(()=>$('status').textContent==='已保存');
  assert.equal(calls.filter(x=>x==='toolbox/entry').length,1);
  assert.equal($('aliases').value,'笑容\n微微笑');
  assert.equal($('save').textContent,'保存修改');
  assert.ok(!$('aliases').disabled && $('tag').readOnly);
  fail=true; $('aliases').value='未保存草稿'; $('aliases').handlers.input();
  $('editor').handlers.submit({preventDefault(){}});
  await until(()=>$('status').textContent.startsWith('保存失败'));
  assert.equal($('aliases').value,'未保存草稿');
  assert.ok($('save').textContent.includes('未保存'));
  assert.ok(!$('aliases').disabled);
  console.log('Toolbox UI: one detail request, Ctrl+S, save freeze, and conflict draft preservation passed.');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
