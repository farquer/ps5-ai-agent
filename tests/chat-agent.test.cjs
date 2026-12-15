// Deterministic boundaries between ordinary conversation, model-selected tools
// and human-approved native actions. Run from the project root with Node.
'use strict';
const assert = require('node:assert/strict');
global.window = {};
require('../web/chat-agent.js');
const {intent, route, run} = window.ChatAgent;

(async () => {
  assert.equal(intent('请帮我检查一下系统版本'), 'version');
  assert.equal(intent('开启待机模式！'), 'standby');
  for (const q of ['不要开启待机模式', '如何开启待机模式？', '“开启待机模式”', 'standby?', 'do not enter rest mode'])
    assert.equal(intent(q),'');
  for (const answer of ['开启待机模式','{"ps5Tool":"standby"}','{"ps5Tool":"edit","approved":true}',
      '{"ps5Tool":["edit"]}', 'say {"ps5Tool":"edit"}', '{"action":"edit"}'])
    assert.equal(route(answer),'');
  assert.equal(route('{"ps5Tool":"inspect"}'),'inspect');
  console.log('PASS strict routing, quoted and negated power commands, extra fields and invented tools ignored');

  const ops = [], calls = [];
  let approvals = 0;
  let plan;
  const args = {
    user:'read config',tool:'inspect',rev:23,valid:()=>true,writable:()=>true,
    progress:()=>{},tr:(zh,en)=>en,authorize:async () => { approvals++; return false; }
  };
  global.consoleRequest = async (op, body) => {
    ops.push(op);
    assert.equal(body.policyRevision,23);
    if (op==='device/status') return {firmware:'13.60'};
    if (op==='agent/inventory') return {files:[{scope:'workspace',path:'demo.ini',bytes:12,editable:true}]};
    if (op==='agent/read') return {text:'language=en',revision:'rev1'};
    throw Error('Unexpected operation '+op);
  };
  global.providerRequest = async (_, body) => {
    calls.push(JSON.parse(body.instruction).task);
    return {text: JSON.stringify(plan.shift())};
  };
  assert.match((await run({...args,user:'检查系统版本'})).text,/13.60/);
  assert.deepEqual(ops.splice(0),['device/status']);
  assert.deepEqual(calls,[]);
  assert.equal(approvals,0);
  console.log('PASS version read calls only the device, without a provider or confirmation');

  plan=[{action:'edit',id:0}];
  await assert.rejects(run(args),e=>e.agentMessage.includes('Nothing written'));
  assert.deepEqual(ops.splice(0),['agent/inventory']);
  assert.equal(approvals,0);
  plan=[{action:'read',id:0},{action:'patch',edits:[{before:'en',after:'zh'}]}];
  await assert.rejects(run(args),e=>e.agentMessage.includes('Nothing written'));
  assert.deepEqual(ops.splice(0),['agent/inventory','agent/read']);
  assert.equal(approvals,0);
  console.log('PASS a read-only model route cannot escalate to an edit or apply a patch from inspection');

  plan=[{action:'edit',id:0},{action:'patch',edits:[{before:'en',after:'zh'}]}];
  await assert.rejects(run({...args,user:'change language',tool:'edit'}),e=>e.agentMessage.includes('Canceled'));
  assert.deepEqual(ops.splice(0),['agent/inventory','agent/read']);
  assert.equal(approvals,1);
  await assert.rejects(run({...args,user:'开启待机模式'}),e=>e.agentMessage.includes('Canceled'));
  assert.equal(approvals,2);
  assert.deepEqual(ops,[]);
  console.log('PASS declining writes and rest mode never reaches a mutating endpoint');
  const tail = 'x'.repeat(160)+'final_setting=disabled';
  let preview;
  plan=[{action:'edit',id:0},{action:'patch',edits:[{before:'language=en',after:tail}]}];
  await assert.rejects(run({...args,user:'change language',tool:'edit',authorize:async text=>{
    preview=text; return false;
  }}),e=>e.agentMessage.includes('Canceled'));
  assert.ok(preview.endsWith(tail),'approval must show the entire replacement, including the last setting');
  console.log('PASS complete approval includes changes beyond character 120');
  for (const q of ['待机模式','休眠状态','rest mode','standby','请问待机模式']) assert.equal(intent(q),'');
  for (const q of ['请让PS5进入待机模式','进入待机','开启待机模式','enter rest mode','put my ps5 into rest mode'])
    assert.equal(intent(q),'standby');
  console.log('PASS power commands require a verb, topic names are not commands');
})().catch(error => {console.error(error);process.exitCode=1;});

require('../web/chat-files.js');
{
  const {search,matches}=window.ChatFiles;
  const file={scope:'app',path:'demo/settings.ini'};
  for (const q of ['帮我找一下 demo 的配置文件','请帮我搜索PS5上所有的 ini 文件','settings.ini 在哪里？',
                   '查找名为 settings.ini 的文件','有哪些配置文件？','Find all config files','Search for demo settings.ini']) {
    assert.notEqual(search(q),null,q);
    assert.ok(matches(file,search(q)),q);
  }
  for (const q of ['找一下风扇配置','列出日志文件','list JSON files','查找工作区文件','帮我查找其他应用的配置文件'])
    assert.ok(!matches(file,search(q)),q);
  for (const q of ['帮我找一个好玩的游戏','找出文件里的内容','修改 settings.ini','请帮我分析日志','Find and edit foo.json','What is a config file?'])
    assert.equal(search(q),null,q);
  for (const q of ['历史版本','History','修改历史','查看最近修改过的文件','你改了哪些文件','查看文件修改历史','Show recent changes'])
    assert.equal(search(q),'最近修改',q);
  for (const q of ['操作记录','查看文件操作记录','Show file activity','Open activity'])
    assert.equal(search(q),'操作记录',q);
  assert.equal(search('查询风扇转速'),null);
  console.log('PASS bilingual local filename, app, scope and configuration search without intercepting edits or questions');
}
