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
