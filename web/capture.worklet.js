// Capture bounded PCM samples; no recorder blobs, files, or network upload.
class RelayCapture extends AudioWorkletProcessor {
 constructor(){super();this.buf=new Float32Array(2048);this.used=0;this.done=false;this.port.onmessage=e=>{if(e.data==="flush"){this.emit();this.done=true;this.port.postMessage({kind:"flushed"});}};}
 emit(){if(!this.used)return;const data=this.buf.slice(0,this.used);this.port.postMessage({kind:"audio",data},[data.buffer]);this.used=0;}
 process(inputs){if(this.done)return false;const channel=inputs[0]?.[0];if(channel){let i=0;while(i<channel.length){const n=Math.min(channel.length-i,this.buf.length-this.used);this.buf.set(channel.subarray(i,i+n),this.used);this.used+=n;i+=n;if(this.used===this.buf.length)this.emit();}}return true;}
}
registerProcessor("relay-capture",RelayCapture);
