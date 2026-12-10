import {mkdir,copyFile,readFile,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {join} from "node:path";
const files=["index.html","style.css","app.mjs","formatter.mjs","natural.mjs","whisper.worker.mjs","capture.worklet.js","audio.mjs","manifest.webmanifest","icon.svg","sw.js"];
await mkdir("dist/vendor",{recursive:true});
const hash=createHash("sha256");
for(const file of files){const bytes=await readFile(file);hash.update(file).update(bytes);await copyFile(file,join("dist",file));}
const version=hash.digest("hex").slice(0,16);
const sw=await readFile("sw.js","utf8");await writeFile("dist/sw.js",sw.replace(/syntax-relay-static-v\d+/, "syntax-relay-static-"+version));
const vendor="node_modules/@huggingface/transformers/dist";
for(const file of ["transformers.min.js","ort-wasm-simd-threaded.jsep.mjs","ort-wasm-simd-threaded.jsep.wasm"])await copyFile(join(vendor,file),join("dist/vendor",file));
for(const file of ["LICENSE","LICENSE.txt","LICENSE.md"])try{await copyFile(join("node_modules/@huggingface/transformers",file),join("dist/vendor",file));}catch{}
console.log("Static browser app and pinned local speech runtime built.");
