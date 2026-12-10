import assert from "node:assert/strict";
import {chromium,firefox,webkit} from "playwright";
const engines={chromium,firefox,webkit};
for(const [name,engine] of Object.entries(engines)){
 const browser=await engine.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844}});
  const errors=[];page.on("pageerror",e=>errors.push(e.message));
  await page.goto("http://127.0.0.1:8123/");
  await page.locator("#example").click();
  assert.equal(await page.locator("#output").inputValue(),"def square(x):\n    return x * x");
  await page.locator("#raw").fill("snake case user name end literal equals string literal Ada Lovelace end literal");
  await page.locator("#format").click();
  assert.equal(await page.locator("#output").inputValue(),'user_name = "Ada Lovelace"');
  await page.locator("#mode").selectOption("text");
  assert.equal(await page.locator("#output").inputValue(),"snake case user name end literal equals string literal Ada Lovelace end literal");
  await page.locator("#clear").click();assert.equal(await page.locator("#output").inputValue(),"");
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  await page.evaluate(async()=>{if("serviceWorker" in navigator)await navigator.serviceWorker.ready;});
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller);
  assert.equal(await page.evaluate(async()=>!!(await caches.match(new URL("./app.mjs",location.href)))),true);
  // WebKit headless offline emulation can fail navigation before worker dispatch.
  // Verify its cache above; actual offline navigation remains a real-device check.
  if(name!=="webkit"){
  await page.context().setOffline(true);
  await page.reload();
  await page.locator("#example").click();
  assert.equal(await page.locator("#output").inputValue(),"def square(x):\n    return x * x");
  await page.context().setOffline(false);
  }
  assert.deepEqual(errors,[]);
  console.log(name+": responsive workspace and formatting passed");
 }finally{await browser.close();}
}
