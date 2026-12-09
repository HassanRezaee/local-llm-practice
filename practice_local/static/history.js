'use strict';
// Keep complete recent turns. Never send an unpaired assistant reply or a fabricated summary.
// This module has no network or storage access.
function selectRecentContext(messages, text, limits={max_messages:11,max_chars:30000}) {
  const next={role:'user',content:text};
  const result=[next];
  let total=text.length, included=0;
  for(let i=messages.length-2;i>=0;i-=2){
    const user=messages[i], assistant=messages[i+1];
    if(user.role!=='user'||assistant.role!=='assistant')break;
    const length=user.content.length+assistant.content.length;
    if(result.length+2>limits.max_messages||total+length>limits.max_chars)break;
    result.unshift({role:'user',content:user.content},{role:'assistant',content:assistant.content});
    total+=length;included++;
  }
  return {messages:result,included,omitted:Math.max(0,Math.floor(messages.length/2)-included)};
}
if(typeof module!=='undefined')module.exports={selectRecentContext};
