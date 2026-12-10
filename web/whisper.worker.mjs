// The model runs in this worker. Audio is never included in a network request.
import { pipeline, env } from "./vendor/transformers.min.js";
env.allowLocalModels=false;
env.useBrowserCache=true;
env.backends.onnx.wasm.wasmPaths=new URL("./vendor/",import.meta.url).href;
env.backends.onnx.wasm.numThreads=1;
env.backends.onnx.wasm.proxy=false;
const MODELS={
 base:["Xenova/whisper-base.en","95bf40a508535962c6483ead40270b2e32267508"],
 small:["Xenova/whisper-small.en","fa16a75f5d91e83ecb6a2ccb690f14d91ef00ca4"]
};
let recognizer=null, loaded=null, busy=false;
const RATE=16000;
function send(kind,id,extra={}){self.postMessage({kind,id,...extra});}
async function load(model,id){
 if(!Object.prototype.hasOwnProperty.call(MODELS,model))throw Error("Unknown local model");
 if(loaded===model&&recognizer)return;
 if(recognizer){await recognizer.dispose();recognizer=null;loaded=null;}
 const [name,revision]=MODELS[model];
 recognizer=await pipeline("automatic-speech-recognition",name,{
   revision,device:"wasm",dtype:"q8",progress_callback:p=>send("progress",id,{phase:p.status,file:p.file||"",progress:Math.max(0,Math.min(100,Number(p.progress)||0))})
 });
 loaded=model;
}
function normalized(value){return String(value||"").replace(/\s+/g,"").toLowerCase();}
function transcript(result,mode){
 const original=String(result.text||"").trim();
 if(mode!=="python"||!Array.isArray(result.chunks)||!result.chunks.length)return original;
 let text="",previous=null;
 for(const chunk of result.chunks){
   const [start,end]=Array.isArray(chunk.timestamp)?chunk.timestamp:[null,null];
   const phrase=String(chunk.text||"");
   if(!phrase.trim())continue;
   const boundary=previous!==null&&Number.isFinite(start)&&start-previous>=0.65;
   if(text&&boundary)text+="\n"+phrase.trimStart();
   else if(text&&!/\s$/.test(text)&&!/^\s|^[.,;:!?\)\]\}]/.test(phrase))text+=" "+phrase;
   else text+=phrase;
   if(Number.isFinite(end))previous=end;
 }
 // The decoded transcript is authoritative. Do not trust word-alignment output
 // if it introduces words or repeated phrases that are absent in the decoder text.
 return normalized(text)===normalized(original)?text.trim():original;
}
function looping(text,seconds){
 const words=String(text||"").trim().toLowerCase().match(/[\p{L}\p{N}_]+|[^\s]/gu)||[];
 if(words.length>Math.max(28,seconds*12))return true;
 for(let n=3;n<=Math.min(12,Math.floor(words.length/4));n++){
   for(let i=0;i+4*n<=words.length;i++){
     const pattern=words.slice(i,i+n).join(" ");
     if([1,2,3].every(k=>words.slice(i+k*n,i+(k+1)*n).join(" ")===pattern))return true;
   }
 }
 return false;
}
function codeChunks(audio){
 if(audio.length<=RATE*12)return [[audio,false]];
 const chunks=[];let start=0,previousPause=false;const step=RATE/10;
 function rms(a,b){let sum=0;for(let i=a;i<b;i++)sum+=audio[i]*audio[i];return Math.sqrt(sum/Math.max(1,b-a));}
 while(audio.length-start>RATE*12){
  const lo=start+RATE*6,hi=Math.min(start+RATE*12,audio.length-RATE*3);
  if(hi<=lo)break;
  let cut=lo,best=Infinity;
  for(let p=lo;p<=hi;p+=step){const level=rms(p-step,p+step);if(level<best){best=level;cut=p;}}
  const pause=best<=Math.max(.0025,rms(start,hi)*.12);
  if(!pause)break;
  chunks.push([audio.subarray(start,cut),previousPause]);start=cut;previousPause=pause;
 }
 chunks.push([audio.subarray(start),previousPause]);return chunks;
}
self.onmessage=async ({data})=>{
 const {id,kind,model,mode,audio}=data||{};
 if(busy){send("error",id,{message:"A recognition operation is already running."});return;}
 if(kind!=="prepare"&&kind!=="transcribe")return;
 busy=true;
 try{
   await load(model,id);
   if(kind==="prepare"){send("ready",id);return;}
   if(!(audio instanceof Float32Array)||audio.length<1600||audio.length>16000*90)throw Error("Invalid or too long recording.");
   let peak=0,sum=0;for(const x of audio){if(!Number.isFinite(x))throw Error("Invalid audio sample.");peak=Math.max(peak,Math.abs(x));sum+=x*x;}
   if(peak<0.0025||Math.sqrt(sum/audio.length)<0.0008){send("result",id,{text:"",warning:"No clear speech detected. Check microphone level."});return;}
   if(peak<0.2){const gain=Math.min(6,0.65/peak);for(let i=0;i<audio.length;i++)audio[i]=Math.max(-1,Math.min(1,audio[i]*gain));}
   send("decoding",id);
   const seconds=audio.length/RATE;
   const chunks=mode==="python"?codeChunks(audio):[[audio,false]];
   const parts=[];
   for(const [chunk,pause] of chunks){
     const duration=chunk.length/RATE;
     let sum=0;for(const x of chunk)sum+=x*x;
     if(!chunk.length||Math.sqrt(sum/chunk.length)<.0008)continue;
     const options={chunk_length_s:25,stride_length_s:4,return_timestamps:mode==="python"?"word":true,do_sample:false,num_beams:3,max_new_tokens:Math.min(350,Math.max(32,Math.ceil(Math.min(duration,30)*12)))};
     const padded=new Float32Array(chunk.length+Math.floor(RATE*.65));padded.set(chunk,RATE/4);
     let result, output;
     try{result=await recognizer(padded,options);output=transcript(result,mode);}catch(e){if(options.return_timestamps!=="word")throw e;}
     if(!output||looping(output,duration)){
       result=await recognizer(padded,{...options,return_timestamps:true,num_beams:1,repetition_penalty:1.15});
       output=transcript(result,mode);
     }
     if(looping(output,duration)){
       result=await recognizer(padded,{...options,return_timestamps:false,num_beams:1,repetition_penalty:1.2,no_repeat_ngram_size:5});
       output=String(result.text||"").trim();
     }
     if(looping(output,duration))throw Error("Speech decoder returned repetitive text. Retry with a different model or a shorter recording.");
     if(output){if(parts.length)parts.push(pause?"\n":" ");parts.push(output);}
   }
   const output=parts.join("").trim();
   send("result",id,{text:output,seconds});
 }catch(e){send("error",id,{message:String(e?.message||e).slice(0,500)});}
 finally{busy=false;}
};
