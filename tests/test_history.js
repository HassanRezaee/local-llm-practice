'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {selectRecentContext}=require('../practice_local/static/history.js');
const pair=i=>[{role:'user',content:`question ${i}`},{role:'assistant',content:`answer ${i}`,demo:true}];
test('first message has no fabricated history',()=>{assert.deepEqual(selectRecentContext([],'hello'),{messages:[{role:'user',content:'hello'}],included:0,omitted:0});});
test('follow-up sends actual question and answer',()=>{const c=selectRecentContext(pair(1),'shorter');assert.deepEqual(c.messages,[{role:'user',content:'question 1'},{role:'assistant',content:'answer 1'},{role:'user',content:'shorter'}]);assert.equal(c.included,1);});
test('keeps newest five complete turns',()=>{const c=selectRecentContext(Array.from({length:8},(_,i)=>pair(i)).flat(),'next');assert.equal(c.messages.length,11);assert.equal(c.messages[0].content,'question 3');assert.equal(c.omitted,3);});
test('respects char budget without splitting a pair',()=>{const p=[...pair(1),{role:'user',content:'x'.repeat(2100)},{role:'assistant',content:'y'.repeat(3500)}];const c=selectRecentContext(p,'z'.repeat(1000));assert.equal(c.included,0);assert.equal(c.omitted,2);assert.equal(c.messages.length,1);});
test('omits earliest complete turns if budget exceeded',()=>{const p=[{role:'user',content:'x'.repeat(2400)},{role:'assistant',content:'y'.repeat(3800)},...pair(2)];const c=selectRecentContext(p,'next');assert.equal(c.included,1);assert.equal(c.omitted,1);assert.equal(c.messages[0].content,'question 2');});

const {commandPrefix,formatGB}=require('../practice_local/static/setup.js');
test('Mac commands quote the real project folder, even with apostrophes',()=>{assert.equal(commandPrefix('mac',{device:{platform:'mac'},project_root:"/Users/test/Local AI's copy"}),"python3 '/Users/test/Local AI'\\''s copy/run.py'");});
test('Windows commands quote the real project path',()=>{assert.equal(commandPrefix('win',{device:{platform:'win'},project_root:"C:\\Users\\Test\\Local AI"}),"py -3 'C:\\Users\\Test\\Local AI\\run.py'");});
test('cross-platform instructions do not show a Linux path',()=>{assert.equal(commandPrefix('mac',{device:{platform:'other'},project_root:'/tmp/test'}),'python3 "$HOME/Downloads/local-llm-practice/run.py"');});
test('missing diagnostics never show zero as a measurement',()=>{assert.equal(formatGB(null),'Not available');assert.equal(formatGB(3e9),'3.0 GB');});
