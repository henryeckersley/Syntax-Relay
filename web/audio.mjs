const Context=window.AudioContext||window.webkitAudioContext;
const Offline=window.OfflineAudioContext||window.webkitOfflineAudioContext;
const LIMIT=90;
export async function resample(channels,rate){
 if(!Offline||!channels.length||channels[0].length>rate*LIMIT)throw Error("Audio is longer than 90 seconds or cannot be decoded.");
 const length=channels[0].length;if(!length)return new Float32Array();
 if(rate===16000&&channels.length===1)return channels[0].slice();
 const context=new Offline(1,Math.max(1,Math.ceil(length*16000/rate)),16000);
 const buffer=context.createBuffer(1,length,rate),mono=buffer.getChannelData(0);
 for(const channel of channels)for(let i=0;i<length;i++)mono[i]+=channel[i]/channels.length;
 const src=context.createBufferSource();src.buffer=buffer;src.connect(context.destination);src.start();
 return (await context.startRendering()).getChannelData(0).slice();
}
export async function decodeFile(file){
 if(!Context||file.size>100*1024*1024)throw Error("Use an audio file smaller than 100 MB.");
 const context=new Context();
 try{const b=await context.decodeAudioData(await file.arrayBuffer());if(b.duration>LIMIT)throw Error("Choose audio no longer than 90 seconds.");return await resample(Array.from({length:b.numberOfChannels},(_,i)=>b.getChannelData(i)),b.sampleRate);}
 finally{await context.close().catch(()=>{});}
}
export class Capture{
 constructor(onLevel,onLimit){this.chunks=[];this.count=0;this.closed=false;this.onLevel=onLevel;this.onLimit=onLimit;this.context=null;this.stream=null;this.node=null;this.flush=null;this.rate=0;}
 push(data){
  if(this.closed||!this.rate)return;
  const n=Math.min(data.length,this.rate*LIMIT-this.count);
  if(n<=0)return;
  const chunk=data.slice(0,n);this.chunks.push(chunk);this.count+=n;
  let sum=0;for(const x of chunk)sum+=x*x;this.onLevel(Math.min(1,Math.sqrt(sum/n)*6));
  if(this.count>=this.rate*LIMIT)this.onLimit();
 }
 async start(device){
  if(!Context||!navigator.mediaDevices?.getUserMedia)throw Error("Microphone capture requires a supported browser and HTTPS.");
  const context=new Context();this.context=context;
  try{
    const resume=context.resume();
    this.stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:false,noiseSuppression:false,autoGainControl:true,...(device?{deviceId:{exact:device}}:{})},video:false});
    await resume;
    if(this.closed)throw Error("Recording cancelled.");
    this.rate=context.sampleRate;const source=context.createMediaStreamSource(this.stream);this.source=source;
    const silent=context.createGain();silent.gain.value=0;this.silent=silent;silent.connect(context.destination);
    if(context.audioWorklet&&window.AudioWorkletNode){
      try{await context.audioWorklet.addModule(new URL("./capture.worklet.js",import.meta.url));if(this.closed)throw Error("Recording cancelled.");
        const node=new AudioWorkletNode(context,"relay-capture",{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[1]});this.node=node;
        node.port.onmessage=e=>{if(e.data.kind==="audio")this.push(e.data.data);if(e.data.kind==="flushed"&&this.flush)this.flush();};source.connect(node);node.connect(silent);
      }catch(e){if(this.closed)throw e;}
    }
    if(!this.node){const node=context.createScriptProcessor(4096,1,1);this.node=node;node.onaudioprocess=e=>this.push(e.inputBuffer.getChannelData(0));source.connect(node);node.connect(silent);}
    if(this.closed)throw Error("Recording cancelled.");
  }catch(e){await this.cleanup();throw e;}
 }
 async finish(){
  if(this.closed)return new Float32Array();
  if(this.node?.port)await new Promise(resolve=>{const timer=setTimeout(resolve,300);this.flush=()=>{clearTimeout(timer);resolve();};this.node.port.postMessage("flush");});
  const rate=this.rate,total=this.count,buf=new Float32Array(total);let offset=0;for(const chunk of this.chunks){buf.set(chunk,offset);offset+=chunk.length;}
  await this.cleanup();return rate?resample([buf],rate):buf;
 }
 async cleanup(){
  this.closed=true;
  if(this.node){try{this.node.disconnect();}catch{}if(this.node.port)this.node.port.onmessage=null;else this.node.onaudioprocess=null;}
  for(const track of this.stream?.getTracks()||[])track.stop();
  try{this.source?.disconnect();this.silent?.disconnect();}catch{}
  if(this.context&&this.context.state!=="closed")await this.context.close().catch(()=>{});
  this.chunks=[];this.count=0;
 }
}
