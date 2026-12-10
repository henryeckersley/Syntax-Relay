import {chromium} from "playwright";
import assert from "node:assert/strict";
import {resolve} from "node:path";
const browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
try{
 const page=await browser.newPage();
 const failures=[];page.on("pageerror",e=>failures.push(e.message));page.on("dialog",d=>d.accept());
 await page.goto("http://127.0.0.1:8123/");
 await page.locator("#model").selectOption("base");
 await page.locator("#file").setInputFiles(resolve(process.argv[2]));
 await page.waitForFunction(()=>/Ready to review|Speech recognition failed|No speech detected|Audio file could not be decoded/.test(document.getElementById("status").textContent),{},{timeout:600000});
 const result=await page.locator("#raw").inputValue(),code=await page.locator("#output").inputValue(),status=await page.locator("#status").textContent(),detail=await page.locator("#detail").textContent();
 console.log({result,code,status,detail,failures});
 assert.equal(status,"Ready to review",detail);assert.match(result,/equals|print/i);assert.match(code,/=|print\(/);assert.deepEqual(failures,[]);
}finally{await browser.close();}
