import {format} from "./formatter.mjs";
const $=id=>document.getElementById(id),raw=$("raw"),out=$("output"),mode=$("mode"),engine=$("engine"),record=$("record"),stop=$("stop"),cancel=$("cancel"),status=$("status"),warnings=$("warnings");
const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
let active=null,starting=false,timer=null,original="",serial=0;
function say(s){status.textContent=s;}
function busy(v){record.disabled=v||!Speech;stop.disabled=!v||starting;cancel.disabled=!v;engine.disabled=v;mode.disabled=v;$("clear").disabled=v;}
function update(){try{const result=format(raw.value,mode.value);out.value=result.text;warnings.textContent=result.warnings.join(" · ");say(result.warnings.length?"Review formatting warnings.":"Formatted. Review the output before using it.");}catch(e){warnings.textContent=e.message;say("Could not format transcript.");}}
function reset(){clearTimeout(timer);timer=null;active=null;starting=false;busy(false);}
async function start(){
 if(!Speech||active||starting)return;
 const id=++serial;starting=true;busy(true);original=raw.value;
 try{
  const rec=new Speech();rec.lang="en-US";rec.continuous=true;rec.interimResults=true;
  if(engine.value==="local"){
   if(!("processLocally" in rec)||typeof Speech.available!=="function")throw Error("This browser does not support on-device recognition. Use keyboard dictation, the desktop app, or explicitly choose browser speech service.");
   rec.processLocally=true;
   const options={langs:["en-US"],processLocally:true};
   const available=await Speech.available(options);
   if(id!==serial)return;
   if(available!=="available"){if(!["downloadable","downloading"].includes(available)||typeof Speech.install!=="function")throw Error("On-device English recognition is unavailable in this browser.");say("Installing the browser's English language pack…");if(!await Speech.install(options))throw Error("Language pack installation did not complete.");}
  }else if(!confirm("Your browser may send microphone audio to its speech service. Relay does not operate that service. Continue?")){reset();say("Dictation cancelled.");return;}
  if(id!==serial)return;
  active=rec;starting=false;busy(true);
  let finalized="",interim="";
  rec.onstart=()=>{if(id===serial)say("Listening…");};
  rec.onresult=e=>{if(id!==serial)return;finalized="";interim="";for(let i=0;i<e.results.length;i++){const text=e.results[i][0].transcript;if(e.results[i].isFinal)finalized+=text+" ";else interim+=text+" ";}raw.value=(original+(original?" ":"")+finalized+interim).slice(0,50000);};
  rec.onerror=e=>{if(id!==serial)return;const message="Speech unavailable ("+e.error+"). Check microphone permissions or use keyboard dictation.";serial++;reset();say(message);};
  rec.onend=()=>{if(id!==serial)return;raw.value=(original+(original&&finalized?" ":"")+finalized).trimEnd().slice(0,50000);reset();update();};
  rec.start();timer=setTimeout(()=>{if(active&&id===serial){try{active.stop();}catch{serial++;reset();}}},90000);
 }catch(e){if(id===serial){reset();say(e.message);}}
}
record.addEventListener("click",start);stop.addEventListener("click",()=>{try{active?.stop();}catch{serial++;reset();say("Dictation stopped.");}});cancel.addEventListener("click",()=>{serial++;try{active?.abort();}catch{}raw.value=original;reset();say("Recording discarded.");});
engine.addEventListener("change",()=>{$("privacy").textContent=engine.value==="local"?"On-device browser speech only. No automatic remote fallback.":"Browser speech service may process audio remotely. You will be asked before starting.";});
$("format").addEventListener("click",update);mode.addEventListener("change",update);
$("example").addEventListener("click",()=>{raw.value="define function square open parenthesis x close parenthesis colon new line indent return x times x";update();});
$("clear").addEventListener("click",()=>{raw.value="";out.value="";warnings.textContent="";say("Workspace cleared.");});
$("copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(out.value);say("Copied.");}catch{out.focus();out.select();say("Select and copy the highlighted text using your device.");}});
window.addEventListener("pagehide",()=>{serial++;try{active?.abort();}catch{}reset();});
busy(false);if(!Speech)say("Browser speech is unavailable. Use your keyboard's microphone or type the transcript, then format it.");

if("serviceWorker" in navigator&&window.isSecureContext)navigator.serviceWorker.register("./sw.js").catch(()=>{});
