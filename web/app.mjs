import {format as strict} from "./formatter.mjs";
import {natural} from "./natural.mjs";
import {Capture,decodeFile} from "./audio.mjs";
const $=id=>document.getElementById(id);
const raw=$("raw"),out=$("output"),mode=$("mode"),engine=$("engine"),model=$("model"),mic=$("mic"),record=$("record"),stop=$("stop"),cancel=$("cancel"),status=$("status"),detail=$("detail"),warnings=$("warnings");
const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
let state="idle",serial=0,capture=null,worker=null,loaded=null,native=null,timer=null,startAt=0,original="",dirty=false,previewTimer=null,abortJob=null,retryAudio=null;
const text=(node,value)=>node.textContent=value;
const append=(before,after)=>[before.trimEnd(),after.trim()].filter(Boolean).join(mode.value==="text"?" ":"\n");
function message(a,b=""){text(status,a);text(detail,b);}
function setState(next){
 state=next;document.body.dataset.state=next;
 const busy=next!=="idle";
 record.disabled=busy&&next!=="recording";record.setAttribute("aria-pressed",String(next==="recording"));stop.disabled=next!=="recording";cancel.disabled=!busy;
 for(const node of [mode,engine,model,mic,$("fileButton"),$("devices"),$("prepare"),$("example"),$("clear"),$("format")])node.disabled=busy;
 raw.readOnly=busy;out.readOnly=busy;
 text($("recordText"),next==="recording"?"Stop dictation":next==="processing"?"Working…":"Start dictation");
 if(next==="idle"){clearInterval(timer);timer=null;$("level").style.width="0%";settingsChanged();}
 $("retry").hidden=!(next==="idle"&&retryAudio);
}
function showWarnings(list){warnings.hidden=!list.length;text(warnings,list.join("\n"));}
function formatNow(force=false,additional=[]){
 clearTimeout(previewTimer);
 text($("rawCount"),raw.value.length.toLocaleString()+" characters");
 if(dirty&&!force){text($("reviewLabel"),"Code edited · rebuild to replace");if(additional.length)showWarnings(additional);return;}
 try{
  const result=mode.value==="python"?natural(raw.value):strict(raw.value,mode.value==="python-strict"?"python":mode.value);
  out.value=result.text;dirty=false;
  text($("reviewLabel"),result.warnings.length?"Review inferred syntax":"Review before use");
  showWarnings([...additional,...result.warnings]);
 }catch(e){showWarnings([e.message]);}
}
function preview(){clearTimeout(previewTimer);previewTimer=setTimeout(()=>formatNow(),90);}
function clock(){const s=Math.min(90,Math.floor((performance.now()-startAt)/1000));text($("clock"),String(Math.floor(s/60)).padStart(2,"0")+":"+String(s%60).padStart(2,"0"));if(s>=90&&state==="recording")finish();}
function startClock(){startAt=performance.now();clock();timer=setInterval(clock,250);}
function workerInstance(){
 if(worker)return worker;
 worker=new Worker(new URL("./whisper.worker.mjs",import.meta.url),{type:"module"});return worker;
}
function killWorker(){if(abortJob){const abort=abortJob;abortJob=null;abort();}if(worker)worker.terminate();worker=null;loaded=null;}
function job(kind,id,audio){
 return new Promise((resolve,reject)=>{
  const w=workerInstance();
  const cleanup=()=>{w.removeEventListener("message",receive);w.removeEventListener("error",error);clearTimeout(timeout);if(abortJob===abort)abortJob=null;};
  const abort=()=>{cleanup();reject(Error("Cancelled"));};
  const error=e=>{cleanup();reject(Error(e.message||"Local speech runtime failed to load."));killWorker();};
  const receive=e=>{const data=e.data;if(data.id!==id)return;
   if(data.kind==="progress"){const p=data.progress?Math.round(data.progress)+"%":"";message("Preparing local speech",data.phase==="progress"?"Downloading model "+p+" · "+data.file:"Loading model files…");}
   else if(data.kind==="decoding"){message("Transcribing on this device","No audio is being uploaded.");}
   else if(data.kind==="ready"||data.kind==="result"){loaded=model.value;cleanup();resolve(data);}
   else if(data.kind==="error"){cleanup();reject(Error(data.message));}
  };
  const timeout=setTimeout(()=>{cleanup();killWorker();reject(Error("Local speech timed out. Try the balanced model or a shorter clip."));},12*60*1000);
  abortJob=abort;w.addEventListener("message",receive);w.addEventListener("error",error);
  try{w.postMessage({id,kind,model:model.value,mode:mode.value,audio},audio?[audio.buffer]:[]);}catch(e){cleanup();reject(e);}
 });
}
function allowModel(){return loaded===model.value||confirm("Relay runs Whisper locally. The first use downloads model files (roughly 80–250+ MB depending on your choice) and may take a while. Your recording is not sent to Relay or a speech server. Continue?");}
async function runLocal(audio,id){
 if(id!==serial)return;
 if(!audio.length){setState("idle");message("No audio captured","Check the microphone and try again.");return;}
 retryAudio=audio;setState("processing");message("Transcribing","Loading the local model if necessary.");
 try{
  const result=await job("transcribe",id,audio.slice());
  if(id!==serial)return;
  if(result.text){retryAudio=null;raw.value=append(original,result.text);formatNow(false,result.warning?[result.warning]:[]);message("Ready to review","Your transcript and code are editable.");}
  else{showWarnings(result.warning?[result.warning]:[]);message("No speech detected","Try a different microphone or speak closer to it.");}
 }catch(e){if(id===serial){message("Speech recognition failed",e.message);showWarnings(["The recording is held in memory so you can retry without speaking again. Nothing was uploaded."]);}}
 finally{if(id===serial)setState("idle");}
}
async function start(){
 if(state!=="idle")return;
 const id=++serial;original=raw.value;
 if(engine.value!=="whisper"){await startNative(id);return;}
 if(!allowModel())return;
 setState("starting");message("Opening microphone","Allow microphone access to start.");
 const c=new Capture(v=>{$("level").style.width=Math.round(v*100)+"%";},()=>{if(state==="recording"&&id===serial)finish();});capture=c;
 try{
  await c.start(mic.value);
  if(id!==serial){await c.cleanup();return;}
  retryAudio=null;showWarnings([]);setState("recording");startClock();message("Listening","Speak naturally. Pause between statements.");
 }catch(e){if(id===serial){capture=null;setState("idle");message("Microphone unavailable",e.message);}}
}
async function finish(){
 if(state!=="recording")return;
 const id=serial;clearInterval(timer);timer=null;
 if(native){setState("processing");message("Finishing dictation","Keeping the last recognized words.");try{native.stop();}catch{try{native.abort();}catch{}native=null;setState("idle");formatNow();}return;}
 const c=capture;capture=null;setState("processing");message("Preparing recording","Transcription runs locally.");
 try{const audio=await c.finish();await runLocal(audio,id);}catch(e){if(id===serial){setState("idle");message("Recording failed",e.message);}}
}
async function startNative(id){
 if(!Speech){message("Speech API unavailable","Choose Relay Whisper or use your keyboard microphone.");return;}
 setState("starting");
 try{
  const rec=new Speech();rec.lang="en-US";rec.continuous=true;rec.interimResults=true;rec.maxAlternatives=3;
  if(engine.value==="local"){
   if(!("processLocally" in rec)||typeof Speech.available!=="function")throw Error("This browser does not expose local speech recognition. Use Relay Whisper.");
   rec.processLocally=true;const options={langs:["en-US"],processLocally:true};
   const available=await Speech.available(options);if(id!==serial)return;
   if(available!=="available"){if(!["downloadable","downloading"].includes(available)||typeof Speech.install!=="function")throw Error("Local English recognition is not available.");message("Preparing speech","Installing browser language pack.");if(!await Speech.install(options))throw Error("Language pack installation failed.");}
  }else if(!confirm("This browser may send microphone audio to its own speech service. Relay does not operate that service. Continue?")){setState("idle");return;}
  if(id!==serial)return;
  native=rec;let final="",interim="",last="";
  rec.onstart=()=>{if(id!==serial)return;retryAudio=null;showWarnings([]);setState("recording");startClock();message("Listening","Browser speech recognition is active.");};
  rec.onresult=e=>{if(id!==serial)return;const f=[],i=[];for(let j=0;j<e.results.length;j++){const t=e.results[j][0]?.transcript||"";(e.results[j].isFinal?f:i).push(t.trim());}final=f.filter(Boolean).join(mode.value==="python"?"\n":" ");interim=i.filter(Boolean).join(" ");last=[final,interim].filter(Boolean).join(" ");raw.value=append(original,last);formatNow();};
  rec.onerror=e=>{if(id!==serial)return;serial++;native=null;setState("idle");if(last){raw.value=append(original,last);formatNow(false,["Browser recognition stopped early; review the retained partial transcript."]);}message("Speech stopped",e.error+" · Try Relay Whisper or keyboard dictation.");};
  rec.onend=()=>{if(id!==serial)return;native=null;const early=state==="recording";setState("idle");raw.value=append(original,[final,interim].filter(Boolean).join(mode.value==="python"?"\n":" "));formatNow(false,interim?["The last words were provisional; review them."]:[]);message(early?"Browser ended the recording":"Ready to review",early?"The recognized words were retained. Relay Whisper avoids this browser-specific limitation.":"Your transcript has been preserved.");};
  rec.start();
 }catch(e){if(id===serial){native=null;setState("idle");message("Speech unavailable",e.message);}}
}
async function cancelCurrent(){
 serial++;retryAudio=null;const c=capture;capture=null;const n=native;native=null;try{n?.abort();}catch{}if(c)await c.cleanup();killWorker();raw.value=original;setState("idle");formatNow();message("Cancelled","Recording discarded; previous transcript preserved.");
}
async function prepare(){if(state!=="idle"||engine.value!=="whisper"||!allowModel())return;const id=++serial;original=raw.value;setState("processing");message("Preparing local speech","Downloading or loading model files.");try{await job("prepare",id);if(id===serial)message("Voice model ready","Start dictation whenever you like.");}catch(e){if(id===serial)message("Model setup failed",e.message);}finally{if(id===serial)setState("idle");}}
async function devices(){try{const list=await navigator.mediaDevices.enumerateDevices();const current=mic.value;mic.replaceChildren(new Option("System default",""));let i=1;for(const d of list.filter(x=>x.kind==="audioinput"))mic.add(new Option(d.label||"Microphone "+i++,d.deviceId));if([...mic.options].some(o=>o.value===current))mic.value=current;}catch(e){message("Microphone list unavailable",e.message);}}
record.onclick=()=>state==="recording"?finish():start();stop.onclick=finish;
$("retry").onclick=async()=>{if(state!=="idle"||!retryAudio||!allowModel())return;engine.value="whisper";settingsChanged();original=raw.value;const id=++serial;await runLocal(retryAudio,id);};cancel.onclick=cancelCurrent;$("prepare").onclick=prepare;$("devices").onclick=devices;
$("fileButton").onclick=()=>{$("file").click();};$("file").onchange=async()=>{const file=$("file").files[0];$("file").value="";if(!file||state!=="idle")return;if(!allowModel())return;engine.value="whisper";settingsChanged();original=raw.value;const id=++serial;setState("processing");message("Reading audio file","Decoding on this device.");try{await runLocal(await decodeFile(file),id);}catch(e){if(id===serial){message("Audio file could not be decoded",e.message);setState("idle");}}};
function settingsChanged(){text($("engineBadge"),engine.value==="provider"?"Browser service":"On device");$("privacy").textContent=engine.value==="whisper"?"Whisper downloads model files and runs recognition on your device.":engine.value==="local"?"Uses the browser's on-device recognition if supported.":"The browser may process microphone audio remotely; consent is requested before every session.";$("model").disabled=engine.value!=="whisper";$("prepare").disabled=engine.value!=="whisper";$("mic").disabled=engine.value!=="whisper";}
let selectedMode=mode.value;
engine.onchange=settingsChanged;model.onchange=()=>{killWorker();message("Model selected","The next recording will prepare this model.");};mode.onchange=()=>{if(dirty&&!confirm("Replace your edited code with the new language interpretation?")){mode.value=selectedMode;return;}selectedMode=mode.value;formatNow(true);};
raw.addEventListener("input",preview);out.addEventListener("input",()=>{dirty=true;text($("reviewLabel"),"Edited");});
$("format").onclick=()=>{formatNow(true);message("Code rebuilt","Review the interpretation before copying.");};
$("example").onclick=()=>{raw.value=mode.value==="text"?"This is an ordinary dictation sample.":"def square x\nreturn x times x";formatNow(true);message("Example loaded","No microphone needed to try formatting.");};
$("clear").onclick=()=>{retryAudio=null;$("retry").hidden=true;raw.value="";out.value="";dirty=false;formatNow();message("Ready to listen","Speak naturally. Pause between statements.");};
$("copy").onclick=async()=>{if(!out.value)return;try{await navigator.clipboard.writeText(out.value);message("Copied","Paste into your editor when ready.");}catch{out.focus();out.select();message("Select and copy","Use your device's copy command.");}};
document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.code==="Space"){e.preventDefault();if(state==="idle")start();else if(state==="recording")finish();}if(e.key==="Escape"&&state!=="idle")cancelCurrent();});
window.addEventListener("pagehide",()=>{
 serial++;try{native?.abort();}catch{}native=null;
 capture?.cleanup();capture=null;retryAudio=null;killWorker();
 if(state!=="idle")message("Session ended","Review the retained transcript before continuing.");
 setState("idle");
});
// Prefer the more accurate model on desktop-class devices, including Safari where deviceMemory is absent.
const constrained=(navigator.deviceMemory&&navigator.deviceMemory<6)||/Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
model.value=constrained?"base":"small";
setState("idle");settingsChanged();formatNow();
if("serviceWorker" in navigator&&window.isSecureContext)navigator.serviceWorker.register("./sw.js").catch(()=>{});
