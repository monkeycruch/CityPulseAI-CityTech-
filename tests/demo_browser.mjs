// Archived-data browser acceptance and screenshots. Uses installed Chrome or Edge and Node 22+.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {existsSync} from "node:fs";
import {mkdir, mkdtemp, rm, writeFile} from "node:fs/promises";
import path from "node:path";
import {setTimeout as delay} from "node:timers/promises";

const base="http://127.0.0.1:8765", output=path.resolve("output","demo_review");
await mkdir(output,{recursive:true});
const browser=[
  path.join(process.env.ProgramFiles||"", "Google","Chrome","Application","chrome.exe"),
  path.join(process.env["ProgramFiles(x86)"]||"", "Microsoft","Edge","Application","msedge.exe")
].find(existsSync);
assert(browser,"A local Chrome or Edge installation is required");
const profile=await mkdtemp(path.join(output,"browser-"));
const child=spawn(browser,["--headless=new","--no-first-run","--disable-gpu","--disable-sync",
  "--disable-component-update","--disable-background-networking","--disable-extensions","--no-proxy-server",
  "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
  "--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],{windowsHide:true,stdio:["ignore","ignore","pipe"]});
const exited=new Promise(resolve=>child.once("exit",resolve));
let ws;
try{
  const address=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error("Browser startup timed out")),20000);
    child.stderr.on("data",data=>{const m=data.toString().match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/);
      if(m){clearTimeout(timer);resolve("http://127.0.0.1:"+m[1]);}});
    child.on("error",reject);
  });
  const targets=await (await fetch(address+"/json/list",{redirect:"error"})).json();
  const debuggerURL=new URL(targets.find(t=>t.type==="page").webSocketDebuggerUrl);
  assert.equal(debuggerURL.origin,address.replace("http:","ws:"));
  ws=new WebSocket(debuggerURL);
  await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=rej;});
  let seq=0, fixture=false;
  const pending=new Map(),external=[],errors=[];
  function call(method,params={}){
    return new Promise((resolve,reject)=>{pending.set(++seq,{resolve,reject});ws.send(JSON.stringify({id:seq,method,params}));});
  }
  ws.onmessage=async({data})=>{
    const msg=JSON.parse(data);
    if(msg.id){const p=pending.get(msg.id);pending.delete(msg.id);
      if(msg.error)p.reject(Error(msg.error.message));else p.resolve(msg.result);return;}
    if(msg.method==="Runtime.exceptionThrown")errors.push(msg.params.exceptionDetails.text);
    if(msg.method!=="Fetch.requestPaused")return;
    const {requestId,request}=msg.params,url=new URL(request.url);
    if(url.origin!==base){external.push(request.url);await call("Fetch.failRequest",{requestId,errorReason:"BlockedByClient"});return;}
    if(fixture && url.pathname.endsWith("/score")){
      const original=await(await fetch(url,{redirect:"error"})).json();
      original.descriptor='<b id="source-markup">Fixture descriptor</b>';
      await call("Fetch.fulfillRequest",{requestId,responseCode:200,responseHeaders:[{name:"Content-Type",value:"application/json"}],
        body:Buffer.from(JSON.stringify(original)).toString("base64")});return;
    }
    await call("Fetch.continueRequest",{requestId});
  };
  async function js(expression){
    const r=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});
    if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;
  }
  async function until(expression){
    for(let i=0;i<120;i++){if(await js(expression))return;await delay(100);}
    throw Error("UI did not reach "+expression+"; status="+await js("document.getElementById('status')?.textContent"));
  }
  async function screenshot(name){
    await delay(160);
    const {data}=await call("Page.captureScreenshot",{format:"png",fromSurface:true});
    await writeFile(path.join(output,name+".png"),Buffer.from(data,"base64"));
  }
  const size=(width,height)=>call("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  const nav=view=>js("document.querySelector('[data-screen="+view+"]').click()");
  const cohort=value=>js("document.getElementById('cohort').value='"+value+"';document.getElementById('cohort').dispatchEvent(new Event('change'))");
  await call("Page.enable");await call("Runtime.enable");await call("Fetch.enable",{patterns:[{urlPattern:"*"}]});
  await size(1440,1000);await call("Page.navigate",{url:base});
  await until("document.querySelector('.comparison')");
  assert.deepEqual(await js("Array.from(document.querySelectorAll('.kpi strong'),e=>e.textContent)"),["6,156","5,283","873","1,356"]);
  assert(await js("document.querySelector('.mapStage').getBoundingClientRect().top<innerHeight*.65"));
  assert(await js("Array.from(document.querySelectorAll('.panelHead svg')).every(s=>s.getBoundingClientRect().width<28)"));
  await screenshot("overview");
  await js("Array.from(document.querySelectorAll('.chip')).find(b=>b.textContent==='Critical').click()");
  await until("document.querySelector('.mapFoot').textContent.includes('762 mapped')");
  const originalId=await js("document.querySelector('.metaLine .mono').textContent");
  const location=await js(`(async()=>{
    const url="/api/v1/cohorts/combined/map?limit=1000&tier=Critical";
    const points=(await(await fetch(url)).json()).features;
    const p=points.find(p=>p.geometry.coordinates[0]<-74.03);
    const rect=document.querySelector("canvas").getBoundingClientRect(),aspect=Math.cos(40.699*Math.PI/180);
    const scale=Math.min((rect.width-24)/(.569*aspect),(rect.height-14)/.448);
    return {x:rect.left+rect.width/2+(p.geometry.coordinates[0]+73.9825)*aspect*scale,
            y:rect.top+rect.height/2-(p.geometry.coordinates[1]-40.699)*scale};
  })()`);
  for(const type of ["mousePressed","mouseReleased"])await call("Input.dispatchMouseEvent",{type,...location,button:"left",clickCount:1});
  await until("document.querySelector('.metaLine .mono').textContent!=="+JSON.stringify(originalId));
  await js("document.querySelector('[aria-label=\"Zoom in\"]').click();document.querySelector('[aria-label=\"Reset extent\"]').click()");
  await cohort("week2");await until("document.querySelector('.comparison')&&document.querySelector('.kpi strong').textContent==='3,045'");
  await cohort("combined");await until("document.querySelector('.comparison')");
  await nav("reviews");await until("document.querySelector('.rowActions')?.textContent.includes('1,340')");
  await js("Array.from(document.querySelectorAll('.rowActions button')).find(b=>b.textContent==='Next').click()");
  await until("document.querySelector('.rowActions').textContent.includes('Page 2')");
  await screenshot("review-queue");
  await nav("exclusions");await until("document.querySelector('.rowActions')");
  await js("Array.from(document.querySelectorAll('.chip')).find(b=>b.textContent==='Hazard-flagged').click()");
  await until("document.querySelector('.rowActions').textContent.includes('16 reports')");
  assert((await js("document.querySelector('.inspectBody').textContent")).includes("unassigned"));
  await nav("allocation");await until("document.querySelector('tbody')?.textContent.includes('39591/49513')");
  await screenshot("allocation");
  await nav("provenance");await until("document.querySelector('main').textContent.includes('8dd22a58765e4f1d')");
  await size(390,844);await nav("overview");await until("document.querySelector('.comparison')");
  assert(await js("document.documentElement.scrollWidth<=innerWidth"));
  await screenshot("mobile");
  fixture=true;await nav("incidents");await until("document.querySelector('.rowBtn')");
  await js("document.querySelector('.rowBtn').click()");
  await until("document.querySelector('.inspectBody h3')?.textContent.includes('<b id=')");
  assert.equal(await js("document.querySelector('#source-markup')===null"),true);
  assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  console.log("Browser acceptance passed. Four screenshots saved; zero external requests or JavaScript exceptions.");
  await call("Browser.close").catch(()=>{});
}finally{
  ws?.close();
  if(child.exitCode===null)child.kill();
  await exited;
  if(path.dirname(profile)===output&&path.basename(profile).startsWith("browser-"))
    await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250});
}
