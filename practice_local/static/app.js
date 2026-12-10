'use strict';
const $=id=>document.getElementById(id);
const stored=loadThreads(),refStored=loadReferences();
const state={status:null,threads:stored.threads,active:stored.active,messages:stored.threads.find(t=>t.id===stored.active)?.messages||[],remember:stored.remember,storageConfigured:stored.configured,storageMode:stored.mode,folder:null,folderCandidate:null,folderQueue:Promise.resolve(),folderEpoch:0,folderSavedAt:null,savedAt:stored.savedAt,choosingFolder:false,menuTarget:null,menuAnchor:null,renameTarget:null,refs:refStored.docs,rememberRefs:refStored.remember,busy:false,importing:false,selectedSetup:'qwen3:1.7b',os:'mac',osChosen:false,view:'chat',theme:'light',lastStatus:0,retry:null};
const titles={chat:'Chat',prompts:'Prompt ideas',setup:'Set up a model',safety:'Privacy & limits',settings:'Settings',references:'References'};
function element(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function activeThread(){return state.threads.find(t=>t.id===state.active);}
function show(view){if(!titles[view])return;closeConversationMenu();state.view=view;for(const n of Object.keys(titles))$(n+'-view').hidden=n!==view;document.querySelector('.topbar').hidden=view==='chat';$('page-title').textContent=titles[view];$('back-chat').textContent=view==='settings'?'Back to chat':'Back to settings';document.querySelectorAll('.nav').forEach(e=>{const yes=e.dataset.view===view;e.classList.toggle('active',yes);if(yes)e.setAttribute('aria-current','page');else e.removeAttribute('aria-current');});syncActions();}
function statusText(text,error=false){$('chat-status').textContent=text;$('chat-status').classList.toggle('error',error);}
function localStatus(text,error=false){$('storage-status').textContent=text;$('storage-status').classList.toggle('error',error);}
function historySnapshot(){return {threads:snapshotThreads(state.threads),active:state.active,savedAt:state.savedAt};}
async function readFolderSnapshot(dir){
 let file;try{file=await (await dir.getFileHandle(NOTE_FOLDER_FILE)).getFile();}catch(e){if(e.name==='NotFoundError')return null;throw e;}
 if(file.size>30000000)throw Error('Existing Note history is too large. The file was not changed.');
 const data=JSON.parse(await file.text()),loaded=decodeThreads(data);
 if(data.version!==1||!loaded||loaded.threads.length!==data.threads.length)throw Error('Existing Note history is invalid. The file was not changed.');
 return loaded;
}
function adoptFolderSnapshot(loaded){
 state.threads=loaded.threads;state.active=loaded.active;state.messages=activeThread()?.messages||[];state.savedAt=loaded.savedAt;
 try{localStorage.setItem(NOTE_STORAGE,JSON.stringify(historySnapshot()));}catch{localStatus('Could not update the browser copy of folder history.',true);}
 renderHistory();renderMessages(true);updateSend();
}
function folderStatus(text,error=false){$('folder-status').textContent=text;$('folder-status').classList.toggle('error',error);}
function queueFolderSave(data){
 const dir=state.folder,epoch=state.folderEpoch;if(!dir||state.storageMode!=='folder'||!state.remember)return;
 const body=JSON.stringify({version:1,...data},null,2);
 state.folderQueue=state.folderQueue.catch(()=>{}).then(async()=>{
  if(state.folder!==dir||state.folderEpoch!==epoch)return;
  try{
   if(await dir.queryPermission({mode:'readwrite'})!=='granted')throw Error('Folder permission needs to be reconnected.');
   const existing=await readFolderSnapshot(dir);if((existing?.savedAt??null)!==state.folderSavedAt)throw Error('The folder changed outside this tab. Reconnect before saving to avoid overwriting other history.');
   const file=await dir.getFileHandle(NOTE_FOLDER_FILE,{create:true});
   if(state.folder!==dir||state.folderEpoch!==epoch)return;
   const writer=await file.createWritable();try{await writer.write(body);if(state.folder!==dir||state.folderEpoch!==epoch){await writer.abort();return;}await writer.close();if(state.folder===dir&&state.folderEpoch===epoch)state.folderSavedAt=data.savedAt;}catch(e){try{await writer.abort();}catch{}throw e;}
   if(state.folder===dir&&state.folderEpoch===epoch)folderStatus('Saved to '+dir.name+'/'+NOTE_FOLDER_FILE+'. This file is not encrypted by Note.');
  }catch(e){if(state.folder===dir&&state.folderEpoch===epoch)folderStatus('Folder save failed. The folder may contain an older copy. Reconnect it in Settings. '+(e.message||''),true);}
 });
}
function persistChats(){
 if(!state.storageConfigured)return false;
 state.savedAt=new Date(Math.max(Date.now(),Date.parse(state.savedAt||'')+1||0)).toISOString();
 const data=historySnapshot();
 if(state.remember&&state.storageMode==='folder')queueFolderSave(data);
 try{
  if(state.remember){localStorage.setItem(NOTE_STORAGE,JSON.stringify(data));localStatus('Saved in this browser. Storage is not encrypted by Note.');}
  else{localStorage.removeItem(NOTE_STORAGE);localStatus('Session only. Closing the page clears the working history.');}
  return true;
 }catch{localStatus('Browser storage failed. Check your folder status or export important drafts manually.',true);statusText('Browser history could not be saved.',true);return false;}
}
function setStorage(mode){
 try{localStorage.setItem(NOTE_PREF,JSON.stringify(mode));}catch{localStatus('Storage preference could not be saved; you may be asked again next time.',true);}
 state.storageConfigured=true;state.storageMode=mode;state.remember=mode!=='session';$('remember-chats').checked=state.remember;
 if(mode!=='folder'){state.folderEpoch++;state.folder=null;state.folderCandidate=null;folderHandle('delete').catch(()=>{});folderStatus('No folder connected. Previously saved folder files remain on disk.');}
 persistChats();syncActions();
}
function finishStorage(mode){setStorage(mode);if($('storage-dialog').open)$('storage-dialog').close();}
async function chooseHistoryFolder(first=false){
 const feedback=first?$('initial-storage-status'):$('folder-status');
 if(state.busy||state.choosingFolder){feedback.textContent='Wait for the current action before changing storage.';return;}
 if(!window.showDirectoryPicker&&!state.folderCandidate){feedback.textContent='Folder selection is not supported in this browser. Choose Browser only or use a supported Chromium browser.';return;}
 state.choosingFolder=true;for(const id of ['initial-folder','initial-browser','initial-session','choose-folder','disconnect-folder','remember-chats'])$(id).disabled=true;
 try{
  let dir=state.folderCandidate,existing=!!dir;
  if(dir&&await dir.requestPermission({mode:'readwrite'})!=='granted')throw Error('Folder permission was not granted. Disconnect the old folder to choose a different one.');
  if(!dir){dir=await window.showDirectoryPicker({mode:'readwrite'});existing=false;}
  const loaded=await readFolderSnapshot(dir);
  if(state.busy||$('prompt').value.trim())throw Error('Finish or clear the current draft before connecting a folder.');
  if(loaded&&!existing){
   if(!window.confirm('This folder already has Note history. Merge it with your browser conversations? No file will be changed if you cancel.'))return;
   state.threads=mergeThreads(state.threads,loaded.threads);
   if(!state.active)state.active=loaded.active;
   state.messages=activeThread()?.messages||[];renderHistory();renderMessages(true);updateSend();
  }else if(loaded&&loaded.savedAt>state.savedAt){
   if(!window.confirm('The folder has a newer history snapshot. Restore it instead of your older browser copy? Cancel to leave both copies unchanged.'))return;
   adoptFolderSnapshot(loaded);
  }
  state.folderSavedAt=loaded?.savedAt??null;
  await folderHandle('set',dir);
  state.folderEpoch++;state.folder=dir;state.folderCandidate=dir;finishStorage('folder');
  folderStatus('Connected: '+dir.name+'. Saving local history…');
 }catch(e){feedback.textContent=e.name==='AbortError'?'Folder selection cancelled. Choose a folder or another storage option.':(e.message||'Could not connect this folder.');}finally{state.choosingFolder=false;$('initial-session').disabled=false;$('initial-folder').disabled=$('initial-browser').disabled=!$('initial-remember').checked;syncActions();}
}
async function restoreFolder(){
 if(state.storageMode!=='folder')return;
 try{
  const dir=await folderHandle('get');
  if(!dir){folderStatus('Saved folder permission unavailable. Choose or reconnect the folder.',true);return;}
  state.folderCandidate=dir;
  if(await dir.queryPermission({mode:'readwrite'})!=='granted'){folderStatus('Reconnect '+dir.name+' to resume automatic folder saving. Browser history remains available.',true);return;}
  const loaded=await readFolderSnapshot(dir);
  if(state.storageMode!=='folder'||state.choosingFolder)return;
  if(loaded&&loaded.savedAt>state.savedAt){folderStatus('The folder has a newer copy. Choose or reconnect folder to review and restore it before saving there.',true);return;}
  state.folderSavedAt=loaded?.savedAt??null;state.folder=dir;folderStatus('Connected: '+dir.name+'.');
  // Do not overwrite a folder on startup; only a subsequent explicit edit queues a save.
 }catch{folderStatus('Could not restore the folder permission. Reconnect it in Settings.',true);}
}
function showStorageSetup(){if(!state.storageConfigured&&!$('storage-dialog').open)$('storage-dialog').showModal();}
function persistReferences(){try{if(state.rememberRefs)localStorage.setItem(NOTE_REFERENCES,JSON.stringify({docs:state.refs}));else localStorage.removeItem(NOTE_REFERENCES);return true;}catch{$('reference-status').textContent='Local reference storage failed. Documents are available only in this session unless a prior saved copy remains.';return false;}}
function menuThread(){return state.threads.find(t=>t.id===state.menuTarget);}
function syncActions(){const t=menuThread(),can=!!t&&!state.busy;for(const id of ['rename-chat','delete-chat','export-chat','save-txt','save-json','save-folder'])$(id).disabled=!can||(['export-chat','save-txt','save-json','save-folder'].includes(id)&&!completeMessages(t?.messages).length);$('clear-chats').disabled=state.busy||!state.threads.length;$('remember-chats').disabled=state.busy||state.choosingFolder;$('remember-references').disabled=state.busy;$('mobile-history').disabled=state.busy;$('mobile-chat-actions').disabled=state.busy||!activeThread();$('choose-folder').disabled=state.busy||state.choosingFolder;$('disconnect-folder').disabled=state.busy||state.choosingFolder||state.storageMode!=='folder';}
function setExportFormats(expanded){$('export-formats').hidden=!expanded;$('export-chat').setAttribute('aria-expanded',String(expanded));}
function setMenuFeedback(text){$('export-status').textContent=text;$('export-status').hidden=!text;if(state.menuAnchor)positionConversationMenu();}
function closeConversationMenu(returnFocus=false){
 const anchor=state.menuAnchor;
 $('conversation-menu').hidden=true;setExportFormats(false);$('export-status').hidden=true;$('export-status').textContent='';
 if(anchor){anchor.setAttribute('aria-expanded','false');anchor.closest('.history-row')?.classList.remove('menu-open');}
 state.menuAnchor=null;state.menuTarget=null;
 if(returnFocus&&anchor?.isConnected&&!anchor.disabled)anchor.focus();
}
function positionConversationMenu(){
 const menu=$('conversation-menu'),anchor=state.menuAnchor;
 if(menu.hidden||!anchor)return;
 if(!anchor.isConnected||!anchor.getClientRects().length){closeConversationMenu();return;}
 const rect=anchor.getBoundingClientRect(),width=document.documentElement.clientWidth,height=document.documentElement.clientHeight,pad=8,gap=5;
 const list=anchor.closest('.history-list'),clip=list?.getBoundingClientRect();
 if(rect.bottom<=0||rect.top>=height||(clip&&(rect.bottom<=clip.top||rect.top>=clip.bottom))){closeConversationMenu();return;}
 const box=menu.getBoundingClientRect();
 const x=Math.max(pad,Math.min(rect.right-box.width,width-box.width-pad));
 const below=height-pad-rect.bottom-gap,above=rect.top-gap-pad;
 const y=box.height<=below||below>=above?Math.min(rect.bottom+gap,height-box.height-pad):rect.top-gap-box.height;
 menu.style.left=Math.round(x)+'px';menu.style.top=Math.round(Math.max(pad,y))+'px';
}
function openConversationMenu(id,anchor){
 if(state.busy||!state.threads.some(t=>t.id===id)||!anchor)return;
 if(state.menuTarget===id&&state.menuAnchor===anchor&&!$('conversation-menu').hidden){closeConversationMenu(true);return;}
 closeConversationMenu();state.menuTarget=id;state.menuAnchor=anchor;anchor.setAttribute('aria-expanded','true');anchor.closest('.history-row')?.classList.add('menu-open');
 syncActions();$('conversation-menu').hidden=false;positionConversationMenu();
 if(!$('conversation-menu').hidden)$('rename-chat').focus({preventScroll:true});
}
function conversationDots(button){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');
 for(const cx of [5,12,19]){const dot=document.createElementNS(ns,'circle');dot.setAttribute('cx',cx);dot.setAttribute('cy','12');dot.setAttribute('r','1.7');svg.append(dot);}button.append(svg);
}
function renderHistory(){closeConversationMenu();const list=$('history-list'),mobile=$('mobile-history');list.replaceChildren();mobile.replaceChildren(element('option','','New chat'));mobile.firstChild.value='';const sorted=[...state.threads].sort((a,b)=>b.updated.localeCompare(a.updated));if(!sorted.length)list.append(element('p','history-empty','No conversations yet'));
 for(const t of sorted){const selected=t.id===state.active,row=element('div','history-row'+(selected?' current-row':'')),b=element('button','history-item'+(selected?' current':'')),more=element('button','icon-button history-options');b.type=more.type='button';b.disabled=more.disabled=state.busy;b.title=t.title;b.append(element('strong','',t.title),element('small','',new Date(t.updated).toLocaleDateString()));if(selected)b.setAttribute('aria-current','true');b.addEventListener('click',()=>openChat(t.id));more.setAttribute('aria-label','Options for '+t.title);more.setAttribute('aria-controls','conversation-menu');more.setAttribute('aria-expanded','false');more.title='Conversation options';conversationDots(more);more.addEventListener('click',()=>openConversationMenu(t.id,more));row.append(b,more);list.append(row);const opt=element('option','',t.title);opt.value=t.id;mobile.append(opt);}mobile.value=state.active||'';syncActions();}
function discardDraft(){return !$('prompt').value.trim()||window.confirm('Discard the unsent message?');}
function openChat(id){if(state.busy)return;if(state.active===id){show('chat');return;}if(!discardDraft())return;const t=state.threads.find(x=>x.id===id);if(!t)return;state.active=t.id;state.messages=t.messages;state.retry=null;$('prompt').value='';$('use-references').checked=false;if(state.status?.models.includes(t.model))$('model').value=t.model;statusText(state.status?.models.includes(t.model)?'':'Original model unavailable. The selected local model will be used for the next reply.');persistChats();show('chat');renderHistory();renderMessages(true);updateSend();}
function startChat(check=true){if(state.busy||(check&&!discardDraft()))return false;state.active=null;state.messages=[];state.retry=null;$('prompt').value='';$('use-references').checked=false;show('chat');statusText('');persistChats();renderHistory();renderMessages(true);updateSend();return true;}
function ensureThread(text,tag){let t=activeThread();if(!t){if(state.threads.length>=100)throw Error('Conversation limit reached. Delete or export an older conversation first.');t={id:noteId(),title:chatTitle(text),model:tag,updated:new Date().toISOString(),messages:[]};state.threads.push(t);state.active=t.id;state.messages=t.messages;}if(t.messages.length>=200)throw Error('This conversation has 100 exchanges. Start a new conversation to continue.');return t;}
function updateContext(){const input=$('prompt').value.trim(),ctx=selectRecentContext(state.messages,input,state.status?.context||NOTE_LIMITS);const count=ctx.included;let text=count?count+' earlier '+(count===1?'exchange':'exchanges')+' included in the next message.':'This chat runs on your device.';$('context-label').textContent=text+(ctx.omitted?' '+ctx.omitted+' older exchange(s) outside the context.':'');}
function modelAvailable(){return state.status?.ready&&(state.status.demo||state.status.cloud_disabled_marker)&&state.status.models.includes($('model').value);}
function updateSend(){const limit=state.status?.context?.max_input_chars||NOTE_LIMITS.max_input_chars;$('prompt').maxLength=limit;$('char-count').textContent=$('prompt').value.length.toLocaleString()+' / '+limit.toLocaleString();const available=modelAvailable();$('send').disabled=state.busy||!available||!$('prompt').value.trim()||$('prompt').value.length>limit;$('model').disabled=state.busy||!available;$('new-chat').disabled=state.busy;$('prompt').disabled=state.busy;$('use-references').disabled=state.busy||!state.refs.length;document.querySelectorAll('#shortcut-buttons button').forEach(b=>b.disabled=state.busy||!available||!!$('prompt').value.trim());document.querySelectorAll('.history-item,.history-options').forEach(b=>b.disabled=state.busy);updateContext();syncActions();}
function insertPrompt(text){if(state.busy||!discardDraft())return;state.retry=null;show('chat');$('prompt').value=text;statusText('Edit the example before sending.');$('prompt').focus();updateSend();}
function promptCard(p,full){const b=element('button','prompt-card');b.type='button';if(full)b.append(element('span','category',p.category));b.append(element('strong','',p.title),element('span','',p.description));if(full)b.append(element('span','prompt-preview',p.prompt));b.setAttribute('aria-label',p.title);b.addEventListener('click',()=>insertPrompt(p.prompt));return b;}
function renderCatalog(){const s=state.status;$('quick-prompts').replaceChildren(...s.prompts.slice(0,4).map(p=>promptCard(p,false)));$('library').replaceChildren(...s.prompts.map(p=>promptCard(p,true)));$('model-cards').replaceChildren(...Object.entries(s.catalog).map(([tag,m])=>{const row=element('div','model-card'+(tag===state.selectedSetup?' selected':'')),radio=element('input');radio.type='radio';radio.name='setup-model';radio.id='setup-'+tag;radio.value=tag;radio.checked=tag===state.selectedSetup;radio.addEventListener('change',()=>{state.selectedSetup=tag;document.querySelectorAll('.model-card').forEach(e=>e.classList.toggle('selected',e.querySelector('input').checked));updateSetup(state);});const label=element('label');label.htmlFor=radio.id;label.append(element('strong','',m.label+' · '+m.size),element('p','',m.memory+' · '+m.free_gb+' GB free recommended'),element('p','',m.note));const a=element('a','','Model details ↗');a.href=m.url;a.target='_blank';a.rel='noopener noreferrer';row.append(radio,label,a);return row;}));updateSetup(state);}
async function refreshStatus(){if(state.busy)return;try{const r=await fetch('/api/status',{cache:'no-store'});if(!r.ok)throw Error();const s=await r.json();if(state.busy)return;const first=!state.status;const old=$('model').value;state.status=s;state.lastStatus=Date.now();if(first){if(s.catalog[s.preferred_model])state.selectedSetup=s.preferred_model;if(!state.osChosen&&['mac','win'].includes(s.device?.platform))state.os=s.device.platform;}
 $('model').replaceChildren(...s.models.map(m=>{const o=element('option','',s.demo?'Test fixture':s.catalog[m].label);o.value=m;return o;}));if(!s.models.length){const o=element('option','','No model installed');o.value='';$('model').append(o);}else if(s.models.includes(old))$('model').value=old;else if(s.models.includes(s.preferred_model))$('model').value=s.preferred_model;
 if(first&&activeThread()&&s.models.includes(activeThread().model))$('model').value=activeThread().model;
 const live=!s.demo&&s.ready&&s.cloud_disabled_marker&&s.models.length>0;
 $('connection-dot').className=live?'on':s.demo?'demo':'';$('connection-title').textContent=live?'Local model ready':s.demo?'UI test mode':s.setup_only?'Setup only':'Model not ready';$('connection-sub').textContent=live?'Cloud features disabled':s.demo?'No model is running':s.setup_only?'Instructions, no inference':'Follow the setup guide';$('mode-label').className='mode'+(live?' on':s.demo?' demo':'');$('mode-text').textContent=live?'On device':s.demo?'UI test only':s.setup_only?'Setup only':'Not connected';
 $('notice').hidden=live;$('notice').classList.remove('error');$('notice').textContent=s.demo?'Interface test only. Replies are scripted; no AI model is running.':s.setup_only?'Complete the setup guide to use a real local model.':s.ready?'No eligible local model installed. Open Set up a model.':'Local runtime unavailable. No message will be sent.';
 renderCatalog();renderHistory();renderMessages();updateSend();if(first&&s.setup_only)show('setup');else if(!s.setup_only)showStorageSetup();
 }catch{state.status=null;$('notice').hidden=false;$('notice').textContent='Cannot reach the local workspace. Reopen the application.';$('mode-text').textContent='Disconnected';$('mode-label').className='mode';$('connection-dot').className='';$('connection-title').textContent='Local workspace disconnected';$('connection-sub').textContent='Reopen the application';statusText('Local connection unavailable.',true);updateSend();}}

// Render only a bounded Markdown subset using DOM nodes. No HTML, remote images, or active URLs.
function inlineMarkdown(parent,text,depth=0){
 if(depth>6){parent.append(document.createTextNode(text));return;}
 const token=/(\x60[^\x60\n]+\x60|\*\*\*[^*\n]+\*\*\*|\*\*[^*\n]+\*\*|__[^_\n]+__|\*[^*\n]+\*|(?<!\w)_[^_\n]+_(?!\w)|~~[^~\n]+~~)/g;
 let at=0;
 for(const match of text.matchAll(token)){
  parent.append(document.createTextNode(text.slice(at,match.index)));
  const value=match[0];let tag='em',n=1;
  if(value.startsWith('\x60'))tag='code';else if(value.startsWith('***')){tag='strong';n=3;}else if(value.startsWith('**')||value.startsWith('__')){tag='strong';n=2;}else if(value.startsWith('~~')){tag='s';n=2;}
  const node=element(tag,tag==='code'?'note-inline-code':'');
  if(n===3){const em=element('em');inlineMarkdown(em,value.slice(3,-3),depth+1);node.append(em);}else if(tag==='code')node.textContent=value.slice(1,-1);else inlineMarkdown(node,value.slice(n,-n),depth+1);
  parent.append(node);at=match.index+value.length;
 }
 parent.append(document.createTextNode(text.slice(at)));
}
function formatMessage(body,content){
 const lines=content.replace(/\r\n?/g,'\n').replace(/^(?:[ \t]*\n)+/,'').split('\n');let list=null,code=null;
 const cells=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
 for(let i=0;i<lines.length;i++){
  const line=lines[i];
  if(/^\s*\x60{3}/.test(line)){if(code){code=null;}else{code=element('pre','note-code');body.append(code);}list=null;continue;}
  if(code){code.textContent+=(code.textContent?'\n':'')+line;continue;}
  if(line.includes('|')&&i+1<lines.length&&/^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[i+1])){
   list=null;const wrap=element('div','note-table-wrap'),table=element('table','note-table'),head=element('thead'),row=element('tr'),cols=cells(line);for(const v of cols){const th=element('th');th.scope='col';inlineMarkdown(th,v);row.append(th);}head.append(row);table.append(head);const tbody=element('tbody');i++;
   while(i+1<lines.length&&lines[i+1].includes('|')&&lines[i+1].trim()){const values=cells(lines[++i]),tr=element('tr');for(let j=0;j<cols.length;j++){const td=element('td');inlineMarkdown(td,values[j]||'');tr.append(td);}tbody.append(tr);}table.append(tbody);wrap.append(table);body.append(wrap);continue;
  }
  const item=line.match(/^\s*(?:[-*•]\s+|(\d+)[.)]\s+)(.*)$/);
  if(item){const type=item[1]?'ol':'ul';if(!list||list.tagName.toLowerCase()!==type){list=element(type,'note-list');if(item[1])list.start=Number(item[1]);body.append(list);}const li=element('li');inlineMarkdown(li,item[2]);list.append(li);continue;}
  list=null;
  const heading=line.match(/^#{1,6}\s+(.*)$/);if(heading){const h=element('h3','note-heading');inlineMarkdown(h,heading[1]);body.append(h);continue;}
  if(/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)){body.append(element('hr','note-rule'));continue;}
  const quote=line.match(/^\s*>\s?(.*)$/);if(quote){const q=element('blockquote','note-quote');inlineMarkdown(q,quote[1]);body.append(q);continue;}
  const p=element('div',line?'note-line':'note-space');inlineMarkdown(p,line);body.append(p);
 }
}
function timestamp(at){const d=new Date(at);return Number.isNaN(d.getTime())?'':d.toLocaleTimeString([], {hour:'numeric',minute:'2-digit'});}
function copyControl(m){const b=element('button','small-copy');b.type='button';b.title=m.role==='user'?'Copy your message':'Copy response';b.setAttribute('aria-label',b.title);const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');for(const [tag,attrs] of [['rect',{x:8,y:8,width:12,height:12,rx:2}],['path',{d:'M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2'}]]){const node=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);svg.append(node);}b.append(svg);const feedback=element('span','copy-feedback');feedback.setAttribute('role','status');b.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(m.content);feedback.textContent='Copied';setTimeout(()=>feedback.textContent='',1300);}catch{feedback.textContent='Copy unavailable';}});const wrap=element('span','copy-control');wrap.append(b,feedback);return wrap;}
function renderMessages(force=false){const scroll=$('scroll-area'),atBottom=scroll.scrollHeight-scroll.scrollTop-scroll.clientHeight<100;$('welcome').hidden=state.messages.length>0;$('messages').replaceChildren();for(const m of state.messages){const box=element('article','msg '+m.role),group=element('div','message-group'),body=element('div','msg-body');if(m.role==='assistant'){const avatar=element('img','assistant-avatar');avatar.src='/remy-avatar.png';avatar.alt='';box.append(avatar);formatMessage(body,m.content);}else body.textContent=m.content;const who=element('span','sr-only',m.role==='user'?'You: ':m.demo?'UI test sample: ':'Note: ');group.append(who,body);if(m.role==='assistant'&&typeof m.sources==='string'&&m.sources){const evidence=element('details','source-evidence');evidence.append(element('summary','','Reference excerpts used'),element('pre','',m.sources.trim()));group.append(evidence);}if(m.role==='assistant'&&(m.demo||m.truncated))group.append(element('div','msg-footer',m.demo?'Scripted fixture response, not model-generated.':'Reply reached the output limit. Ask for a continuation.'));const meta=element('div','message-meta'),time=element('time','',timestamp(m.at));if(m.at){time.dateTime=m.at;time.title=new Date(m.at).toLocaleString();}meta.append(time,copyControl(m));group.append(meta);box.append(group);$('messages').append(box);}
 if(state.busy)$('messages').append(element('div','pending','Note is working on your message…'));renderShortcuts();if(force||atBottom||state.busy)scroll.scrollTop=scroll.scrollHeight;}
async function copyText(text,b){try{await navigator.clipboard.writeText(text);const before=b.textContent;b.textContent='Copied';setTimeout(()=>{b.textContent=before;},1100);}catch{statusText('Clipboard access blocked. Select and copy the text manually.',true);}}
function renderShortcuts(){const last=[...state.messages].reverse().find(m=>m.role==='assistant');$('shortcuts').hidden=!last;const row=$('shortcut-buttons');row.replaceChildren();if(!last)return;for(const [label,prompt,kind] of SHORTCUTS){const b=element('button','shortcut'+(kind?' reference-shortcut':''),label);b.type='button';b.title=prompt;b.disabled=state.busy||!modelAvailable()||!!$('prompt').value.trim();b.addEventListener('click',()=>{if(kind&&!state.refs.length){show('references');$('reference-status').textContent='Add the relevant official OPQ documents first. Then return to the conversation and review the draft.';return;}const query=kind?last.content+' dossier tenue dossiers notes consentement confidentialité règlement code déontologie documentation record keeping standards':'';let wire=prompt+'\n\nDraft to revise (source text):\n'+last.content;if(kind==='accuracy'){const original=state.messages.find(m=>m.role==='user')?.content||'';wire+='\n\nOriginal user message:\n'+original;if(wire.length>(state.status?.context?.max_message_chars||NOTE_LIMITS.max_message_chars)){statusText('The original and draft are too long for a reliable comparison in one request. Compare shorter sections.',true);return;}}submitText(prompt,{wire,reference:kind==='reference',query});});row.append(b);}}
async function submitText(text,opt={}){if(state.busy||!modelAvailable()||!text.trim())return;const limits=state.status.context||NOTE_LIMITS;if(text.length>limits.max_input_chars){statusText('Message exceeds the input limit.',true);return;}
 const tag=$('model').value,token=state.status.token;let wire=opt.wire||text,refCount=0,refEvidence='';if(opt.reference||$('use-references').checked){const prior=[...state.messages].reverse().find(m=>m.role==='assistant')?.content||'';const ref=referenceRequest(state.refs,opt.query||text+' '+prior);wire+=ref.text;refCount=ref.count;refEvidence=ref.evidence;}if(wire.length>limits.max_message_chars){statusText('The draft and references exceed the context limit. Shorten the text or use fewer reference excerpts.',true);return;}const ctx=selectRecentContext(state.messages,wire,limits);let thread;try{thread=ensureThread(text,tag);}catch(e){statusText(e.message,true);return;}const wasEmpty=!state.messages.length;state.retry=null;state.messages.push({role:'user',content:text,at:new Date().toISOString()});$('prompt').value='';state.busy=true;statusText([ctx.omitted?ctx.omitted+' older exchanges omitted from the model context.':'',refCount?refCount+' local reference excerpt(s) included.':''].filter(Boolean).join(' '));renderHistory();renderMessages(true);updateSend();
 try{const response=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json','X-Practice-Token':token},body:JSON.stringify({model:tag,messages:ctx.messages})});const result=await response.json();if(!response.ok)throw Error(result.error||'Local request failed.');if(typeof result.text!=='string'||!result.text.trim())throw Error('The model did not return text.');state.messages.push({role:'assistant',content:result.text,at:new Date().toISOString(),demo:result.demo,truncated:result.truncated,sources:refEvidence});thread.model=tag;thread.updated=new Date().toISOString();statusText(result.demo?'Interface test response.':refCount?refCount+' local reference excerpt(s) were sent. Verify the cited text.':'');persistChats();
 }catch(e){state.messages.pop();if(wasEmpty){state.threads=state.threads.filter(t=>t.id!==thread.id);state.active=null;state.messages=[];}$('prompt').value=text;state.retry={text,opt};statusText(e.message||'Local request failed.',true);}finally{state.busy=false;renderHistory();renderMessages(true);updateSend();if(state.view==='chat')$('prompt').focus();}}
function exportChat(format='txt'){const t=menuThread();if(!t||!completeMessages(t.messages).length)return;const content=format==='json'?JSON.stringify({...snapshotThreads([t])[0],exported:new Date().toISOString()},null,2):threadText(t);const blob=new Blob([content],{type:format==='json'?'application/json':'text/plain;charset=utf-8'}),url=URL.createObjectURL(blob),a=element('a');a.href=url;a.download=exportName(t,format);document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);setMenuFeedback('Download requested. Check your browser’s download location.');}
async function exportFolder(){const t=menuThread();if(!t||!completeMessages(t.messages).length)return;if(!window.showDirectoryPicker){setMenuFeedback('Folder selection is not supported in this browser. Choose Text or JSON instead.');return;}try{const dir=await window.showDirectoryPicker({mode:'readwrite'});const file=await dir.getFileHandle(exportName(t),{create:true});const stream=await file.createWritable();await stream.write(threadText(t));await stream.close();if(state.menuTarget===t.id)setMenuFeedback('Saved a text copy in the selected folder: '+dir.name+'.');else statusText('Conversation exported to the selected folder.');}catch(e){const message=e.name==='AbortError'?'Folder selection cancelled.':'Could not save to that folder. Choose Text instead.';if(state.menuTarget===t.id)setMenuFeedback(message);else statusText(message);}}
function renderReferences(){const list=$('reference-list');list.replaceChildren();$('reference-count').textContent='('+state.refs.length+')';if(!state.refs.length)list.append(element('p','muted','No documents yet.'));for(const d of state.refs){const row=element('div','reference-row'),meta=element('div');meta.append(element('strong','',d.title),element('small','',d.source||'No source version supplied'),element('small','',d.text.length.toLocaleString()+' characters'));const preview=element('details','source-evidence');preview.append(element('summary','','View document text'),element('pre','',d.text));meta.append(preview);const b=element('button','link-button danger','Remove');b.type='button';b.addEventListener('click',()=>{if(state.busy||!window.confirm('Remove this reference?'))return;state.refs=state.refs.filter(x=>x.id!==d.id);persistReferences();renderReferences();updateSend();});row.append(meta,b);list.append(row);}if(!state.refs.length)$('use-references').checked=false;updateSend();}
function refStatus(text){$('reference-status').textContent=text;}
$('reference-form').addEventListener('submit',e=>{e.preventDefault();if(state.importing||state.busy)return;const doc={id:noteId(),title:$('ref-title').value.trim(),source:$('ref-source').value.trim(),text:$('ref-text').value.trim()};if(!validReference(doc)){refStatus('Enter a document title and up to 100,000 characters of public text.');return;}if(state.refs.length>=12||state.refs.reduce((n,d)=>n+d.text.length,0)+doc.text.length>500000){refStatus('Library limit reached (12 documents or 500,000 characters). Remove a document or use a shorter excerpt.');return;}state.refs.push(doc);const saved=persistReferences();$('reference-form').reset();if(saved)refStatus('Reference added to your local library.');renderReferences();});
$('ref-file').addEventListener('change',async()=>{const file=$('ref-file').files[0];if(!file||state.importing)return;state.importing=true;const button=$('reference-form').querySelector('button[type=submit]');button.disabled=true;try{let text;if(/\.pdf$/i.test(file.name)){if(file.size>4000000)throw Error('PDF exceeds the 4 MB limit. Split it locally.');if(!state.status?.token)throw Error('Local workspace unavailable.');const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});const response=await fetch('/api/references/extract',{method:'POST',headers:{'Content-Type':'application/json','X-Practice-Token':state.status.token},body:JSON.stringify({pdf:data})});const result=await response.json();if(!response.ok)throw Error(result.error);text=result.text;}else if(/\.(txt|md)$/i.test(file.name)){if(file.size>400000)throw Error('Text file is too large. Split it locally.');text=await file.text();}else throw Error('Choose a PDF, text or Markdown file.');if(!text?.trim()||text.length>100000)throw Error('The document is empty or too long. Paste a shorter excerpt.');$('ref-text').value=text;if(!$('ref-title').value)$('ref-title').value=file.name.slice(0,160);refStatus('Text extracted locally. Review it, add a source version, then select Add reference.');}catch(e){refStatus(e.message||'Could not read the local file.');}finally{state.importing=false;button.disabled=false;$('ref-file').value='';}});
$('composer').addEventListener('submit',e=>{e.preventDefault();if(!$('send').disabled){const text=$('prompt').value.trim();submitText(text,state.retry?.text===text?state.retry.opt:{});}});
$('new-chat').addEventListener('click',()=>startChat());
$('mobile-history').addEventListener('change',()=>{const id=$('mobile-history').value;if(id)openChat(id);else startChat();renderHistory();});
$('model').addEventListener('change',()=>{statusText('Model changed. The current conversation remains available.');updateSend();});
$('prompt').addEventListener('input',()=>{state.retry=null;updateSend();});$('prompt').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!$('send').disabled)$('composer').requestSubmit();}});
$('mobile-chat-actions').addEventListener('click',e=>openConversationMenu(state.active,e.currentTarget));
$('rename-chat').addEventListener('click',()=>{const t=menuThread();if(!t||state.busy)return;state.renameTarget=t.id;closeConversationMenu(true);$('chat-name').value=t.title;$('rename-dialog').showModal();$('chat-name').select();});
$('cancel-rename').addEventListener('click',()=>$('rename-dialog').close());
$('rename-form').addEventListener('submit',e=>{e.preventDefault();const t=state.threads.find(x=>x.id===state.renameTarget),name=$('chat-name').value.trim();if(t&&name&&!state.busy){t.title=name;t.updated=new Date().toISOString();persistChats();renderHistory();$('rename-dialog').close();}});
$('delete-chat').addEventListener('click',()=>{const t=menuThread();if(state.busy||!t||!window.confirm('Delete this conversation from Note? Independent exported files and backups are unaffected.'))return;closeConversationMenu(true);state.threads=state.threads.filter(x=>x.id!==t.id);if(state.active===t.id)startChat(false);else{persistChats();renderHistory();}});
$('clear-chats').addEventListener('click',()=>{if(state.busy||!window.confirm('Delete all Note conversation history? Independent exports and backups are unaffected; disconnected folder copies must be removed separately.'))return;state.threads=[];startChat(false);show('settings');});
$('remember-chats').checked=state.remember;$('remember-chats').addEventListener('change',()=>{if($('remember-chats').checked)setStorage(state.storageMode==='folder'?'folder':'browser');else{if(!window.confirm('Stop saving chats and remove browser history? Existing local folder files and exports will remain on disk.')){$('remember-chats').checked=true;return;}setStorage('session');}});
$('remember-references').checked=state.rememberRefs;$('remember-references').addEventListener('change',()=>{state.rememberRefs=$('remember-references').checked;persistReferences();});
$('export-chat').addEventListener('click',()=>{const expanded=$('export-formats').hidden;setExportFormats(expanded);setMenuFeedback('');if(expanded)$('save-txt').focus({preventScroll:true});});
$('save-txt').addEventListener('click',()=>exportChat());$('save-json').addEventListener('click',()=>exportChat('json'));$('save-folder').addEventListener('click',exportFolder);
document.addEventListener('pointerdown',e=>{if(state.menuAnchor&&!$('conversation-menu').contains(e.target)&&!state.menuAnchor.contains(e.target))closeConversationMenu();});
document.addEventListener('focusin',e=>{if(state.menuAnchor&&!$('conversation-menu').contains(e.target)&&!state.menuAnchor.contains(e.target))closeConversationMenu();});
document.addEventListener('keydown',e=>{
 if(!state.menuAnchor||$('conversation-menu').hidden)return;
 if(e.key==='Escape'){e.preventDefault();closeConversationMenu(true);return;}
 if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key)||!$('conversation-menu').contains(e.target))return;
 const buttons=[...$('conversation-menu').querySelectorAll('button:not(:disabled)')].filter(b=>!b.closest('[hidden]'));
 if(!buttons.length)return;e.preventDefault();const i=buttons.indexOf(document.activeElement);
 const next=e.key==='Home'?0:e.key==='End'?buttons.length-1:(i+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length;
 buttons[next].focus({preventScroll:true});
});
window.addEventListener('resize',positionConversationMenu);
document.addEventListener('scroll',positionConversationMenu,true);
$('initial-remember').addEventListener('change',()=>{const enabled=$('initial-remember').checked;$('initial-folder').disabled=$('initial-browser').disabled=!enabled||state.choosingFolder;});
$('initial-folder').addEventListener('click',()=>chooseHistoryFolder(true));
$('initial-browser').addEventListener('click',()=>finishStorage('browser'));
$('initial-session').addEventListener('click',()=>finishStorage('session'));
$('storage-dialog').addEventListener('cancel',e=>e.preventDefault());
$('choose-folder').addEventListener('click',()=>chooseHistoryFolder());
$('disconnect-folder').addEventListener('click',()=>{if(window.confirm('Disconnect this folder? Note will keep saving in your browser. Existing folder files remain on disk.'))setStorage('browser');});
$('back-chat').addEventListener('click',()=>show(state.view==='settings'?'chat':'settings'));
$('theme').addEventListener('click',()=>{state.theme=state.theme==='light'?'dark':'light';document.documentElement.dataset.theme=state.theme;$('theme').setAttribute('aria-label',state.theme==='dark'?'Switch to light theme':'Switch to dark theme');});
document.querySelectorAll('[data-view]:not(#back-chat)').forEach(b=>b.addEventListener('click',()=>show(b.dataset.view)));
$('os-mac').addEventListener('click',()=>{state.os='mac';state.osChosen=true;updateSetup(state);});$('os-win').addEventListener('click',()=>{state.os='win';state.osChosen=true;updateSetup(state);});
document.querySelectorAll('[data-copy]').forEach(b=>b.addEventListener('click',()=>copyText($(b.dataset.copy).textContent,b)));
window.addEventListener('focus',()=>{if(!state.busy&&!state.menuAnchor&&Date.now()-state.lastStatus>10000)refreshStatus();});
if(state.storageConfigured)localStatus(state.remember?'Browser history is enabled. Storage is not encrypted by Note.':'Session only.');renderHistory();renderReferences();renderMessages(true);restoreFolder();refreshStatus();
