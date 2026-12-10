import {mkdir,copyFile,readdir} from "node:fs/promises";
import {join} from "node:path";
const files=["index.html","style.css","app.mjs","formatter.mjs","natural.mjs","whisper.worker.mjs","capture.worklet.js","audio.mjs","manifest.webmanifest","icon.svg","sw.js"];
await mkdir("dist/vendor",{recursive:true});
for(const file of files)await copyFile(file,join("dist",file));
const vendor="node_modules/@huggingface/transformers/dist";
for(const file of ["transformers.min.js","ort-wasm-simd-threaded.jsep.mjs","ort-wasm-simd-threaded.jsep.wasm"])await copyFile(join(vendor,file),join("dist/vendor",file));
for(const file of ["LICENSE","LICENSE.txt","LICENSE.md"])try{await copyFile(join("node_modules/@huggingface/transformers",file),join("dist/vendor",file));}catch{}
console.log("Static browser app and pinned local speech runtime built.");
