'use strict';
// OS-specific beginner setup. All commands are local strings; nothing is executed by the browser.
const OS_GUIDE={
 mac:{python:'python3 --version',pythonLink:'https://www.python.org/downloads/macos/',ollamaLink:'https://ollama.com/download/mac',requirements:'Use macOS 14 or newer. Download the macOS Python installer (3.10 or newer), open the .pkg file and follow the installer. Download Ollama, move it to Applications if prompted, open it, and allow its command-line installation when offered.',detail:'In Finder, open Downloads and double-click the ZIP. Keep the extracted folder. Open Ollama once from Applications before continuing.',open:'Press Command (⌘) + Space to open Spotlight. Type Terminal, then press Return. A window opens with a prompt that usually ends in % or $.',terminal:'Terminal · macOS',prompt:'you@MacBook ~ %',paste:'Click Copy beside each command. Click inside Terminal, press Command (⌘) + V to paste, then press Return. Do not copy the example prompt symbol.',help:'https://support.apple.com/en-ca/guide/terminal/apd5265185d-f365-44cb-8b09-71a064a42125/mac',disconnect:'Click the Wi-Fi icon in the menu bar and switch Wi-Fi off. Unplug Ethernet or tethering if connected. Keep Terminal open, then run this command.',store:'The usual Ollama model folder on Mac is ~/.ollama/models (inside your home folder). The folder may be hidden in Finder. Do not manually delete its individual files.'},
 win:{python:'py -3 --version',pythonLink:'https://www.python.org/downloads/windows/',ollamaLink:'https://ollama.com/download/windows',requirements:'Use a supported Windows version (Ollama requires Windows 10 22H2 or newer). Download the Python Windows installer (3.10 or newer) and enable the PATH option if offered. Allow at least 4 GB for Ollama itself, in addition to the model and Python. Run the Ollama Windows installer, then open Ollama.',detail:'In File Explorer (Windows key + E), open Downloads, right-click the ZIP, select Extract All, and confirm the destination. Do not run files from inside the ZIP.',open:'Press the Windows key (⊞). Type Windows PowerShell, then press Enter on the Windows PowerShell result. Do not choose Run as administrator. The prompt usually starts with PS.',terminal:'Windows PowerShell',prompt:'PS C:\\Users\\You>',paste:'Click Copy beside each command. Click in PowerShell and press Ctrl + V to paste, then Enter. If Ctrl + V is unavailable, right-click to paste. Do not copy the example PS prompt.',help:'https://learn.microsoft.com/en-us/powershell/scripting/windows-powershell/starting-windows-powershell',disconnect:'Open Quick Settings (Windows key + A), turn Wi-Fi off, and unplug Ethernet or tethering if connected. Keep PowerShell open, then run this command.',store:'The usual Ollama model folder on Windows is %USERPROFILE%\\.ollama\\models. Do not manually delete its individual files.'}
};
const qsh=s=>"'"+s.replace(/'/g,"'\\''")+"'";
const qps=s=>"'"+s.replace(/'/g,"''")+"'";
function commandPrefix(os,status){
  if(status?.device?.platform===os&&status.project_root){
    return os==='mac'?'python3 '+qsh(status.project_root+'/run.py'):'py -3 '+qps(status.project_root+'\\run.py');
  }
  return os==='mac'?'python3 "$HOME/Downloads/local-llm-practice/run.py"':'py -3 "$HOME\\Downloads\\local-llm-practice\\run.py"';
}
function formatGB(n,base=1e9,unit='GB'){return typeof n==='number'&&Number.isFinite(n)&&n>=0?(n/base).toFixed(1)+' '+unit:'Not available';}
function updateSetup(state){
 const os=state.os,guide=OS_GUIDE[os],prefix=commandPrefix(os,state.status),tag=state.selectedSetup;
 const set=(id,text)=>document.getElementById(id).textContent=text;
 set('install-os',guide.requirements);set('install-detail',guide.detail);set('open-terminal',guide.open);set('terminal-title',guide.terminal);set('terminal-prompt',guide.prompt);set('paste-instruction',guide.paste);set('python-command',guide.python);set('disconnect-instruction',guide.disconnect);
 document.getElementById('python-link').href=guide.pythonLink;document.getElementById('ollama-link').href=guide.ollamaLink;document.getElementById('os-help').href=guide.help;
 set('doctor-command',prefix+' doctor --model '+tag);set('install-command',prefix+' pull --model '+tag);set('verify-command',prefix+' verify --model '+tag);set('launch-command',prefix+' --model '+tag);set('example-model',tag);set('remove-model','ollama rm '+tag);
 const d=state.status?.device, m=state.status?.catalog?.[tag];
 set('model-store',guide.store+(d?.custom_model_store?' This computer has an OLLAMA_MODELS override; the doctor command shows the actual location.':''));
 set('device-os',d?`${d.os} ${d.os_version}`:'Check with the doctor command');set('disk-value',formatGB(d?.free_bytes));set('ram-value',formatGB(d?.memory_bytes,2**30,'GiB'));set('python-value',d?.python||'Not available');set('device-note',d?.platform===os?'Measured locally at the last status check. The model drive is the drive containing your Ollama model store.':'Measurements describe the computer running this page, not a different Mac or Windows device.');
 if(m){
  set('doctor-example',`${guide.prompt} [paste the doctor command]\nPython: 3.12.x\nOllama executable: found\nFree disk on model drive: 20.0 GB\nInstalled memory: 16.0 GiB\n${tag}: approx. ${m.size} download; aim for ${m.free_gb} GB free.`);
  const installed=state.status?.ready&&!state.status.demo&&state.status.models.includes(tag);const lowDisk=typeof d?.free_bytes==='number'&&d.free_bytes<m.free_gb*1e9;const lowMem=typeof d?.memory_bytes==='number'&&d.memory_bytes<m.ram_gib*2**30;const relevant=d?.platform===os;
  const advice=installed?`${tag} is already installed. No new download needed.`: `Download about ${m.size}. After installing Python and Ollama, aim for at least ${m.free_gb} GB free before downloading; ${m.ram_gib} GiB RAM is a suggested starting point, not a guarantee.`;
  const warnings=relevant&&!installed&&lowDisk?' Free disk space first.':'';const mem=relevant&&lowMem?' This computer is below the suggested memory amount; try a smaller model.':'';
  set('disk-advice',advice+warnings+mem);document.getElementById('disk-advice').classList.toggle('warning',!!(warnings||mem));
 }
 document.getElementById('os-mac').setAttribute('aria-pressed',String(os==='mac'));document.getElementById('os-win').setAttribute('aria-pressed',String(os==='win'));
}

if(typeof module!=='undefined')module.exports={commandPrefix,formatGB};
