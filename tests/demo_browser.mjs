// Run against the verified November server, or pass --sample for the synthetic server.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {existsSync} from "node:fs";
import {mkdir, mkdtemp, rm, writeFile} from "node:fs/promises";
import path from "node:path";
import {setTimeout as delay} from "node:timers/promises";

const localURL=new URL("http://127.0.0.1:8765");
if(process.env.CITYPULSE_TEST_PORT)localURL.port=process.env.CITYPULSE_TEST_PORT;
const base=localURL.origin;
const output=path.resolve("output","demo_review");
const sample=process.argv.includes("--sample");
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
  let seq=0, fixture=false, unavailableDIR=false;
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
    if((fixture && url.pathname.endsWith("/score")) || (unavailableDIR && url.pathname.endsWith("/allocation"))){
      const original=await(await fetch(url,{redirect:"error"})).json();
      if(url.pathname.endsWith("/allocation")){
        Object.assign(original.items[0],{dir:null,dir_fraction:null,dir_status:"unavailable",dir_reason:"no_borough_scored_incidents"});
      }else original.descriptor='<b id="source-markup">Fixture descriptor</b>';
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
  async function verifyInspector(){
    const id=await js("document.querySelector('.metaLine .mono').textContent.split(' / ')[1]");
    const record=await (await fetch(base+"/api/v1/cohorts/combined/incidents/"+encodeURIComponent(id)+"/score",{redirect:"error"})).json();
    const lines=await js("Object.fromEntries(Array.from(document.querySelectorAll('.inspectBody .lineItem'),e=>[e.firstChild.textContent,e.lastChild.textContent]))");
    assert.equal(lines["Hazard review"],record.hazard_review_required?"Required":"No trigger");
    assert.equal(lines["Emergency review"],record.emergency_review_required?"Required":"No trigger");
    if(record.hazard_review_reason)assert.equal(lines["Archived reason"],record.hazard_review_reason);
    const bars=await js("Array.from(document.querySelectorAll('.termBar'),e=>e.value)");
    if(record.status==="excluded"){
      for(const axis of ["Latitude","Longitude"]){
        const key=axis.toLowerCase(),token=record[key+"_token"];
        assert.equal(lines[axis+" status"],record[key+"_status"].replaceAll("_"," "));
        assert.equal(lines[axis+" token"],token===""?'"" (empty)':JSON.stringify(token));
      }
      assert(lines["Coordinate finding"] && lines["Exclusion reason"]);
      assert(await js("Boolean(document.querySelector('.reviewFlags .auditNote').textContent)"));
      assert.deepEqual(bars,[]);
      assert.equal(lines["Change from original"],undefined);
      return;
    }
    assert.deepEqual(bars,[record.severity*record.weather,record.impact,record.complaints,record.accessibility]);
    const change=record.priority_score-record.priority_score_original;
    assert.equal(lines["Change from original"],(change>0?"+":"")+change.toFixed(2)+" points");
  }
  const size=(width,height)=>call("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  const nav=view=>js("document.querySelector('[data-screen="+view+"]').click()");
  const cohort=value=>js("document.getElementById('cohort').value='"+value+"';document.getElementById('cohort').dispatchEvent(new Event('change'))");
  await call("Page.enable");await call("Runtime.enable");await call("Fetch.enable",{patterns:[{urlPattern:"*"}]});
  await size(1440,1000);await call("Page.navigate",{url:base});
  await until("document.querySelector('.comparison')");
  if(sample){
    const read=async route=>{
      const response=await fetch(base+"/api/v1/"+route,{redirect:"error"});
      assert.equal(response.status,200);
      assert.equal(response.headers.get("x-citypulse-data-kind"),"synthetic");
      return response.json();
    };
    assert.deepEqual((await read("cohorts")).cohorts,["sample"]);
    const provenance=await read("cohorts/sample/provenance");
    assert.equal(provenance.data_kind,"synthetic");
    const ids=[];
    let cursor=null;
    do{
      const page=await read("cohorts/sample/incidents?limit=2"+(cursor?"&cursor="+encodeURIComponent(cursor):""));
      ids.push(...page.items.map(r=>r.unique_key));cursor=page.next_cursor;
    }while(cursor && ids.length<=5);
    assert.equal(cursor,null);
    assert.deepEqual(ids.sort(),["0001","0002","0003","0004","0005"]);
    for(const [label,width,height] of [["desktop",1440,1000],["mobile",390,844]]){
      await size(width,height);
      for(const [view,ready] of [["overview",".comparison"],["incidents",".rowActions"],["reviews",".rowActions"],
        ["exclusions",".rowActions"],["allocation",".dirChart"],["provenance","code.hash"]]){
        await nav(view);await until("document.querySelector("+JSON.stringify(ready)+")");
        assert.equal(await js("document.querySelector('.archiveTag').innerText"),"Synthetic demonstration data");
        assert.equal(await js("document.querySelector('#cohort').value"),"sample");
        assert(await js("document.documentElement.scrollWidth<=innerWidth"));
        if(view==="overview"){
          assert.deepEqual(await js("Array.from(document.querySelectorAll('.kpi strong'),e=>e.textContent)"),["5","4","1","4"]);
          await screenshot("sample-"+label);
        }else if(view==="reviews"){
          await js("(()=>{const f=document.querySelector('.incidentFilters');f.elements.trigger.value='hazard_flag';f.elements.emergency.value='false';f.requestSubmit()})()");
          await until("document.querySelector('.rowActions')?.textContent.includes('1 reports · Page 1')");
          assert.deepEqual(await js("Array.from(document.querySelectorAll('.rowBtn'),b=>b.textContent)"),["0003"]);
          assert(await js("Array.from(document.querySelectorAll('.rowActions button')).every(b=>b.disabled)"));
        }else if(view==="provenance"){
          assert.equal(await js("document.querySelector('code.hash').textContent"),provenance.sample_sha256);
        }
      }
    }
  }else{
  assert.deepEqual(await js("Array.from(document.querySelectorAll('.kpi strong'),e=>e.textContent)"),["6,156","5,283","873","1,356"]);
  assert(await js("document.querySelector('.mapStage').getBoundingClientRect().top<innerHeight*.65"));
  assert(await js("Array.from(document.querySelectorAll('.panelHead svg')).every(s=>s.getBoundingClientRect().width<28)"));
  await screenshot("overview");
  await verifyInspector();
  const toggleMap=()=>js("document.querySelector('[aria-controls=incident-map-stage]').click()");
  const mapHeight=()=>js("document.querySelector('canvas').getBoundingClientRect().height");
  const normalHeight=await mapHeight();await toggleMap();
  assert(await mapHeight()>normalHeight);
  const location=await js(`(async()=>{
    const points=[];let cursor=null;
    do{
      const query=new URLSearchParams({limit:"1000"});if(cursor)query.set("cursor",cursor);
      const page=await(await fetch("/api/v1/cohorts/combined/map?"+query)).json();
      points.push(...page.features);cursor=page.next_cursor;
    }while(cursor);
    document.querySelector("canvas").scrollIntoView({block:"center"});
    const rect=document.querySelector("canvas").getBoundingClientRect(),aspect=Math.cos(40.699*Math.PI/180);
    const scale=Math.min((rect.width-24)/(.569*aspect),(rect.height-14)/.448);
    const projected=points.map(p=>({id:p.id,tier:p.properties.tier,
      x:rect.left+rect.width/2+(p.geometry.coordinates[0]+73.9825)*aspect*scale,
      y:rect.top+rect.height/2-(p.geometry.coordinates[1]-40.699)*scale}));
    for(const p of projected.filter(p=>p.tier!=="Critical")){
      const x=Math.round(p.x),y=Math.round(p.y);
      if(document.elementFromPoint(x,y)?.tagName!=="CANVAS")continue;
      const winner=projected.find(h=>Math.hypot(h.x-x,h.y-y)<=1.7);
      if(winner?.tier==="Critical" && winner.id!==points[0].id)return {x,y,id:winner.id};
    }
    throw Error("Expected a visible overlapping Critical marker");
  })()`);
  for(const type of ["mousePressed","mouseReleased"])await call("Input.dispatchMouseEvent",{type,x:location.x,y:location.y,button:"left",clickCount:1});
  await until("document.querySelector('.metaLine .mono').textContent==="+JSON.stringify("311 / "+location.id));
  await verifyInspector();
  const metrics=await(await fetch(base+"/api/v1/cohorts/combined/metrics",{redirect:"error"})).json();
  for(const [tier,count] of Object.entries({All:metrics.workload.scored,...metrics.tiers})){
    await js("Array.from(document.querySelectorAll('.mapTools .chip')).find(b=>b.textContent==="+JSON.stringify(tier)+").click()");
    assert.equal(await js("document.querySelector('.mapFoot span').textContent"),count.toLocaleString("en-US")+" mapped");
  }
  await toggleMap();assert.equal(await mapHeight(),normalHeight);
  await js("document.querySelector('[aria-label=\"Zoom in\"]').click();document.querySelector('[aria-label=\"Reset extent\"]').click()");
  await cohort("week2");await until("document.querySelector('.comparison')&&document.querySelector('.kpi strong').textContent==='3,045'");
  await cohort("combined");await until("document.querySelector('.comparison')");
  await nav("reviews");await until("document.querySelector('.rowActions')?.textContent.includes('1,340')");
  const reviewsURL=base+"/api/v1/cohorts/combined/reviews?limit=15";
  const reviewPage=async suffix=>(await fetch(reviewsURL+suffix,{redirect:"error"})).json();
  const firstPage=await reviewPage("");
  const secondPage=await reviewPage("&cursor="+encodeURIComponent(firstPage.next_cursor));
  const visibleIds=()=>js("Array.from(document.querySelectorAll('.rowBtn'),b=>b.textContent)");
  const twice=label=>js("(()=>{const b=Array.from(document.querySelectorAll('.rowActions button')).find(b=>b.textContent==="+
    JSON.stringify(label)+");b.click();b.click()})()");
  await twice("Next");
  await until("document.querySelector('.rowActions').textContent.includes('Page 2')");
  assert.deepEqual(await visibleIds(),secondPage.items.map(r=>r.unique_key));
  await screenshot("review-queue");
  await twice("Previous");
  await until("document.querySelector('.rowActions').textContent.includes('Page 1')");
  assert.deepEqual(await visibleIds(),firstPage.items.map(r=>r.unique_key));
  await twice("Next");
  await until("document.querySelector('.rowActions').textContent.includes('Page 2')");
  await filter({trigger:"hazard_flag",emergency:"true"});
  const filtered=await reviewPage("&trigger=hazard_flag&emergency=true");
  await until("document.querySelector('.rowActions')?.textContent.includes('"+filtered.total.toLocaleString("en-US")+" reports · Page 1')");
  assert.deepEqual(await visibleIds(),filtered.items.map(r=>r.unique_key));
  await nav("exclusions");await until("document.querySelector('.rowActions')");
  await js("Array.from(document.querySelectorAll('.chip')).find(b=>b.textContent==='Hazard-flagged').click()");
  await until("document.querySelector('.rowActions')?.textContent.includes('16 reports')");
  assert((await js("document.querySelector('.inspectBody').textContent")).includes("unassigned"));
  await verifyInspector();
  await nav("allocation");await until("document.querySelector('tbody')?.textContent.includes('39591/49513')");
  await screenshot("allocation");
  for(const name of ["combined","week1","week2"]){
    if(name!=="combined")await cohort(name);
    await until("document.querySelectorAll('.sensitivityChart .chartRow').length===3");
    const metrics=await (await fetch(base+"/api/v1/cohorts/"+name+"/metrics",{redirect:"error"})).json();
    const values=await js("Array.from(document.querySelectorAll('.sensitivityChart rect'),r=>r.getAttribute('width'))");
    assert.deepEqual(values,[metrics.sensitivity.minus_margin.urgent_rate,metrics.workload.urgent_rate,
      metrics.sensitivity.plus_margin.urgent_rate].map(x=>100*x+"%"));
    const max=Math.max(1,...metrics.allocation.map(r=>r.dir))*1.08;
    const rows=await js("Array.from(document.querySelectorAll('.dirChart .chartRow'),r=>[r.firstChild.textContent,...Array.from(r.querySelectorAll('rect,line'),s=>s.getAttribute('width')??s.getAttribute('x1'))])");
    assert.deepEqual(rows,metrics.allocation.map(r=>[r.borough,100*r.dir/max+"%",80/max+"%",100/max+"%"]));
  }
  await size(390,844);unavailableDIR=true;await cohort("combined");
  await until("document.querySelector('.dirChart')?.textContent.includes('no borough scored incidents')");
  assert(await js("document.querySelector('.dirChart .chartRow').querySelector('rect')===null"));
  assert(await js("document.documentElement.scrollWidth<=innerWidth"));
  unavailableDIR=false;
  await nav("provenance");await until("document.querySelector('main').textContent.includes('8dd22a58765e4f1d')");
  await size(390,844);await nav("overview");await until("document.querySelector('.comparison')");
  assert(await js("Array.from(document.querySelectorAll('nav button,.mapControls button,.mapTools button')).every(b=>b.offsetHeight>=44 && b.offsetWidth>=44)"));
  await toggleMap();assert(await js("document.querySelector('.expandedMap canvas').offsetHeight>350"));
  await toggleMap();
  assert(await js("document.documentElement.scrollWidth<=innerWidth"));
  await verifyInspector();
  await screenshot("mobile");
  fixture=true;await nav("incidents");await until("document.querySelector('.rowBtn')");
  await js("document.querySelectorAll('.rowBtn')[1].click()");
  await until("document.querySelector('.inspectBody h3')?.textContent.includes('<b id=')");
  assert.equal(await js("document.querySelector('#source-markup')===null"),true);
  const selected=await js("document.querySelector('.rowBtn[aria-current]').textContent");
  assert((await js("document.querySelector('.metaLine').textContent")).includes(selected));
  async function filter(values){
    await js("(()=>{const f=document.querySelector('.incidentFilters');f.reset();for(const [k,v] of Object.entries("+
      JSON.stringify(values)+"))f.elements[k].value=v;f.requestSubmit()})()");
  }
  await filter({q:selected});
  await until("document.querySelectorAll('.rowBtn').length===1");
  assert.equal(await js("document.querySelector('.rowBtn[aria-current]').textContent"),selected);
  await filter({tier:"Unscored",trigger:"hazard_flag",sort:"id_asc"});
  await until("document.querySelector('.rowActions')?.textContent.includes('16 reports')");
  await js("Array.from(document.querySelectorAll('.rowActions button')).find(b=>b.textContent==='Next').click()");
  await until("document.querySelector('.rowActions').textContent.includes('Page 2')");
  assert(await js("document.querySelector('.inspectBody').textContent.includes('unassigned')"));
  await filter({tier:"Unscored",min_score:"1"});
  await until("document.querySelector('.inspectBody').textContent.includes('No matching incidents')");
  await js("Array.from(document.querySelectorAll('.incidentFilters button')).find(b=>b.textContent==='Clear').click()");
  await until("document.querySelector('.rowActions')?.textContent.includes('6,156 reports · Page 1')");
  }
  assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  console.log((sample?"Sample":"November")+" desktop/mobile passed. Zero external page requests or JavaScript exceptions.");
  await call("Browser.close").catch(()=>{});
}finally{
  ws?.close();
  if(child.exitCode===null)child.kill();
  await exited;
  if(path.dirname(profile)===output&&path.basename(profile).startsWith("browser-"))
    await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250});
}
