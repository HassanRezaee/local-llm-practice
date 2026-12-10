'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {selectRecentContext}=require('../practice_local/static/history.js');
const pair=i=>[{role:'user',content:`question ${i}`},{role:'assistant',content:`answer ${i}`,demo:true}];
test('first message has no fabricated history',()=>{assert.deepEqual(selectRecentContext([],'hello'),{messages:[{role:'user',content:'hello'}],included:0,omitted:0});});
test('follow-up sends actual question and answer',()=>{const c=selectRecentContext(pair(1),'shorter');assert.deepEqual(c.messages,[{role:'user',content:'question 1'},{role:'assistant',content:'answer 1'},{role:'user',content:'shorter'}]);assert.equal(c.included,1);});
test('keeps newest five complete turns',()=>{const c=selectRecentContext(Array.from({length:8},(_,i)=>pair(i)).flat(),'next');assert.equal(c.messages.length,11);assert.equal(c.messages[0].content,'question 3');assert.equal(c.omitted,3);});
test('respects char budget without splitting a pair',()=>{const p=[...pair(1),{role:'user',content:'x'.repeat(2100)},{role:'assistant',content:'y'.repeat(3500)}];const c=selectRecentContext(p,'z'.repeat(1000),{max_messages:11,max_chars:6000});assert.equal(c.included,0);assert.equal(c.omitted,2);assert.equal(c.messages.length,1);});
test('omits earliest complete turns if budget exceeded',()=>{const p=[{role:'user',content:'x'.repeat(2400)},{role:'assistant',content:'y'.repeat(3800)},...pair(2)];const c=selectRecentContext(p,'next',{max_messages:11,max_chars:6000});assert.equal(c.included,1);assert.equal(c.omitted,1);assert.equal(c.messages[0].content,'question 2');});

const {commandPrefix,formatGB}=require('../practice_local/static/setup.js');
test('Mac commands quote the real project folder, even with apostrophes',()=>{assert.equal(commandPrefix('mac',{device:{platform:'mac'},project_root:"/Users/test/Local AI's copy"}),"python3 '/Users/test/Local AI'\\''s copy/run.py'");});
test('Windows commands quote the real project path',()=>{assert.equal(commandPrefix('win',{device:{platform:'win'},project_root:"C:\\Users\\Test\\Local AI"}),"py -3 'C:\\Users\\Test\\Local AI\\run.py'");});
test('cross-platform instructions do not show a Linux path',()=>{assert.equal(commandPrefix('mac',{device:{platform:'other'},project_root:'/tmp/test'}),'python3 "$HOME/Downloads/local-llm-practice/run.py"');});
test('missing diagnostics never show zero as a measurement',()=>{assert.equal(formatGB(null),'Not available');assert.equal(formatGB(3e9),'3.0 GB');});

const {completeMessages,snapshotThreads,validReference,referenceChunks,retrieveReferences,referenceRequest,exportName}=require('../practice_local/static/workspace.js');
test('local snapshots omit an unfinished user turn',()=>{assert.deepEqual(completeMessages([...pair(1),{role:'user',content:'unfinished'}]),pair(1));assert.equal(snapshotThreads([{id:'test',title:'draft',model:'m',updated:'now',messages:[{role:'user',content:'pending'}]}]).length,0);});
test('local reference retrieval is grounded and bounded',()=>{const doc={id:'one',title:'Public example',source:'fictional rule',text:'[Page 2]\nConsentement confidentialité dossier.\n\n[Page 3]\nVacation schedule.'};assert.ok(validReference(doc));assert.equal(referenceChunks(doc).length,2);const r=retrieveReferences([doc],'confidentialité dossier');assert.equal(r.count,1);assert.match(r.text,/page 2/);assert.doesNotMatch(r.text,/Vacation schedule/);assert.equal(retrieveReferences([doc],'astronomy').count,0);assert.match(referenceRequest([doc],'astronomy').text,/No relevant reference/);assert.equal(exportName({id:'abc'}),'note-abc.txt');});
test('new context supports long inputs and complete recent pairs',()=>{const c=selectRecentContext(pair(1),'x'.repeat(12000));assert.equal(c.included,1);assert.equal(c.messages[2].content.length,12000);});

const {decodeThreads,mergeThreads,loadThreads}=require('../practice_local/static/workspace.js');
test('new profiles default to remembering but require a storage choice',()=>{
  const prior=global.localStorage;
  try {
    global.localStorage={getItem:()=>null};
    const s=loadThreads();assert.equal(s.remember,true);assert.equal(s.configured,false);
    global.localStorage={getItem:key=>key==='note.storage.preference.v1'?JSON.stringify('session'):null};
    const off=loadThreads();assert.equal(off.remember,false);assert.equal(off.configured,true);
  } finally {if(prior===undefined)delete global.localStorage;else global.localStorage=prior;}
});
test('folder import keeps the newer version of a conversation and retains distinct chats',()=>{
  const make=(id,updated)=>({id,title:'Synthetic',model:'m',updated,messages:pair(1)});
  const old=make('abc','2026-01-01'),newer=make('abc','2026-01-02'),other=make('def','2026-01-03');
  assert.deepEqual(mergeThreads([old],[newer,other]),[newer,other]);
  assert.equal(decodeThreads({threads:[newer],active:'abc',savedAt:'2026-01-02'}).savedAt,'2026-01-02');
  assert.equal(decodeThreads({threads:'bad'}),null);
});
