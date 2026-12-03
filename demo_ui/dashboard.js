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
  const cards=[["Raw reports",w.raw,state.sample?"Fictional reports":"Original 311 reports","incidents"],["Scored incidents",w.scored,"Numerical priority assigned","scored"],
    ["Excluded reports",w.excluded,"Data-quality backlog","exclusions"],["Triggered reviews",w.triggered_reviews,"Priority or hazard trigger","provenance"]];
  return el("section","kpis",...cards.map(([label,value,note,glyph],i)=>el("div","kpi"+(i===3?" accent":""),
    el("div","kpiTop",label,icon(glyph)),el("strong","",fmt(value)),el("small","",note))));
}
function inspector(){
  const body=el("div","inspectBody",el("p","desc","Select an incident to inspect its archived record."));
  return {body,panel:el("section","panel inspector",head("Incident inspector",null,icon("incidents")),body)};
}
function line(label,value){return el("div","lineItem",el("span","",label),el("b","",value));}
function scoreTerm(label,value){
  const bar=el("meter","termBar");
  bar.max=7.5; // Largest additive term in the frozen formula (5 severity × 1.5 weather).
  bar.value=value;
  bar.setAttribute("aria-hidden","true"); // The adjacent text gives the label and points.
  return el("div","",line(label,score(value)),bar);
}
function showRecord(r,body){
  body.replaceChildren(el("div","metaLine",el("span","mono",(state.sample?"Sample / ":"311 / ")+r.unique_key),badge(r.priority_tier)),
    el("h3","",r.descriptor||r.complaint_type),el("div","subtle",r.borough+" · "+r.created_date.slice(0,10)));
  const flags=el("div","reviewFlags",line("Hazard review",r.hazard_review_required?"Required":"No trigger"),
    line("Emergency review",r.emergency_review_required?"Required":"No trigger"));
  const ruleExplanation={urgent_review:"Descriptor matched the emergency-review rule.",
    hazard_review:"Descriptor matched the hazard-only rule.",no_rule_match:"Descriptor did not match a review rule.",
    descriptor_missing:"No descriptor was available for screening."};
  flags.append(el("p","auditNote",ruleExplanation[r.hazard_review_level]??explain(r.hazard_review_level)));
  if(r.hazard_review_reason)flags.append(line("Archived reason",r.hazard_review_reason));
  body.append(flags);
  if(r.status==="excluded"){
    const findings={both_missing:"Both coordinate fields are missing.",see_axis_status:"At least one axis has an unusable value.",
      outside_cleaning_bounds:"The coordinate pair falls outside the pipeline’s NYC bounds.",
      no_NYC_tract:"The point did not match an NYC tract.",ambiguous_tract:"The point matched multiple tracts.",
      source_tract_borough_disagreement:"The tract borough differs from the source borough.",consistent:"No coordinate inconsistency was flagged."};
    const reasons={unusable_coordinate_pair:"Scoring requires two usable coordinates.",
      outside_cleaning_bounds:"Scoring excludes points outside the NYC bounds.",
      other_cleaning_filter:"Another cleaning filter excluded this report. The archive does not specify which one."};
    body.append(el("p","desc","Numerical score and tier are unassigned."),el("p","smallLabel","COORDINATE AUDIT"));
    for(const axis of ["latitude","longitude"]){
      const label=axis==="latitude"?"Latitude":"Longitude",token=r[axis+"_token"];
      body.append(line(label+" status",explain(r[axis+"_status"])),
        line(label+" token",token==null?"Unavailable":token===""?'"" (empty)':JSON.stringify(token)));
    }
    body.append(line("Coordinate finding",findings[r.coordinate_finding]??explain(r.coordinate_finding)),
      line("Exclusion reason",reasons[r.exclusion_reason]??explain(r.exclusion_reason)));return;
  }
  const unit=(label,value,t)=>el("div","",el("span","",label),el("strong","",score(value)),el("span","",t));
  const change=r.priority_score-r.priority_score_original;
  body.append(el("div","comparison",unit("Original borough",r.priority_score_original,r.priority_tier_original),
    el("span","","→"),unit("Tract accessibility",r.priority_score,r.priority_tier)),
    line("Change from original",(change>0?"+":"")+score(change)+" points"),
    el("p","smallLabel","CANDIDATE SCORE BREAKDOWN"),
    scoreTerm("Severity × weather ("+score(r.severity)+" × "+score(r.weather)+")",r.severity*r.weather),
    scoreTerm("Geographic impact",r.impact),scoreTerm("Complaint calibration",r.complaints),
    scoreTerm("Tract accessibility",r.accessibility),line("Review trigger",explain(r.operational_review_reason)));
  const uncertainty=el("details","",el("summary","","Demographics"));
  uncertainty.append(el("p","","Borough accessibility "+score(r.accessibility_original)+" → tract accessibility "+score(r.accessibility)+"."));
  for(const [label,key] of [["Age 65+","age65"],["Disability","disability"]]){
    const value=r[key+"_pct"],margin=r[key+"_pct_moe_derived"];
    uncertainty.append(el("p","",label+" (tract): "+(value==null?"Unavailable":value.toFixed(2)+"%")+
      (margin==null?" · Margin unavailable":" ± "+margin.toFixed(2)+" pp")+
      (r[key+"_moe_exceeds_estimate"]?" · Margin exceeds estimate":"")));
  }
  uncertainty.append(el("p","","Tract "+(r.GEOID??"unmatched")+" · "+(r.missing_estimate_fallback?"Neutral fallback":"Demographics available")+
    (r.borough_mismatch?" · Source/tract borough disagreement":"")));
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
  const mapPanel=el("section","panel",head("Incident map",state.sample?"Fictional locations · Schematic boundaries":"2024 Census tracts · New York City",icon("map")),
    tools,stage,el("div","mapFoot",counter,el("span","","Select a point to inspect"),el("span","",fmt(m.workload.excluded)+" excluded from map")));
  const layout=el("div","mapGrid",mapPanel,panel);
  const expand=button("Expand map",()=>{
    const expanded=layout.classList.toggle("expandedMap");
    expand.textContent=expanded?"Restore map":"Expand map";
    expand.setAttribute("aria-expanded",String(expanded));
  });
  stage.id="incident-map-stage";
  expand.setAttribute("aria-controls",stage.id);expand.setAttribute("aria-expanded","false");
  mapPanel.querySelector(".panelHead").append(expand);
  root.append(layout);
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
function incidentFilters(kind,apply){
  const form=el("form","incidentFilters");
  function field(label,name,input){
    input.name=name;
    form.append(el("label","",label,input));
  }
  function choices(label,name,options){
    const select=el("select");
    for(const [value,text] of options){
      const option=el("option","",text);option.value=value;select.append(option);
    }
    field(label,name,select);
  }
  const all=[["","All"]];
  const triggers=[["high_or_critical","Priority only"],["hazard_flag","Hazard only"],["high_or_critical_and_hazard","Priority + hazard"]];
  if(kind==="incidents"){
    const search=el("input");search.type="search";search.maxLength=160;
    field(state.sample?"Sample ID or descriptor":"311 ID or descriptor","q",search);
    choices("Source borough","borough",all.concat(["Bronx","Brooklyn","Manhattan","Queens","Staten Island"].map(x=>[x,x])));
    choices("Priority","tier",all.concat([...tiers,"Unscored"].map(x=>[x,x])));
    triggers.push(["no_trigger","No trigger"]);
  }
  choices("Review trigger","trigger",all.concat(triggers));
  choices("Emergency review","emergency",all.concat([["true","Required"],["false","No trigger"]]));
  if(kind==="incidents"){
    for(const [label,name] of [["Minimum score","min_score"],["Maximum score","max_score"]]){
      const input=el("input");input.type="number";input.min="1";input.max="14.5";input.step="0.01";field(label,name,input);
    }
    choices("Sort by","sort",[["score_desc","Score: highest first"],["score_asc","Score: lowest first"],
      ["id_asc","ID: ascending"],["id_desc","ID: descending"]]);
  }
  const submit=el("button","chip","Apply");submit.type="submit";
  form.append(submit,button("Clear",()=>{form.reset();form.requestSubmit();},"chip"));
  form.addEventListener("submit",event=>{
    event.preventDefault();
    const {min_score:min,max_score:max}=form.elements;
    if(min?.value && max.value && min.valueAsNumber>max.valueAsNumber){
      max.setCustomValidity("Enter a maximum at least as large as the minimum.");max.reportValidity();max.setCustomValidity("");return;
    }
    apply(new URLSearchParams([...new FormData(form)].filter(([,value])=>value!=="")));
  });
  return form;
}
async function listScreen(root,m,base,signal,kind){
  const w=m.workload;
  const intro=kind==="reviews"?fmt(w.scored_reviews)+" scored reviews · "+fmt(w.numerical_only)+" numerical only · "+
    fmt(w.hazard_only)+" hazard only · "+fmt(w.both)+" dual trigger":
    kind==="exclusions"?fmt(w.excluded)+" excluded · "+fmt(w.excluded_hazards)+" flagged for additional review":fmt(w.raw)+" archived reports";
  const {panel,body}=inspector(),content=el("div"),controls=el("div","mapTools"),list=el("section","panel",head(screens[kind][1],intro),controls,content);
  root.append(el("div","listLayout",list,panel));
  let hazard=false,generation=0;
  let filters=new URLSearchParams();
  function reset(){
    ++state.selected;
    content.replaceChildren();body.replaceChildren();
    load().catch(reportError);
  }
  if(kind==="incidents"||kind==="reviews")controls.replaceWith(incidentFilters(kind,selection=>{
    filters=selection;reset();
  }));
  if(kind==="exclusions"){
    for(const [label,flag] of [["All excluded",false],["Hazard-flagged",true]]){
      const b=button(label,()=>{hazard=flag;for(const other of controls.children)other.setAttribute("aria-pressed",other===b);reset();},"chip");
      b.setAttribute("aria-pressed",flag===hazard);controls.append(b);
    }
  }
  async function load(history=[null]){
    const page=history.length-1;
    const gen=++generation,query=new URLSearchParams(filters);query.set("limit","15");
    if(history[page])query.set("cursor",history[page]);
    if(hazard)query.set("hazard","true");
    let result;
    try{result=await json(base+"/"+kind+"?"+query,signal);}
    catch(error){if(gen===generation&&!signal.aborted)throw error;return;}
    if(gen!==generation||signal.aborted)return;
    $("status").replaceChildren();
    function highlight(btn){
      content.querySelector("[aria-current]")?.removeAttribute("aria-current");
      btn.setAttribute("aria-current","true");
    }
    const rows=result.items.map(r=>[button(r.unique_key,event=>{
      highlight(event.currentTarget);selectIncident(r.unique_key,body,base,signal);
    },"rowBtn"),
      r.descriptor||r.complaint_type,r.borough,badge(r.priority_tier),...(kind==="incidents"?[score(r.priority_score)]:[]),kind==="exclusions"?
      (r.hazard_review_required?(r.emergency_review_required?"Hazard + emergency":"Hazard review"):explain(r.coordinate_finding)):
      r.status==="excluded"?(r.hazard_review_required?"Hazard flag":"No trigger"):explain(r.operational_review_reason)]);
    async function navigate(target){
      prev.disabled=true;next.disabled=true;
      try{await load(target);}
      catch(error){prev.disabled=!page;next.disabled=!result.next_cursor;reportError(error);}
    }
    const prev=button("Previous",()=>navigate(history.slice(0,-1)));
    const next=button("Next",()=>navigate([...history,result.next_cursor]));
    prev.disabled=!page;next.disabled=!result.next_cursor;
    content.replaceChildren(table([state.sample?"Sample ID":"311 ID","Descriptor","Borough","Tier",...(kind==="incidents"?["Score"]:[]),kind==="exclusions"?"Finding":"Review trigger"],rows),
      el("div","rowActions",fmt(result.total)+" reports · Page "+(page+1),el("div","",prev,next)));
    ++state.selected;
    if(rows.length){highlight(rows[0][0]);showRecord(result.items[0],body);}
    else body.replaceChildren(el("p","desc","No matching incidents."));
  }
  await load();
}
function chartTrack(value,max,references=[]){
  const ns="http://www.w3.org/2000/svg";
  const track=document.createElementNS(ns,"svg");
  track.setAttribute("aria-hidden","true");
  function shape(tag,attributes){
    const node=document.createElementNS(ns,tag);
    for(const [key,v] of Object.entries(attributes))node.setAttribute(key,v);
    track.append(node);
  }
  if(value!=null)shape("rect",{width:100*value/max+"%",y:"24%",height:"52%",rx:2});
  for(const ref of references){
    const x=100*ref/max+"%";
    shape("line",{x1:x,x2:x,y1:0,y2:"100%",class:ref===0.8?"criterion":"reference"});
  }
  return track;
}
function allocationChart(items){
  const max=Math.max(1,...items.map(r=>r.dir??0))*1.08;
  const chart=el("div","metricChart dirChart");
  for(const r of items){
    chart.append(el("div","chartRow",el("b","",r.borough),chartTrack(r.dir,max,[0.8,1]),
      el("span","",r.dir==null?"Unavailable · "+explain(r.dir_reason):r.dir.toFixed(6))));
  }
  return el("section","panel",head("Borough disparate impact ratio","Dashed line: 0.80 criterion · Solid line: 1.00 Manhattan reference"),chart);
}
function sensitivityChart(m){
  const chart=el("div","metricChart sensitivityChart");
  const primary={urgent_rate:m.workload.urgent_rate,urgent:m.workload.urgent,available:m.workload.scored};
  for(const [label,s] of [["Lower margin",m.sensitivity.minus_margin],["Primary",primary],["Upper margin",m.sensitivity.plus_margin]]){
    chart.append(el("div","chartRow",el("b","",label),chartTrack(s.urgent_rate,1),
      el("span","",pct(s.urgent_rate)+" · "+fmt(s.urgent)+" / "+fmt(s.available))));
  }
  return el("section","panel lower",head("Demographic sensitivity",
    "High or Critical share among available scored incidents. Lower and upper margins are exploratory scenarios, not confidence intervals."),chart);
}
async function render(){
  state.controller?.abort();state.map?.dispose();state.map=null;
  const controller=new AbortController();state.controller=controller;
  const {signal}=controller,view=state.screen,base="/api/v1/cohorts/"+state.cohort;
  const [short,title,subtitle]=screens[view];$("breadcrumb").textContent=short;$("pageTitle").textContent=title;$("subtitle").textContent=subtitle;
  for(const b of $("nav").children){if(b.dataset.screen===view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");}
  const root=$("workspace");root.replaceChildren();$("status").textContent="Loading local data…";
  if(state.sample && ["overview","incidents","provenance"].includes(view))$("subtitle").textContent="Fictional reports from the bundled synthetic dataset.";
  try{
    const m=await json(base+"/metrics",signal);if(signal.aborted)return;$("status").replaceChildren();
    if(view==="overview"){await overview(root,m,base,signal);return;}
    if(["reviews","exclusions","incidents"].includes(view)){await listScreen(root,m,base,signal,view);return;}
    if(view==="allocation"){
      const {items}=await json(base+"/allocation",signal);if(signal.aborted)return;
      root.append(kpis(m.workload),allocationChart(items));
      if(m.sensitivity)root.append(sensitivityChart(m));
      root.append(
        el("section","panel lower",head("Urgent allocation","High + Critical share of scored reports · Manhattan reference"),
        table(["Source borough","Urgent / scored","Urgent rate","DIR","Exact ratio","0.80 criterion","Review rate"],
          items.map(r=>[r.borough,fmt(r.urgent)+" / "+fmt(r.scored),pct(r.urgent_rate),r.dir?.toFixed(6)??"Unavailable",
            r.dir_fraction??"—",r.dir==null?explain(r.dir_reason):el("b",r.dir_status==="below_0.80"?"warning":"",
              r.dir_status==="below_0.80"?"Below 0.80":"At / above 0.80"),pct(r.review_rate)]))));
      return;
    }
    const p=await json(base+"/provenance",signal);if(signal.aborted)return;
    if(state.sample){
      root.append(el("section","panel",head("Synthetic sample provenance",p.description),
        el("div","panelText",el("p","","Sample bundle SHA-256"),el("code","hash",p.sample_sha256))));
      return;
    }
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
async function initialize(){
  const metadata=await json("/api/v1/cohorts");
  state.sample=metadata.data_kind==="synthetic";
  const labels={combined:"Nov 1–14, 2026 · Combined",week1:"Nov 1–7, 2026 · Week 1",
    week2:"Nov 8–14, 2026 · Week 2",sample:"Synthetic sample"};
  for(const key of ["combined","week1","week2","sample"].filter(key=>metadata.cohorts.includes(key))){
    $("cohort").add(new Option(labels[key],key));
  }
  state.cohort=$("cohort").value;
  document.querySelector(".archiveTag").textContent=metadata.context;
  document.title="CityPulse · "+metadata.context;
  document.querySelector("footer").textContent=state.sample?"Synthetic reports and schematic geography. All values are illustrative.":
    "Historical November 2026 development data. Scores describe archived numerical priorities and do not prescribe repairs.";
  await render();
}
initialize().catch(reportError);
