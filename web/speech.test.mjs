import {chromium} from "playwright";
import assert from "node:assert/strict";
import {resolve} from "node:path";
const audio=resolve(process.argv[2]);
const nested=process.argv[3]?resolve(process.argv[3]):null;
const browser=await chromium.launch({headless:true,args:["--no-sandbox","--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+audio+"%noloop"]});
try{
 const page=await browser.newPage({permissions:["microphone"]});
 const failures=[];page.on("pageerror",e=>failures.push(e.message));page.on("dialog",d=>d.accept());
 await page.goto("http://127.0.0.1:8123/");
 await page.locator(".settings summary").click();
 await page.locator("#model").selectOption("base");
 await page.locator(".settings summary").click();
 page.on("requestfailed",r=>console.log("request failed",r.url(),r.failure()?.errorText));
 async function check(label,expected="x = 5\nprint(x)"){
 await page.waitForFunction(()=>/Ready to review|Speech recognition failed|No speech detected|Audio file could not be decoded|Recording failed|Microphone unavailable/.test(document.getElementById("status").textContent),{},{timeout:600000});
 const result=await page.locator("#raw").inputValue(),code=await page.locator("#output").inputValue(),status=await page.locator("#status").textContent(),detail=await page.locator("#detail").textContent();
 console.log({label,result,code,status,detail,failures});
 assert.equal(status,"Ready to review",detail);assert.equal(code.trim().toLowerCase(),expected.toLowerCase(),JSON.stringify({result,code}));assert.deepEqual(failures,[]);
 }
 await page.locator("#file").setInputFiles(audio);
 await check("decoded file");
 await page.locator("#clear").click();
 await page.locator("#record").click();
 await page.waitForFunction(()=>document.body.dataset.state==="recording",{},{timeout:20000});
 await page.waitForTimeout(4500);
 await page.locator("#stop").click();
 await check("microphone capture");
 if(nested){
   await page.locator("#clear").click();
   await page.locator(".settings summary").click();
   await page.locator("#model").selectOption("small");
   await page.locator(".settings summary").click();
   await page.locator("#file").setInputFiles(nested);
   await check("nested function", "def find_letter(letter):\n    for row in range(5):\n        for column in range(5):\n            if CIPHER[row][column] == letter:\n                return row, column");
 }
}finally{await browser.close();}
