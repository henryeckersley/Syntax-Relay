// The model runs in this worker. Audio is never included in a network request.
import { pipeline, env } from "./vendor/transformers.min.js";
env.allowLocalModels=false;
env.useBrowserCache=true;
env.backends.onnx.wasm.wasmPaths=new URL("./vendor/",import.meta.url).href;
env.backends.onnx.wasm.numThreads=1;
env.backends.onnx.wasm.proxy=false;
const MODELS={
 base:["Xenova/whisper-base.en","fcc4e01b4fec8c72ed69236c9272843d8832ccd5"],
 small:["Xenova/whisper-small.en","e80686a5debc15344e96ef7a91082358e7c023f5"]
};
let recognizer=null, loaded=null, busy=false;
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
function transcript(result,mode){
 if(mode==="text"||!Array.isArray(result.chunks)||!result.chunks.length)return String(result.text||"").trim();
 let text="",previous=null;
 for(const chunk of result.chunks){
   const [start,end]=Array.isArray(chunk.timestamp)?chunk.timestamp:[null,null];
   const phrase=String(chunk.text||"").trim();
   if(!phrase)continue;
   if(text)text+=(previous!==null&&start!==null&&start-previous>=0.65)?"\n":" ";
   text+=phrase;if(Number.isFinite(end))previous=end;
 }
 return text.trim()||String(result.text||"").trim();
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
   const result=await recognizer(audio,{chunk_length_s:25,stride_length_s:4,return_timestamps:true,do_sample:false,num_beams:3});
   send("result",id,{text:transcript(result,mode)});
 }catch(e){send("error",id,{message:String(e?.message||e).slice(0,500)});}
 finally{busy=false;}
};
