const colors = {Low:"#3b876b", Medium:"#cc9c25", High:"#d9662f", Critical:"#a53a58"};
const boroughs = [
  ["BRONX",-73.862,40.868], ["MANHATTAN",-73.981,40.796], ["QUEENS",-73.796,40.751],
  ["BROOKLYN",-73.961,40.632], ["STATEN ISLAND",-74.157,40.549]
];
const bbox = [-74.267,40.475,-73.698,40.923];

export function mapView(canvas, geography, points, onSelect) {
  const ctx=canvas.getContext("2d");
  // The archive supplies descending score order. Paint its first record last.
  const paintOrder=points.slice().reverse();
  let zoom=1, dx=0, dy=0, tier="All", selected=null, drag=null, hits=[];
  let width=0, height=0, scale=1, radius=0;
  // A local equirectangular projection centered on NYC. Data remain WGS84.
  const cx=(bbox[0]+bbox[2])/2, cy=(bbox[1]+bbox[3])/2, aspect=Math.cos(cy*Math.PI/180);
  function project([lon,lat]) {
    return [width/2+dx+(lon-cx)*aspect*scale*zoom,height/2+dy-(lat-cy)*scale*zoom];
  }
  // Cache tract outlines in projected coordinates. Pan/zoom only changes the canvas transform.
  const paths = geography.features.map(f=>{
    const path=new Path2D();
    const polygons=f.geometry.type==="Polygon"?[f.geometry.coordinates]:f.geometry.coordinates;
    for(const polygon of polygons) for(const ring of polygon) {
      ring.forEach(([x,y],i)=>path[i?"lineTo":"moveTo"]((x-cx)*aspect,cy-y));
      path.closePath();
    }
    return path;
  });
  function draw(){
    const rect=canvas.getBoundingClientRect();
    width=rect.width; height=rect.height;
    const dpr=Math.min(window.devicePixelRatio||1,2);
    if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){
      canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
    }
    ctx.setTransform(dpr,0,0,dpr,0,0);
    scale=Math.min((width-24)/((bbox[2]-bbox[0])*aspect),(height-14)/(bbox[3]-bbox[1]));
    ctx.fillStyle="#dce8e4";ctx.fillRect(0,0,width,height);
    ctx.strokeStyle="#cdded9";ctx.lineWidth=.55;ctx.beginPath();
    for(let i=-height;i<width;i+=10){ctx.moveTo(i,0);ctx.lineTo(i+height,height);}
    ctx.stroke();
    ctx.save();ctx.translate(width/2+dx,height/2+dy);ctx.scale(scale*zoom,scale*zoom);
    ctx.lineWidth=.52/(scale*zoom);ctx.strokeStyle="#c0cbb8";ctx.fillStyle="#f2f2e4";
    for(const path of paths){ctx.fill(path,"evenodd");ctx.stroke(path);}
    ctx.restore();
    hits=[];
    radius=Math.min(4.5,1.7*Math.sqrt(zoom));
    for(const p of paintOrder){
      if(tier!=="All"&&p.properties.tier!==tier)continue;
      const [x,y]=project(p.geometry.coordinates);
      if(x<0||x>width||y<0||y>height)continue;
      ctx.fillStyle=colors[p.properties.tier];ctx.globalAlpha=.78;
      ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fill();
      hits.push({x,y,id:p.id});
    }
    ctx.globalAlpha=1;ctx.font='bold 10px "Segoe UI",sans-serif';ctx.textAlign="center";ctx.lineWidth=3;
    for(const [name,lon,lat] of boroughs){
      const [x,y]=project([lon,lat]);ctx.strokeStyle="#f6f7ea";ctx.strokeText(name,x,y);
      ctx.fillStyle="#394d42";ctx.fillText(name,x,y);
    }
    if(selected){
      const hit=hits.find(h=>h.id===selected);
      if(hit){ctx.beginPath();ctx.arc(hit.x,hit.y,7,0,Math.PI*2);ctx.strokeStyle="white";ctx.lineWidth=4;ctx.stroke();ctx.strokeStyle="#16392c";ctx.lineWidth=1.8;ctx.stroke();}
    }
    ctx.fillStyle="#58766f";ctx.font='600 10px "Segoe UI",sans-serif';ctx.textAlign="left";
    ctx.fillText("↑ N",12,20);
  }
  function zoomBy(factor,x=width/2,y=height/2){
    const next=Math.max(1,Math.min(14,zoom*factor)), ratio=next/zoom;
    dx=(dx+width/2-x)*ratio+x-width/2;dy=(dy+height/2-y)*ratio+y-height/2;
    zoom=next;draw();
  }
  canvas.addEventListener("wheel",e=>{e.preventDefault();zoomBy(e.deltaY<0?1.25:.8,e.offsetX,e.offsetY);},{passive:false});
  canvas.onpointerdown=e=>{drag={x:e.clientX,y:e.clientY,dx,dy};canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(drag){dx=drag.dx+e.clientX-drag.x;dy=drag.dy+e.clientY-drag.y;draw();}};
  canvas.onpointercancel=()=>{drag=null;};
  canvas.onpointerup=e=>{
    if(drag&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<5){
      const rect=canvas.getBoundingClientRect();
      let best=e.pointerType==="touch"?22:10,match=null;
      for(let i=hits.length-1;i>=0;i--){
        const h=hits[i],dist=Math.hypot(h.x-e.clientX+rect.left,h.y-e.clientY+rect.top);
        if(dist<=radius){match=h;break;}
        if(dist<best){best=dist;match=h;}
      }
      if(match)onSelect(match.id);
    }
    drag=null;
  };
  const observer=new ResizeObserver(draw);observer.observe(canvas);draw();
  return {filter(t){tier=t;draw();},select(id){selected=id;draw();},zoomBy,
          reset(){zoom=1;dx=dy=0;draw();},dispose(){observer.disconnect();}};
}
