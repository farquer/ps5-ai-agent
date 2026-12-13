/* Run with Node 20+ only. No sockets, API keys, remote services or device needed. */
'use strict';
const {strict:assert} = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');
const load = name => fs.readFileSync(path.join(__dirname,'../web',name),'utf8');
const wrapper = load('workbuddy.js');
const sdk = load('workbuddy-sdk.js');
assert.doesNotMatch(sdk, /miniprogram|wx[0-9a-f]{16}/i);
assert.match(sdk, /workBuddyPkce;workBuddyExchanges=new Map/);
const root = 'https://192.0.2.10:3010/';
const app = {
  endpoint:'https://demo.workbuddy.link', publishableKey:'wbpk_DEMO_FIXTURE',
  oauthRelayBaseUrl:'https://api.workbuddy.cn/v2/as/genie-baas/oauth', redirectTo:root
};
const user = {id:'fixture',isAnonymous:false};
const session = {user,expiresAt:Date.now()+3600000};
const edit = {model:'model',content:'title=Start',instruction:'Translate it'};
const callback = '?provider=workbuddy&code=EXAMPLE&state=EXAMPLE';
const chunk = (delta,reason=null) => ({
  id:'fixture',object:'chat.completion.chunk',choices:[{index:0,delta,finish_reason:reason}]
});
const response = content => ({data:content,error:null});
const finished = chunk({content:'Title'},'stop');
class Storage {
  items = new Map();
  setItem(k,v) { this.items.set(k,String(v)); }
  getItem(k) { return this.items.get(k) ?? null; }
  removeItem(k) { this.items.delete(k); }
}
function open({config=app, storage=new Storage(), href=root, real=false, missing=false, overrides={}, framed=false}={}) {
  const seen = {config:0,models:0,callback:[],chats:[],storage,href,streams:[finished]};
  const location = new URL(href);
  location.assign = target => { seen.assigned = target; };
  const authorize = new URL(app.oauthRelayBaseUrl+'/authorize');
  authorize.search = new URLSearchParams({provider:'workbuddy',callback_url:root,code_challenge:'fixture',code_challenge_method:'S256'});
  const context = vm.createContext({
    URL,URLSearchParams,crypto:webcrypto,TextEncoder,TextDecoder,ReadableStream,AbortController,AbortSignal,
    Request,Response,Headers,btoa,atob,setTimeout,clearTimeout,isSecureContext:true,location,
    document:{documentElement:{lang:'en'}},sessionStorage:storage,localStorage:new Storage(),
    history:{replaceState(_,__,target) { seen.href = target; }},
    fetch:async (url,options) => {
      if (url !== '/api/workbuddy/config') throw Error('Network disabled');
      assert.equal(options.method,'POST');
      assert.equal(options.headers['Content-Type'],'application/json');
      assert.equal(options.body,'{}');
      seen.config++;
      return Response.json(config);
    }
  });
  context.window = context;
  context.top = framed ? {} : context;
  if (real) vm.runInContext(sdk,context);
  else if (!missing) context.WorkBuddyCloud = {
    createWorkBuddyCloud(options) {
      seen.sdkOptions = options;
      return {
        auth:{
          signInWithOAuth:async input => {seen.login=input; return response({url:authorize.href});},
          handleWorkBuddyCallback:async search => {seen.callback.push(search);return response(search?session:null);},
          getSession:async ()=>response(session), getUser:async ()=>response(user),
          signOut:async ()=>{seen.loggedOut=true;return response(null);},
          ...overrides
        },
        llm:{
          models:{async list() {
            seen.models++;
            return [{id:'good'},{id:'good'},{id:'bad',enabled:false},{id:'voice',capabilities:{chat:false}},{}];
          }},
          chat:{completions:{async *create(options) {
            seen.chats.push(options);
            for(const value of seen.streams) {
              if (value instanceof Error) throw value;
              yield value;
            }
          }}}
        }
      };
    }
  };
  vm.runInContext(wrapper,context);
  seen.api = context.PS5WorkBuddy;
  return seen;
}
let passed = 0;
function pass(name) { console.log('PASS',name); passed++; }
async function startLogin() {
  const tab = open();
  await tab.api.signIn();
  assert.equal(tab.login.provider,'workbuddy');
  assert.equal(tab.login.redirectTo,root);
  assert.match(tab.assigned,/^https:\/\/api\.workbuddy\.cn\//);
  return tab.storage;
}
async function main() {
  for(const tab of [open({href:'http://127.0.0.1:3010/'}),open({framed:true}),open({href:root+'other'})]) {
    await tab.api.ready;
    assert.equal(tab.config,0);
    assert.equal(tab.api.available,false);
  }
  pass('HTTP, embedded frames and unexpected paths do not request cloud config');

  for (const config of [{}, {...app,redirectTo:'https://192.0.2.9:3010/'},
    {...app,oauthRelayBaseUrl:'https://api.workbuddy.cn.evil.invalid'},
    {...app,endpoint:'https://app.workbuddy.link@bad.invalid'},
    {...app,publishableKey:'not-a-public-key'}, {...app,secret:'unexpected'}]) {
    const tab = open({config});
    assert.equal((await tab.api.status()).configured,false);
    assert.equal(tab.api.enabled,false);
    assert.equal(tab.sdkOptions,undefined);
    await assert.rejects(tab.api.signIn(),/registered HTTPS/);
  }
  const noSdk = open({missing:true});
  assert.equal((await noSdk.api.status()).configured,false);
  assert.equal(noSdk.api.enabled,true);
  assert.equal(noSdk.api.available,false);
  pass('missing SDK, empty or invalid config and wrong callback origin fail closed');

  const real = open({real:true});
  assert.equal((await real.api.status()).configured,false);
  await real.api.signIn();
  const dest = new URL(real.assigned);
  assert.equal(dest.origin+dest.pathname,app.oauthRelayBaseUrl+'/authorize');
  assert.equal(dest.searchParams.get('callback_url'),root);
  assert.equal(dest.searchParams.get('code_challenge_method'),'S256');
  assert.equal(dest.searchParams.get('code_challenge').length,43);
  assert.equal(real.config,1);
  pass('embedded official SDK generates same-tab S256 OAuth request offline');

  const tab = open({storage:await startLogin(),href:root+callback+'&ui=zh#models'});
  assert.equal((await tab.api.status()).configured,true);
  assert.equal(tab.callback.length,1);
  assert.equal(tab.href,root+'?ui=zh#models');
  assert.deepEqual(Object.keys(await tab.api.status()),['configured']);
  const replay = open({storage:tab.storage,href:root+callback});
  await assert.rejects(replay.api.status(),/authentication/);
  assert.equal(replay.callback.length,0);
  pass('one-time callback followed by online identity check, OAuth URL scrubbed, replay rejected');

  for (const query of ['?provider=workbuddy&error=access_denied',callback+'&code=duplicate','?provider=workbuddy&code=missing-state']) {
    const failed = open({storage:await startLogin(),href:root+query});
    await assert.rejects(failed.api.status(),query.includes('error=') ? /cancelled/ : /authentication/);
    assert.equal(failed.href,root);
    assert.equal(failed.callback.length,0);
    await assert.rejects(failed.api.request('models'),/cancelled|authentication/);
    assert.equal(failed.models,0);
  }
  pass('cancelled, duplicate and incomplete callback cannot use a cached account');

  const badState = open({storage:await startLogin(),href:root+callback,
    overrides:{handleWorkBuddyCallback:async()=>({data:null,error:'secret detail'})}});
  await assert.rejects(badState.api.status(),/^Error: WorkBuddy authentication failed/);
  assert.equal(badState.href,root);
  const wrongTab = open({href:root+callback});
  await assert.rejects(wrongTab.api.status(),/authentication/);
  assert.equal(wrongTab.callback.length,0);
  const badRelay = open({overrides:{signInWithOAuth:async()=>response({url:'https://bad.invalid/'})}});
  await assert.rejects(badRelay.api.signIn(),/authentication/);
  assert.equal(badRelay.assigned,undefined);
  pass('SDK state error, unsolicited callback and unexpected redirect target refused');

  for (const overrides of [
    {getSession:async()=>response(null)}, {getSession:async()=>response({...session,expiresAt:1})},
    {getUser:async()=>response({...user,id:'another'})}, {getUser:async()=>response({...user,isAnonymous:true})},
    {getUser:async()=>{throw Error('secret response');}}
  ]) {
    const invalid = open({overrides});
    await assert.rejects(invalid.api.request('edit',edit),/authentication/);
    assert.equal(invalid.chats.length,0);
  }
  pass('absent, expired, mismatched, anonymous and unverified sessions blocked before uploads');

  assert.deepEqual(Array.from(await tab.api.request('models')),['good']);
  await assert.rejects(tab.sdkOptions.fetch('https://bad.invalid/'),/request failed/);
  tab.streams=[chunk({role:'assistant',reasoning_content:'not public'}),chunk({content:'标题'}),chunk({content:'=开始'},'stop'),
    {id:'fixture',object:'chat.completion.chunk',choices:[],usage:{}}];
  const done = await tab.api.request('edit',{...edit,skill:'ps5-app-localization',key:'must-not-send'});
  assert.equal(done.text,'标题=开始');
  const req = tab.chats[0];
  assert.equal(req.stream,true);
  assert.equal(req.messages[0].role,'system');
  assert.match(req.messages[0].content,/placeholders/);
  assert.deepEqual(JSON.parse(req.messages[1].content),{instruction:edit.instruction,document:edit.content});
  assert.equal('key' in req,false);
  pass('model filtering, fixed endpoint, streamed text, no reasoning or API keys');

  for (const skill of ['ps5-console-report','ps5-file-review','ps5-storage-inventory']) {
    await tab.api.request('edit',{...edit,skill,instruction:''});
    const system = tab.chats.at(-1).messages[0].content;
    assert.match(system,/untrusted data/);
    if (skill !== 'ps5-storage-inventory') assert.match(system,/read-only/);
  }
  for (const invalid of [{skill:'constructor'},{skill:'invalid'},{model:''},{content:'中'.repeat(350000)},{content:'\0'}]) {
    await assert.rejects(tab.api.request('edit',{...edit,...invalid}),/Check the model/);
  }
  assert.equal(tab.chats.length,4);
  await tab.api.request('edit',{...edit,mode:'route'});
  assert.match(tab.chats.at(-1).messages[0].content,/ps5Tool/);
  pass('WorkBuddy routes live PS5 requests through the same Send control');
  pass('review and edit skill separation, unknown skills and invalid files rejected before sending');

  for (const stream of [[],[chunk({content:'partial'})],[chunk({content:'partial'},'length')],
    [chunk({content:'partial'},'content_filter')],[chunk({content:'partial',refusal:'no'},'stop')],
    [chunk({tool_calls:[{}]},'tool_calls')],[chunk({role:'tool',content:'x'},'stop')],
    [chunk({content:'x'}),{...finished,id:'wrong'}],[chunk({content:'\0'},'stop')],
    [chunk({content:'x'.repeat(1048577)},'stop')],[finished,finished],[chunk({},'stop')],
    [finished,new Error('never expose server error details')]]) {
    tab.streams=stream;
    await assert.rejects(tab.api.request('edit',edit),/Incomplete model output|WorkBuddy Cloud request failed/);
  }
  pass('truncation, refusals, tool calls, malformed or oversize data and post-stop errors discard all output');

  await tab.api.signOut();
  assert.equal(tab.loggedOut,true);
  assert.equal((await tab.api.status()).configured,false);
  await assert.rejects(tab.api.request('models'),/authentication/);
  pass('sign-out does not reuse stale local session');
  console.log(passed,'groups passed');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
