import {mapView} from "./map.js";

const screens = {
  overview:["Overview","Incident overview","Archived service reports across the five boroughs."],
  incidents:["Incident index","Incident index","Explore scored incidents and excluded reports by their original 311 ID."],
  reviews:["Review queue","Operational review","Scored incidents with a numerical priority trigger, a hazard trigger, or both."],
  exclusions:["Data quality","Data-quality backlog","Excluded reports retain their descriptors and independent hazard flags."],
  allocation:["Borough allocation","Borough allocation","Urgent allocation by source borough, relative to Manhattan in the same cohort."],
  provenance:["Provenance","Validation & provenance","Local snapshots and fingerprints used by this historical workspace."]
};
const shapes = {
  overview:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  incidents:"M7 3h12v16H7z M4 6v15h12 M10 8h6 M10 12h6",
  reviews:"M6 5h14 M6 12h14 M6 19h14 M2 5h1 M2 12h1 M2 19h1",
  exclusions:"M12 3 2 20h20z M12 9v5 M12 16v1",
  allocation:"M3 20h18 M5 17v-6h3v6 M11 17V5h3v12 M17 17v-9h3v9",
  provenance:"M12 2 3 6v6c0 5 5 8 9 10 4-2 9-5 9-10V6z M8 12l3 3 5-6",
  scored:"M4 13l5 5L20 6", map:"M3 5l6-2 6 3 6-2v15l-6 2-6-3-6 2z M9 3v15 M15 6v15"
};
const tiers=["Low","Medium","High","Critical"];
const pretty={high_or_critical:"Numerical priority",hazard_flag:"Hazard flag",
  high_or_critical_and_hazard:"Priority + hazard",no_trigger:"No trigger",
  both_missing:"Both coordinates missing",unusable_coordinate_pair:"Unusable coordinate pair"};
const explain=x=>pretty[x]??(x?String(x).replaceAll("_"," "):"Unavailable");
const fmt=x=>x==null?"Unavailable":Number(x).toLocaleString("en-US");
const pct=x=>x==null?"Unavailable":(x*100).toFixed(2)+"%";
const score=x=>x==null?"Unscored":x.toFixed(2);
const $=id=>document.getElementById(id);
function el(tag,cls="",...children){
  const node=document.createElement(tag);
  if(cls)node.className=cls;
  node.append(...children.filter(v=>v!==null&&v!==undefined));
  return node;
}
function icon(name){
  const ns="http://www.w3.org/2000/svg", svg=document.createElementNS(ns,"svg"),path=document.createElementNS(ns,"path");
  for(const [key,value] of Object.entries({viewBox:"0 0 24 24",width:"19",height:"19",fill:"none",stroke:"currentColor","stroke-width":"1.7",
    "stroke-linecap":"round","stroke-linejoin":"round","aria-hidden":"true"}))svg.setAttribute(key,value);
  path.setAttribute("d",shapes[name]);svg.append(path);return svg;
}
function button(label,fn,cls="plain"){
  const b=el("button",cls,label); b.type="button"; b.addEventListener("click",fn);return b;
}
function head(title,caption,extra){
  return el("div","panelHead",el("div","",el("h2","",title),caption?el("p","",caption):null),extra);
}
function badge(t){return el("span","badge "+(tiers.includes(t)?t:""),t||"Unscored");}
function table(headers,rows){
  return el("div","tableWrap",el("table","",el("thead","",el("tr","",...headers.map(h=>el("th","",h)))),
    el("tbody","",...rows.map(cells=>el("tr","",...cells.map(c=>el("td","",c)))))));
}
const state={screen:"overview",cohort:"combined",map:null,controller:null,geometry:null,selected:0};
function navTo(view){state.screen=view;render();}
for(const [key,[label]] of Object.entries(screens)){
  const b=button(label,()=>navTo(key),""); b.dataset.screen=key;b.prepend(icon(key));$("nav").append(b);
}
$("cohort").addEventListener("change",e=>{state.cohort=e.target.value;render();});
async function json(url,signal){
  const r=await fetch(url,{signal,credentials:"omit"});
  if(!r.ok)throw Error("The verified local archive could not be loaded ("+r.status+").");
  return r.json();
}
function reportError(error){
  if(error.name==="AbortError")return;
  $("status").replaceChildren(el("p","error",error.message));
}
function kpis(w){
  const cards=[["Raw reports",w.raw,"Original 311 reports","incidents"],["Scored incidents",w.scored,"Numerical priority assigned","scored"],
    ["Excluded reports",w.excluded,"Data-quality backlog","exclusions"],["Triggered reviews",w.triggered_reviews,"Priority or hazard trigger","provenance"]];
  return el("section","kpis",...cards.map(([label,value,note,glyph],i)=>el("div","kpi"+(i===3?" accent":""),
    el("div","kpiTop",label,icon(glyph)),el("strong","",fmt(value)),el("small","",note))));
}
function inspector(){
  const body=el("div","inspectBody",el("p","desc","Select an incident to inspect its archived record."));
  return {body,panel:el("section","panel inspector",head("Incident inspector",null,icon("incidents")),body)};
}
function line(label,value){return el("div","lineItem",el("span","",label),el("b","",value));}
function showRecord(r,body){
  body.replaceChildren(el("div","metaLine",el("span","mono","311 / "+r.unique_key),badge(r.priority_tier)),
    el("h3","",r.descriptor||r.complaint_type),el("div","subtle",r.borough+" · "+r.created_date.slice(0,10)));
  if(r.status==="excluded"){
    body.append(el("p","desc","Numerical score and tier are unassigned."),line("Coordinate finding",explain(r.coordinate_finding)),
      line("Exclusion reason",explain(r.exclusion_reason)),line("Hazard review",r.hazard_review_required?"Required":"No trigger"),
      line("Emergency review",r.emergency_review_required?"Required":"No trigger"));return;
  }
  const unit=(label,value,t)=>el("div","",el("span","",label),el("strong","",score(value)),el("span","",t));
  body.append(el("div","comparison",unit("Original borough",r.priority_score_original,r.priority_tier_original),
    el("span","","→"),unit("Tract accessibility",r.priority_score,r.priority_tier)),
    el("p","smallLabel","SCORE BREAKDOWN"),line("Severity × weather",r.severity.toFixed(2)+" × "+r.weather.toFixed(2)),
    line("Weighted severity",(r.severity*r.weather).toFixed(2)),line("Geographic impact",score(r.impact)),
    line("Complaint calibration",score(r.complaints)),line("Tract accessibility",score(r.accessibility)));
  const uncertainty=el("details","",el("summary","","Demographics & review flags"));
  uncertainty.append(el("p","","Borough accessibility "+score(r.accessibility_original)+" → tract accessibility "+score(r.accessibility)+"."));
  for(const [label,key] of [["Age 65+","age65"],["Disability","disability"]]){
    const value=r[key+"_pct"],margin=r[key+"_pct_moe_derived"];
    uncertainty.append(el("p","",label+" (tract): "+(value==null?"Unavailable":value.toFixed(2)+"%")+
      (margin==null?" · Margin unavailable":" ± "+margin.toFixed(2)+" pp")+
      (r[key+"_moe_exceeds_estimate"]?" · Margin exceeds estimate":"")));
  }
  uncertainty.append(el("p","","Tract "+(r.GEOID??"unmatched")+" · "+(r.missing_estimate_fallback?"Neutral fallback":"Demographics available")+
    (r.borough_mismatch?" · Source/tract borough disagreement":"")),el("p","","Review: "+explain(r.operational_review_reason)+
    " · Emergency: "+(r.emergency_review_required?"required":"no trigger")));
  body.append(uncertainty);
}
async function selectIncident(id,body,base,signal){
  const selected=++state.selected;
  try{
    const r=await json(base+"/incidents/"+encodeURIComponent(id)+"/score",signal);
    if(selected===state.selected&&!signal.aborted){showRecord(r,body);state.map?.select(id);}
  }catch(e){reportError(e);}
}
async function overview(root,m,base,signal){
  root.append(kpis(m.workload));
  const {body,panel}=inspector(),tools=el("div","mapTools"),stage=el("div","mapStage"),canvas=el("canvas");
  canvas.setAttribute("aria-label","NYC incident map. Use the incident index for a keyboard-accessible list.");
  const counter=el("span","",fmt(m.workload.scored)+" mapped");
  const controls=el("div","mapControls");
  for(const [text,label,fn] of [["+","Zoom in",()=>state.map?.zoomBy(1.5)],["−","Zoom out",()=>state.map?.zoomBy(2/3)],
      ["⌖","Reset extent",()=>state.map?.reset()]]){
    const b=button(text,fn);b.title=label;b.setAttribute("aria-label",label);controls.append(b);
  }
  stage.append(canvas,controls);
  const mapPanel=el("section","panel",head("Incident map","2024 Census tracts · New York City",icon("map")),
    tools,stage,el("div","mapFoot",counter,el("span","","Select a point to inspect"),el("span","",fmt(m.workload.excluded)+" excluded from map")));
  root.append(el("div","mapGrid",mapPanel,panel));
  const tierTitle=button("View review queue →",()=>navTo("reviews"));
  const workload=m.workload;
  root.append(el("div","reviewSummary lower",
    el("section","panel",head("Numerical priority","Distribution among scored incidents"),
      table(["Priority tier","Incidents","Share of scored"],[...tiers].reverse().map(t=>[badge(t),fmt(m.tiers[t]),pct(m.tier_rates[t])]))),
    el("section","panel",head("Review workload","Each triggered incident counted once",tierTitle),
      el("div","panelText workloadLines",line("Numerical High or Critical",fmt(workload.urgent)),
        line("Scored operational reviews",fmt(workload.scored_reviews)),line("Additional unscored hazards",fmt(workload.excluded_hazards)),
        line("Hazard flags across both paths",fmt(workload.hazard_flags)),
        line("Emergency-review flags across both paths",fmt(workload.emergency_flags))))));
  let tier="All";
  for(const t of ["All",...tiers]){
    const b=button(t,()=>{tier=t;state.map?.filter(t);for(const x of tools.children)x.setAttribute("aria-pressed",x===b);
      counter.textContent=fmt(t==="All"?m.workload.scored:m.tiers[t])+" mapped";},"chip");
    if(t!=="All")b.prepend(el("span","dot "+t));b.setAttribute("aria-pressed",t==="All");tools.append(b);
  }
  async function allPoints(){
    const points=[];let cursor=null;
    do{
      const query=new URLSearchParams({limit:"1000"});if(cursor)query.set("cursor",cursor);
      const page=await json(base+"/map?"+query,signal);points.push(...page.features);cursor=page.next_cursor;
    }while(cursor);
    return points;
  }
  const [geometry,points]=await Promise.all([state.geometry??json("/api/v1/geography",signal),allPoints()]);
  if(signal.aborted)return;state.geometry=geometry;
  state.map=mapView(canvas,geometry,points,id=>selectIncident(id,body,base,signal));state.map.filter(tier);
  if(points.length)await selectIncident(points[0].id,body,base,signal);
}
async function listScreen(root,m,base,signal,kind){
  const w=m.workload;
  const intro=kind==="reviews"?fmt(w.scored_reviews)+" scored reviews · "+fmt(w.numerical_only)+" numerical only · "+
    fmt(w.hazard_only)+" hazard only · "+fmt(w.both)+" dual trigger":
    kind==="exclusions"?fmt(w.excluded)+" excluded · "+fmt(w.excluded_hazards)+" flagged for additional review":fmt(w.raw)+" archived reports";
  const {panel,body}=inspector(),content=el("div"),controls=el("div","mapTools"),list=el("section","panel",head(screens[kind][1],intro),controls,content);
  root.append(el("div","listLayout",list,panel));
  let history=[null],page=0,hazard=false,generation=0;
  if(kind==="exclusions"){
    for(const [label,flag] of [["All excluded",false],["Hazard-flagged",true]]){
      const b=button(label,()=>{hazard=flag;page=0;history=[null];for(const other of controls.children)other.setAttribute("aria-pressed",other===b);load().catch(reportError);},"chip");
      b.setAttribute("aria-pressed",flag===hazard);controls.append(b);
    }
  }
  async function load(){
    const gen=++generation,query=new URLSearchParams({limit:"15"});if(history[page])query.set("cursor",history[page]);
    if(hazard)query.set("hazard","true");
    const result=await json(base+"/"+kind+"?"+query,signal);if(gen!==generation||signal.aborted)return;
    const rows=result.items.map(r=>[button(r.unique_key,()=>selectIncident(r.unique_key,body,base,signal),"rowBtn"),
      r.descriptor||r.complaint_type,r.borough,badge(r.priority_tier),kind==="exclusions"?
      (r.hazard_review_required?(r.emergency_review_required?"Hazard + emergency":"Hazard review"):explain(r.coordinate_finding)):
      explain(r.operational_review_reason??r.exclusion_reason)]);
    const prev=button("Previous",()=>{page--;load().catch(reportError);});
    const next=button("Next",()=>{history[++page]=result.next_cursor;load().catch(reportError);});
    prev.disabled=!page;next.disabled=!result.next_cursor;
    content.replaceChildren(table(["311 ID","Descriptor","Borough","Tier",kind==="exclusions"?"Finding":"Review trigger"],rows),
      el("div","rowActions",fmt(result.total)+" reports · Page "+(page+1),el("div","",prev,next)));
    if(rows.length){++state.selected;showRecord(result.items[0],body);}
  }
  await load();
}
async function render(){
  state.controller?.abort();state.map?.dispose();state.map=null;
  const controller=new AbortController();state.controller=controller;
  const {signal}=controller,view=state.screen,base="/api/v1/cohorts/"+state.cohort;
  const [short,title,subtitle]=screens[view];$("breadcrumb").textContent=short;$("pageTitle").textContent=title;$("subtitle").textContent=subtitle;
  for(const b of $("nav").children){if(b.dataset.screen===view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");}
  const root=$("workspace");root.replaceChildren();$("status").textContent="Loading verified historical data…";
  try{
    const m=await json(base+"/metrics",signal);if(signal.aborted)return;$("status").replaceChildren();
    if(view==="overview"){await overview(root,m,base,signal);return;}
    if(["reviews","exclusions","incidents"].includes(view)){await listScreen(root,m,base,signal,view);return;}
    if(view==="allocation"){
      const {items}=await json(base+"/allocation",signal);if(signal.aborted)return;
      root.append(kpis(m.workload),el("section","panel",head("Urgent allocation","High + Critical share of scored reports · Manhattan reference"),
        table(["Source borough","Urgent / scored","Urgent rate","DIR","Exact ratio","0.80 criterion","Review rate"],
          items.map(r=>[r.borough,fmt(r.urgent)+" / "+fmt(r.scored),pct(r.urgent_rate),r.dir?.toFixed(6)??"Unavailable",
            r.dir_fraction??"—",r.dir==null?explain(r.dir_reason):el("b",r.dir_status==="below_0.80"?"warning":"",
              r.dir_status==="below_0.80"?"Below 0.80":"At / above 0.80"),pct(r.review_rate)]))));
      return;
    }
    const p=await json(base+"/provenance",signal);if(signal.aborted)return;
    const block=el("div","panelText");for(const [label,value] of [["Accessibility candidate",p.candidate],["Frozen checkpoint",p.checkpoint],
      ["Evaluation manifest SHA-256",p.evaluation_sha256],["2024 TIGER boundary SHA-256",p.boundary_sha256]]){
      block.append(el("p","smallLabel prov",label),el("code","hash",value));
    }
    root.append(el("section","panel",head("Verified source archive","SHA-256 checked at startup"),block));
    for(const [week,run] of Object.entries(p.runs)){
      const text=el("div","panelText",el("p","","NYC creation dates "+run.start+" through "+run.end_exclusive+" (exclusive)."));
      for(const [key,value] of Object.entries({summary:run.summary_sha256,source:run.source_manifest_sha256,...run.output_sha256})){
        text.append(el("div","smallLabel prov",key),el("code","hash",value));
      }
      root.append(el("section","panel lower",head(week==="week1"?"Development week 1":"Development week 2"),text));
    }
  }catch(e){reportError(e);}
}
render();
