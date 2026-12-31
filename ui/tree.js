// The passive tree map: whole tree, hover text, the player's points, plans that light up what to add and remove,
// and the editor: a click puts a point in or takes it out, and Path of Building works out the numbers.
(()=>{
const $=i=>document.getElementById(i),cv=$("map"),cx=cv.getContext("2d"),SIZE={small:[74,100],notable:[112,160],keystone:[164,222],jewel:[110,160],begin:[0,96]};
let L=null,by=new Map(),links=new Map(),art={},mine={},cls="",asc="",view={x:0,y:0,z:.03},hover=null,plan=null,focus="",held="",pulse=0,auto=true,wanted="",plans=new Map(),forId="",found=new Set(),flight=0,queued=false,seq=0,wset=0,attr=1,way=new Set(),wayOut=false,lookT=0,looking=false,tipAt=[0,0],moreOpen=false;
// The tree being edited: its points, what Path of Building said last, and the clicks still waiting
let ed={id:"",key:"",pts:null,own:new Map(),lost:{},reach:new Map(),data:null,undo:[],jobs:[],busy:false};const looks=new Map();
const say=t=>$("mapSay").textContent=t;
function draw(){if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;paint()})}}
function picture(name,must){if(!art[name]){const i=new Image;i.onload=()=>{i.ready=true;draw()};i.onerror=()=>{if(must)say("The game pictures could not be read from Path of Building, so the map uses plain dots.")};i.src="/api/anvil/tree-art/"+encodeURIComponent(name);art[name]=i}return art[name].ready?art[name]:null}
const shown=n=>!n.a||n.a===((L.same_as||{})[asc]||asc);
// The points as they are now: a plan is always shown on the player's own tree, not on the one being edited
const now=id=>{if(plan||!ed.pts)return mine[id];const p=ed.pts.get(id);return p?{...p,text:words(id)}:mine[id]&&mine[id].free?mine[id]:undefined};
const mark=id=>!plan?(!ed.pts||!ed.id||!L||!by.has(id)?"":ed.pts.has(id)?(ed.own.has(id)?"":"add"):ed.own.has(id)?"drop":""):plan.addSet.has(id)?"add":plan.dropSet.has(id)?"drop":plan.key==="spot"&&plan.words.has(id)?"look":"";
function paint(){
 const r=devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;if(!L||!W)return;
 if(cv.width!==Math.round(W*r)||cv.height!==Math.round(H*r)){cv.width=Math.round(W*r);cv.height=Math.round(H*r)}
 const z=view.z;cx.setTransform(r,0,0,r,0,0);cx.fillStyle="#07090b";cx.fillRect(0,0,W,H);
 cx.setTransform(r*z,0,0,r*z,r*(W/2-view.x*z),r*(H/2-view.y*z));
 const x0=view.x-W/2/z-260,x1=view.x+W/2/z+260,y0=view.y-H/2/z-260,y1=view.y+H/2/z+260,inside=n=>n.x>x0&&n.x<x1&&n.y>y0&&n.y<y1;
 const back=picture(asc||cls),ring=picture("ring");
 if(back)cx.drawImage(back,-1500,-1500,3000,3000);if(ring)cx.drawImage(ring,-2000,-2000,4000,4000);
 // lines, grouped so that each colour is one stroke
 const wide=Math.max(9,1.1/z),group={off:[],on:[],w1:[],w2:[],w3:[],add:[],drop:[],way:[]};
 for(const l of L.lines){const a=by.get(l[0]),b=by.get(l[1]);if(!shown(a)||!shown(b)||(!inside(a)&&!inside(b)))continue;
  const ta=now(a.id)||(!plan&&mark(a.id)==="drop"),tb=now(b.id)||(!plan&&mark(b.id)==="drop"),ma=mark(a.id),mb=mark(b.id);let g="off";
  if((ma==="add"&&(mb==="add"||(tb&&mb!=="drop")))||(mb==="add"&&ta&&ma!=="drop"))g="add";else if(ta&&tb&&(ma==="drop"||mb==="drop"))g="drop";else if(ta&&tb)g=(ta.set||tb.set)?"w"+(ta.set||tb.set):"on";;if(way.has(a.id)&&(way.has(b.id)||tb)||way.has(b.id)&&ta)g="way";group[g].push(l,a,b)}
 const LOOK={off:["#3c3a35",wide],on:["#e8bf6a",wide*1.7],w1:["#e8bf6a",wide*1.7],w2:["#e8bf6a",wide*1.7],w3:["#e8bf6a",wide*1.7],add:["#5ff08a",wide*2.4],drop:["#ff5140",wide*2.4],way:[wayOut?"#ff9a80":"#c9ffd9",wide*2.4]};
 for(const g in group){if(!group[g].length)continue;cx.strokeStyle=LOOK[g][0];cx.lineWidth=LOOK[g][1];cx.beginPath();for(let i=0;i<group[g].length;i+=3){const arc=group[g][i][2],a=group[g][i+1],b=group[g][i+2];if(arc){cx.moveTo(arc[0]+arc[2]*Math.cos(arc[3]),arc[1]+arc[2]*Math.sin(arc[3]));cx.arc(arc[0],arc[1],arc[2],arc[3],arc[4])}else{cx.moveTo(a.x,a.y);cx.lineTo(b.x,b.y)}}cx.stroke()}
 // far away: small points are dots, big ones keep their icon. close up: everything is as in the game
 const bare=!Object.keys(mine).length&&!(ed.pts&&ed.pts.size),near=z>.06,frames=near&&picture("frames",true),small=z>.02&&picture("small"),large=picture("large",true),reward=picture("reward"),far={notable:13,keystone:20,jewel:12};cx.imageSmoothingQuality="high";
 // The points to take off and put in glow. The one that was clicked beats a few times
 const beat=pulse&&performance.now()-pulse<3200?.5+.5*Math.sin((performance.now()-pulse)/170):0;
 if(plan)for(const n of L.nodes){const m=mark(n.id);if(!m||!shown(n)||!inside(n))continue;const own=n.id===held,rr=Math.max(SIZE[n.k][1]*1.15,20/z)*(own?1.25+beat*.7:1),g=cx.createRadialGradient(n.x,n.y,0,n.x,n.y,rr),c=m==="add"?"95,240,138":"255,81,64";g.addColorStop(0,`rgba(${c},${own?.95:.6})`);g.addColorStop(.45,`rgba(${c},${own?.5:.26})`);g.addColorStop(1,`rgba(${c},0)`);cx.fillStyle=g;cx.beginPath();cx.arc(n.x,n.y,rr,0,7);cx.fill()}
 if(beat&&!matchMedia("(prefers-reduced-motion:reduce)").matches)draw();
 for(const n of L.nodes){if(!shown(n)||!inside(n))continue;const t=now(n.id),m=mark(n.id),lit=t&&m!=="drop"||m==="add",[si,sf]=SIZE[n.k];
  if(frames){cx.fillStyle="#0b0c0d";cx.beginPath();cx.arc(n.x,n.y,sf*.36,0,7);cx.fill();const sheet=n.i&&{large,small,reward}[n.i[0]],s=n.i&&{large:128,small:64,reward:168}[n.i[0]];
   if(sheet&&si&&n.k!=="jewel"){cx.globalAlpha=lit||bare?1:.5;cx.save();cx.beginPath();cx.arc(n.x,n.y,si/2,0,7);cx.clip();cx.drawImage(sheet,n.i[1]%24*s,Math.floor(n.i[1]/24)*s,s,s,n.x-si/2,n.y-si/2,si,si);cx.restore();cx.globalAlpha=1}
   const f=n.f[lit?1:0];if(f>=0)cx.drawImage(frames,f%12*176,Math.floor(f/12)*176,176,176,n.x-sf/2,n.y-sf/2,sf,sf)}
  else if(large&&far[n.k]&&z>.02){const d=Math.max(sf,far[n.k]*Math.min(1,z/.03)/z),sheet=n.i&&{large,small,reward}[n.i[0]],s=n.i&&{large:128,small:64,reward:168}[n.i[0]];cx.fillStyle="#0b0c0d";cx.beginPath();cx.arc(n.x,n.y,d/2,0,7);cx.fill();
   if(sheet&&n.k!=="jewel"){cx.globalAlpha=lit||bare?1:.6;cx.save();cx.beginPath();cx.arc(n.x,n.y,d/2,0,7);cx.clip();cx.drawImage(sheet,n.i[1]%24*s,Math.floor(n.i[1]/24)*s,s,s,n.x-d/2,n.y-d/2,d,d);cx.restore();cx.globalAlpha=1}
   cx.lineWidth=(lit?2.2:1)/z;cx.strokeStyle=m==="add"?"#5ff08a":m==="drop"?"#ff5140":t?"#ffd98a":n.k==="keystone"?"#b9a878":"#6d675b";cx.beginPath();cx.arc(n.x,n.y,d/2,0,7);cx.stroke()}
  else{const d=Math.max(sf*(t||m?.5:.34),(t||m?2:n.k==="small"?.8:n.k==="keystone"?2.8:1.6)/z);cx.fillStyle=m==="add"?"#5ff08a":m==="drop"?"#ff5140":t?(t.set?LOOK["w"+t.set][0]:"#ffd98a"):n.k==="small"?"#57534a":"#8d8676";cx.beginPath();cx.arc(n.x,n.y,d,0,7);cx.fill()}
  if(m||way.has(n.id)||found.has(n.id)||n.id===focus||n===hover){cx.lineWidth=Math.max(12,2.4/z);cx.strokeStyle=n===hover||n.id===focus?"#fff":m==="add"?"#5ff08a":m==="drop"?"#ff5140":way.has(n.id)?LOOK.way[0]:"#7cc4ff";cx.beginPath();cx.arc(n.x,n.y,Math.max(sf*.62,7/z),0,7);cx.stroke()}}
}
function fit(list,most=.42){const p=list.map(i=>by.get(i)).filter(Boolean);if(!p.length)return;const xs=p.map(n=>n.x),ys=p.map(n=>n.y),a=Math.min(...xs),b=Math.max(...xs),c=Math.min(...ys),d=Math.max(...ys),W=cv.clientWidth||800,H=cv.clientHeight||600;go((a+b)/2,(c+d)/2,Math.min(most,W/(b-a+700),H/(d-c+700)))}
function go(x,y,z){const f={...view},my=++flight,t0=performance.now(),ms=matchMedia("(prefers-reduced-motion:reduce)").matches||document.hidden?0:420;const step=t=>{if(my!==flight)return;const k=ms?Math.min(1,(t-t0)/ms):1,e=1-(1-k)**3;view={x:f.x+(x-f.x)*e,y:f.y+(y-f.y)*e,z:f.z*(z/f.z)**e};draw();if(k<1)requestAnimationFrame(step)};if(ms)setTimeout(()=>{if(my===flight){view={x,y,z};draw()}},ms+60);step(performance.now())}
const all=()=>go(0,0,Math.min(cv.clientWidth,cv.clientHeight)/27800);
// ---------- mouse, touch and keys
const at=e=>{const b=cv.getBoundingClientRect();return[e.clientX-b.left,e.clientY-b.top]},world=(px,py)=>[view.x+(px-cv.clientWidth/2)/view.z,view.y+(py-cv.clientHeight/2)/view.z];

function zoom(k,px=cv.clientWidth/2,py=cv.clientHeight/2){flight++;const[a,b]=world(px,py);view.z=Math.max(.018,Math.min(1.3,view.z*k));const[c,d]=world(px,py);view.x+=a-c;view.y+=b-d;draw()}
function pick(px,py){if(!L)return null;const[x,y]=world(px,py);let best=null,near=1e9;for(const n of L.nodes){if(!shown(n))continue;const d=Math.hypot(n.x-x,n.y-y);if(d<Math.max(SIZE[n.k][1]*.5,9/view.z)&&d<near){near=d;best=n}}return best}
function tell(n,px,py){const b=$("mapTip");clearTimeout(lookT);hover=n;way=new Set();wayOut=false;if(!n||!$("mapPick").hidden){hover=null;b.hidden=true;draw();return}
 const t=now(n.id),m=mark(n.id),w=(m==="look"&&plan.words.get(n.id))||(t&&t.text)||(plan&&plan.words.get(n.id))||words(n.id),kind={small:"Passive point",notable:"Notable",keystone:"Keystone",jewel:"Jewel socket",begin:"Ascendancy start"}[n.k];
 let state,tone="note",more="";
 if(plan||!ed.pts||n.k==="begin"){state=m==="add"?"Put a point here":m==="drop"?"Take this point out":t?(t.set?`You have this, weapon set ${t.set} only`:"You have this"):plan?"Not taken":ed.busy?"Not taken. Getting Path of Building ready...":"Not taken";tone=m==="add"?"up":m==="drop"?"down":"note"}
 else if(t){const out=(ed.lost[n.id]||[]).map(String);way=new Set([n.id,...out]);wayOut=true;state="Click to take it out"+(out.length?`. ${out.length} more go${out.length>1?"":"es"} with it`:"");tone="down";if(t.set)more=`Weapon set ${t.set} only`;if(picks(n.id).length)more=(more?more+". ":"")+"Right-click to change what it gives"}
 else{const path=route(n.id);way=new Set(path);if(path.length){state=`Click to put it in: ${path.length} point${path.length>1?"s":""}`;tone="up"}else state="Your tree can't reach this"}
 b.replaceChildren(el("b","",w[0]),el("div","note",kind+(n.a?", "+asc:"")),...w.slice(1).map(s=>el("div","mods",s)));
 if(ed.pts&&!plan&&!t&&Array.isArray((L.choices.points||{})[n.id]))b.append(el("div","mods","Pick one: "+picks(n.id).map(o=>o[1]).join(", ")));
 b.append(el("div",tone,state));if(more)b.append(el("div","note",more));
 if(way.size&&!plan)b.append(gain(n.id,!!t));b.hidden=false;place(px,py);draw()}
function place(px,py){const b=$("mapTip"),W=cv.clientWidth,H=cv.clientHeight,w=b.offsetWidth,h=b.offsetHeight;tipAt=[px,py];
 b.style.left=Math.max(6,px+20+w<W?px+20:px-20-w)+"px";b.style.top=Math.max(6,py+20+h<H?py+20:py-20-h>6?py-20-h:H-h-6)+"px"}
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
const fingers=new Map();let gap=0,from=null,slid=false,tapped=null;
cv.onpointerdown=e=>{flight++;cv.focus({preventScroll:true});cv.setPointerCapture(e.pointerId);fingers.set(e.pointerId,at(e));gap=0;from=at(e);slid=fingers.size>1;$("mapPick").hidden=true;wake()};
cv.onpointermove=e=>{const p=at(e),old=fingers.get(e.pointerId);if(!old){tell(pick(...p),...p);return}if(!slid&&Math.hypot(p[0]-from[0],p[1]-from[1])<6)return;if(!slid){slid=true;cv.classList.add("drag");tell(null)}fingers.set(e.pointerId,p);
 if(fingers.size===1){view.x-=(p[0]-old[0])/view.z;view.y-=(p[1]-old[1])/view.z;draw()}else{const[a,b]=[...fingers.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(gap)zoom(d/gap,(a[0]+b[0])/2,(a[1]+b[1])/2);gap=d}};
cv.onpointerup=cv.onpointercancel=e=>{fingers.delete(e.pointerId);gap=0;if(!fingers.size)cv.classList.remove("drag");const p=at(e);if(e.type!=="pointerup")return;const n=pick(...p);
 // A finger has no hover: the first tap reads the point, the second one takes it
 if(!slid&&e.button===0&&n&&(e.pointerType!=="touch"||tapped===n))press(n,...p);tapped=n;if(!slid||e.pointerType!=="touch")tell(n,...p)};
cv.oncontextmenu=e=>{e.preventDefault();const p=at(e),n=pick(...p);if(n&&!plan&&ed.pts&&ed.pts.has(n.id))menu(n,...p)};
cv.onpointerenter=()=>wake();
cv.onpointerleave=()=>{if(!fingers.size)tell(null)};// On My build the wheel scrolls the page until the map is clicked
cv.addEventListener("wheel",e=>{if(cv.closest("#treeHere")&&document.activeElement!==cv)return;e.preventDefault();zoom(Math.exp(-e.deltaY*.0014),...at(e))},{passive:false});
cv.onkeydown=e=>{const s=70/view.z,k={ArrowLeft:[-s,0],ArrowRight:[s,0],ArrowUp:[0,-s],ArrowDown:[0,s]}[e.key];if(k){view.x+=k[0];view.y+=k[1];const c=[cv.clientWidth/2,cv.clientHeight/2];wake();tell(pick(...c),...c)}else if(e.key==="Enter"||e.key===" "){if(hover)press(hover,...tipAt)}else if(e.key==="Escape"){$("mapPick").hidden=true;tell(null)}else if(e.key==="z"&&(e.ctrlKey||e.metaKey))undo();else if(e.key==="+"||e.key==="=")zoom(1.3);else if(e.key==="-")zoom(1/1.3);else return;e.preventDefault()};
$("zin").onclick=()=>zoom(1.4);$("zout").onclick=()=>zoom(1/1.4);$("zall").onclick=all;$("zmine").onclick=()=>{const l=(!plan&&ed.pts&&ed.pts.size?[...ed.pts.keys()]:Object.keys(mine)).filter(i=>by.get(i)&&!by.get(i).a);l.length?fit(l,.3):all()};
new ResizeObserver(draw).observe(cv);
$("find").oninput=()=>{const q=$("find").value.trim().toLowerCase();found=new Set(q.length<3||!L?[]:L.nodes.filter(n=>shown(n)&&(L.text[n.id]||[]).join(" ").toLowerCase().includes(q)).map(n=>n.id));$("foundN").textContent=q.length<3?"":`${found.size} found`;if(found.size&&found.size<40)fit([...found]);else draw()};
// ---------- which tree
function options(sel,list,now,none){sel.replaceChildren(...(none?[Object.assign(el("option","",none),{value:""})]:[]),...list.map(v=>Object.assign(el("option","",v),{value:v,selected:v===now})));if(!now&&none)sel.value=""}
async function show(c,a){const my=++seq,d=await api("tree?cls="+encodeURIComponent(c)+"&asc="+encodeURIComponent(a));if(my!==seq)return;L=d;by=new Map(L.nodes.map(n=>[n.id,n]));cls=c||L.classes[0].name;asc=a;fresh();const k=L.classes.find(x=>x.name===cls)||L.classes[0];options($("tClass"),L.classes.map(x=>x.name),cls);options($("tAsc"),k.ascendancies,asc,"No ascendancy");draw()}
const mineNow=()=>forId&&own.class===cls&&own.ascendancy===asc?own.taken:{};let own={};
async function change(c,a){tell(null);choose(null);await show(c,a);mine=mineNow();const same=Object.keys(mine).length>0;say(same?"Gold points are yours. Click any point to try a change.":own.class?"This is another class or ascendancy, so this is an empty tree you can fill. Press Back to my tree for yours.":HOW);$("tBack").hidden=same||!own.class;wake()}
$("tClass").onchange=()=>change($("tClass").value,"").catch(fail);$("tAsc").onchange=()=>change(cls,$("tAsc").value).catch(fail);$("tBack").onclick=()=>change(own.class,own.ascendancy).then(()=>$("zmine").click()).catch(fail);
// ---------- the editor
var HOW="Hover over any point to see what it does. Click it to put it in, click again to take it out.";
function fresh(){const same=forId&&own.class===cls&&own.ascendancy===asc,id=same?forId:"";ed={id,key:id||cls+"|"+asc,pts:null,own:new Map(),lost:{},reach:new Map(),data:null,undo:[],jobs:[],busy:false};looks.clear();$("mapPick").hidden=true;live()}
const base=()=>ed.id?{id:ed.id}:{cls,asc},plain=l=>l.map(p=>p.join(":")).sort().join();
// Changed trees stay on this PC, the newest 12
const kept=()=>{try{return JSON.parse(lvGet("treeEdits")||"{}")}catch(e){return{}}},saved=k=>kept()[k];
function keep(){const k=kept();delete k[ed.key];if(plain(ed.data.nodes)!==plain(ed.data.own))k[ed.key]=ed.data.nodes;lvPut("treeEdits",JSON.stringify(Object.fromEntries(Object.entries(k).slice(-12))))}
function picks(id){const c=((L&&L.choices&&L.choices.points)||{})[id];return c===0?L.choices.attribute.filter(o=>!(o[3]||[]).length||o[3].some(u=>ed.pts&&ed.pts.has(String(u)))):Array.isArray(c)?c:[]}
// What a point says: the choice that was made in it, or what a jewel on the player's own tree made of it
function words(id){const p=ed.pts&&ed.pts.get(id),was=ed.own.get(id),yours=mine[id]&&mine[id].text;if(p&&p.choice&&!(yours&&was&&was.choice===p.choice)){const o=picks(id).find(x=>x[0]===p.choice);if(o)return[o[1],...o[2]]}return(!(was&&p&&was.choice!==p.choice)&&yours)||L.text[id]||["Passive point"]}
function route(id){const out=[];for(let i=String(id);i&&i!=="0"&&out.length<200;){const r=ed.reach.get(i);if(!r||ed.pts.has(i))break;out.push(i);i=String(r[0])}return out}
function adopt(d){ed.data=d;const m=l=>new Map(l.map(p=>[String(p[0]),{set:p[1],choice:p[2]}]));ed.pts=m(d.nodes);ed.own=m(d.own);ed.lost=d.lost;ed.reach=new Map(d.reach.map(r=>[String(r[0]),[r[1],r[2]]]));looks.clear();ed.jobs.forEach(j=>j.click&&guess(j.click));keep();live();if(hover)tell(hover,...tipAt);else draw()}
// Shown at once, before Path of Building answers
function guess(c){const id=String(c.id);if(c.act==="drop"){for(const i of[id,...(ed.lost[id]||[])])ed.pts.delete(String(i))}else if(c.act==="choose"){if(ed.pts.has(id))ed.pts.get(id).choice=c.choice}else for(const i of route(id))ed.pts.set(i,{set:c.set,choice:((L.choices.points||{})[i]===0||i===id)&&c.choice||0})}
async function work(){if(ed.busy)return;const e=ed;e.busy=true;live();try{while(e===ed&&(e.jobs.length||!e.data)){const first=!e.data,job=first?{nodes:saved(e.key)}:e.jobs[0],body={...base(),nodes:job.nodes||(first?null:e.data.nodes)};if(job.click)body.click=job.click;const before=e.data&&e.data.nodes;let d;
   try{d=await api("tree-edit",body)}catch(x){if(e!==ed)return;if(first&&body.nodes){const k=kept();delete k[e.key];lvPut("treeEdits",JSON.stringify(k));continue}if(first){e.failed=true}e.jobs=[];if(e.data)adopt(e.data);fail(x);break}
   if(e!==ed)return;if(!first){e.jobs.shift();if(!job.back&&plain(before)!==plain(d.nodes)){e.undo.push(before);if(e.undo.length>100)e.undo.shift()}}
   adopt(d);if(d.refused)say("Path of Building does not allow that point here.");else if(job.nodes&&!first)say(job.back?"Went back one step.":"Back to where you started.");else if(job.click&&job.click.act!=="choose"){const n=d.nodes.length-before.length;if(n)say(n>0?`Put in ${n} point${n>1?"s":""}.`:`Took out ${-n} point${n<-1?"s":""}.`)}}}finally{e.busy=false;if(e===ed)live()}}
function wake(){if(L&&!ed.data&&!ed.busy&&!ed.failed)work()}
function push(job){if(!ed.data){ed.failed=false;work();say("Getting Path of Building ready. Try again in a few seconds.");return}ed.jobs.push(job);if(job.click)guess(job.click);draw();work()}
function press(n,x,y){if(n.k==="begin")return;if(plan){auto=false;choose(null)}auto=false;wanted="";if(!ed.data)return push({});
 if(ed.pts.has(n.id))return push({click:{act:"drop",id:+n.id}});if(!route(n.id).length){say("Your tree can't reach this point.");return}
 if(Array.isArray((L.choices.points||{})[n.id]))return menu(n,x,y);push({click:{act:"add",id:+n.id,set:wset,choice:attr}})}
// The box to pick what a point gives
function menu(n,x,y){const o=picks(n.id),b=$("mapPick"),p=ed.pts.get(n.id);if(!o.length)return;tell(null);b.replaceChildren(el("b","","What should this point give?"),...o.map(q=>{const c=el("button","small");c.append(el("span","",q[1]),el("span","s",(q[2]||[]).join(", ")));c.setAttribute("aria-pressed",!!p&&p.choice===q[0]);c.onclick=()=>{b.hidden=true;cv.focus({preventScroll:true});push({click:p?{act:"choose",id:+n.id,choice:q[0]}:{act:"add",id:+n.id,set:wset,choice:q[0]}})};return c}));
 b.hidden=false;b.style.left=Math.max(6,Math.min(cv.clientWidth-b.offsetWidth-6,x))+"px";b.style.top=Math.max(6,Math.min(cv.clientHeight-b.offsetHeight-6,y))+"px";b.querySelector("button").focus({preventScroll:true})}
$("mapPick").onkeydown=e=>{if(e.key==="Escape"){$("mapPick").hidden=true;cv.focus({preventScroll:true})}};
// What the point under the mouse would do, worked out by Path of Building
function gain(id,has){const box=el("div","gain note","Working out what it does..."),key=[id,wset,attr].join(),fill=d=>{const x=[];if(ed.id&&(d.dps.was||d.dps.now))x.push(pct(d.dps.pct,"DPS")," ");x.push(pct(d.ehp.pct,"EHP"));box.className="gain";box.replaceChildren(el("div","note",has?"If you take it out:":way.size>1?"With the points on the way:":"If you put it in:"),...x);
  const m=d.main.filter(r=>Math.abs(r.now-r.was)>=.1).slice(0,5);if(m.length)box.append(el("div","note",m.map(r=>`${r.name} ${sign(r.now-r.was)}${r.unit}`).join(", ")))};
 if(looks.has(key)){fill(looks.get(key));return box}
 lookT=setTimeout(async function go(){if(!box.isConnected||!ed.data)return;if(ed.busy||looking){lookT=setTimeout(go,120);return}looking=true;const e=ed,was=plain(e.data.nodes);
  try{const d=await api("tree-edit",{...base(),nodes:e.data.nodes,look:{act:"add",id:+id,set:wset,choice:attr}});if(e===ed&&was===plain(e.data.nodes)){looks.set(key,d);if(d.gone&&d.gone.length!==(e.lost[id]||[]).length){e.lost[id]=d.gone;if(box.isConnected&&hover){tell(hover,...tipAt);return}}if(box.isConnected){fill(d);place(...tipAt)}}}catch(x){box.textContent="Path of Building could not work this one out."}finally{looking=false}},220);return box}
const sign=x=>(x>0?"+":"")+(+x.toFixed(1)).toLocaleString("en-US");
function undo(){if(ed.undo.length&&!ed.jobs.length)push({nodes:ed.undo.pop(),back:true})}
// The numbers on the side
function live(){const b=$("live"),d=ed.data;$("tUndo").disabled=!ed.undo.length;$("tReset").disabled=!d||plain(d.nodes)===plain(d.own);if(!d){b.replaceChildren(el("h3","","Tree calculator"),el("p","note",ed.busy?"Getting Path of Building ready...":ed.failed?"Path of Building could not open this tree.":"Click a point to start."));return}
 const c=d.count,changed=ed.id&&plain(d.nodes)!==plain(d.own),t=el("table","live"),row=(name,was,now,unit,good)=>{const r=el("tr"),v=x=>(+x).toLocaleString("en-US")+(unit||""),x=now-was;r.append(el("td","",name),el("td","num",v(now)),el("td","num "+(!changed||!x?"":good?"up":"down"),changed&&x?sign(x)+(unit||""):""));t.append(r)};
 const over=(n,most)=>n>most?"down":"",cnt=el("p","");cnt.append(el("b",over(c.used,c.most),`${c.used} of ${c.most} points`),", ascendancy ",el("b",over(c.ascendancy,c.ascendancy_most),`${c.ascendancy} of ${c.ascendancy_most}`));if(c.set1||c.set2)cnt.append(", ",el("span",over(Math.max(c.set1,c.set2),c.set_most),`weapon sets ${c.set1} and ${c.set2} of ${c.set_most}`));
 const nodes=[el("h3","","Tree calculator"),cnt];if(c.used>c.most||c.ascendancy>c.ascendancy_most||Math.max(c.set1,c.set2)>c.set_most)nodes.push(el("p","down","That is too many points. The game will not let you take them all."));
 if(changed){const p=el("p","big");if(d.dps.was||d.dps.now)p.append(pct(d.dps.pct,"DPS")," ");p.append(pct(d.ehp.pct,"EHP"));nodes.push(p)}
 if(ed.id&&(d.dps.was||d.dps.now))row("DPS",d.dps.was,d.dps.now,"",d.dps.now>d.dps.was);row("EHP",d.ehp.was,d.ehp.now,"",d.ehp.now>d.ehp.was);d.main.forEach(r=>row(r.name,r.was,r.now,r.unit,r.now>r.was));nodes.push(t);
 if(!ed.id)nodes.push(el("p","note",`Level ${c.level}, no gear and no skills, so there is no DPS here. Paste your build code above the tree to see DPS with every click.`));
 else if(!(d.dps.was||d.dps.now))nodes.push(el("p","note","Path of Building sees no damage from this build's main skill, so there is no DPS here."));
 if(changed&&d.others.length){const more=el("details"),u=el("table","live");more.open=moreOpen;more.ontoggle=()=>moreOpen=more.open;more.append(el("summary","",`${d.others.length} more numbers changed`));for(const o of d.others){const r=el("tr"),f=x=>(+x.toFixed(2)).toLocaleString("en-US")+o.unit;r.append(el("td","",o.name),el("td","num",f(o.was)),el("td","num "+(o.good?"up":"down"),f(o.now)));u.append(r)}more.append(u);nodes.push(more)}
 const copy=el("button","small","Copy Path of Building code");copy.onclick=()=>run(copy,"Copying...",async()=>{const x=await api("tree-edit",{...base(),nodes:ed.data.nodes,code:true});await navigator.clipboard.writeText(x.code);say("Copied. In Path of Building: Import/Export Build, then paste it.")});nodes.push(copy);
 if(changed)nodes.push(el("p","note","Compared with your own tree. The plans below are for your own tree, not this one."));b.replaceChildren(...nodes)}
$("tUndo").onclick=undo;$("tReset").onclick=()=>{if(plan)choose(null);push({nodes:ed.data.own})};
const toggle=(q,f)=>document.querySelectorAll(q).forEach(b=>b.onclick=()=>{document.querySelectorAll(q).forEach(x=>x.setAttribute("aria-pressed",x===b));f(+b.value)});
toggle("#tSet button",v=>wset=v);toggle("#tAttr button",v=>attr=v);
// ---------- plans on the side
const WANT=[["no_loss","More DPS, same EHP or better"],["dps","Most DPS"],["ehp","Most EHP"]];
function choose(p,still){plan=p;focus=held="";pulse=0;document.querySelectorAll(".plan").forEach(b=>b.setAttribute("aria-expanded",!!p&&b.dataset.k===p.key));document.querySelectorAll(".steps").forEach(s=>s.hidden=!p||s.dataset.k!==p.key);if(p&&!still)fit([...p.addSet,...p.dropSet,...(p.look||[])]);else draw()}
function step(x,how){const b=el("button","step "+(how==="add"?"plus":"minus"));b.append(el("span","sign",how==="add"?"+":"−"),el("span","",x.name+(x.weapon_set?` (weapon set ${x.weapon_set})`:"")),el("span","s",(x.stats||[]).join(", ")));b.onmouseenter=b.onfocus=()=>{focus=x.id;draw()};b.onmouseleave=b.onblur=()=>{focus="";draw()};b.onclick=()=>{const n=by.get(x.id);if(n)go(n.x,n.y,Math.max(view.z,.2));held=x.id;pulse=performance.now();b.parentNode.querySelectorAll(".step").forEach(q=>q.setAttribute("aria-pressed",q===b));draw()};return b}
// One line on the side: what it gives, and when it is open the points to take out and put in
function line(key,word){const b=el("button","plan"),s=el("div","steps"),g=el("span","g","Working...");b.dataset.k=s.dataset.k=key;s.hidden=true;b.disabled=true;b.setAttribute("aria-expanded",false);b.append(el("span","t",word),g);
 return{nodes:[b,s],b,say:t=>{g.textContent=t},set(d,note){const open=plan&&plan.key===key;g.replaceChildren(pct(d.dps_pct,"DPS"),pct(d.ehp_pct,"EHP"));b.disabled=false;b.dataset.sig=[...d.remove,"/",...d.add].map(x=>x.id||x).join();s.replaceChildren();if(note)s.append(el("p","note",note));
  const worse=(d.changes||[]).filter(x=>x.better===false).slice(0,6);if(worse.length)s.append(el("p","down note","Gets worse: "+worse.map(x=>`${x.label} ${+x.before.toFixed(1)}${x.percent?"%":""} to ${+x.after.toFixed(1)}${x.percent?"%":""}`).join(", ")+"."));if((d.loses||[]).length)s.append(el("p","down note","You lose: "+d.loses.join(", ")+"."));
  s.append(el("p","note","The score only counts your own DPS and EHP. Read each point before you take it out: things like minion life or movement speed are not in it."),el("h4","down",`Take out ${d.remove.length}, in this order`),...d.remove.map(x=>step(x,"drop")),el("h4","up",`Put in ${d.add.length}, in this order`),...d.add.map(x=>step(x,"add")));
  if((d.sets_not_checked||[]).length)s.append(el("p","note",`Path of Building could not work out weapon set ${d.sets_not_checked.join(" and ")}, so check that set yourself.`));
  const p={key,words:new Map([...d.add,...d.remove].map(x=>[x.id,[x.name,...(x.stats||[])]])),addSet:new Set(d.add.map(x=>x.id)),dropSet:new Set(d.remove.map(x=>x.id))};
  b.onclick=async()=>{auto=false;if(plan&&plan.key===key)return choose(null);if(cls!==own.class||asc!==own.ascendancy)await change(own.class,own.ascendancy);choose(p)};if(open)choose(p,true);return p}}}
const moved=d=>!!d&&d.ok&&d.add.length>0&&d.remove.length>0;
// The app finds the number of points itself: a small change first, then up to 15 points at once
function row(goal,word,gen){const r=line("respec,"+goal,word),worth=d=>!moved(d)?0:goal==="ehp"?d.ehp_pct:goal==="dps"?d.dps_pct:d.dps_pct+d.ehp_pct,ask=points=>api("tree-plan",{id:forId,mode:"respec",goal,points});
 const ready=p=>{if(wanted===goal){wanted="";auto=false;if(!plan||plan.key!==p.key)r.b.click()}else if(auto&&!plan&&!wanted&&cls===own.class&&asc===own.ascendancy)choose(p,true)};
 (async()=>{try{const few=await ask(5);if(gen!==planGen)return;if(moved(few))ready(r.set(few,"Still trying bigger changes..."));else r.say("Trying bigger changes...");
  let many=null;try{many=await ask(15)}catch(e){}if(gen!==planGen)return;const best=worth(many)>worth(few)+1?many:few;
  if(!moved(best)){r.say(few.ok?"Already good":"Can't be tested");r.b.title=few.message||"";if(wanted===goal)wanted="";return}
  const n=best.remove.length;ready(r.set(best,best===many&&moved(few)?`Moves ${n} points. Moving only ${few.remove.length} already gives ${few.dps_pct>0?"+":""}${few.dps_pct}% DPS and ${few.ehp_pct>0?"+":""}${few.ehp_pct}% EHP.`:`Moves ${n} point${n>1?"s":""}. I tried up to 15 and found nothing clearly better.`));
  const twin=[...document.querySelectorAll(".plan")].filter(q=>q.dataset.sig===r.b.dataset.sig&&!q.hidden);if(twin.length>1&&!(plan&&plan.key===r.b.dataset.k))r.b.hidden=true
 }catch(e){if(gen===planGen){r.say("Did not work");fail(e)}}})();return r.nodes}
let planGen=0;
function ask(){const gen=++planGen;auto=true;choose(null);$("ttOut").replaceChildren();$("plans").replaceChildren(el("h3","","Move your points"),el("p","note","Only points you already have, no new levels. I work out how many to move. Click a line to see it glow: red is take out, green is put in. Taking points out costs gold in the game."),...WANT.flatMap(w=>row(w[0],w[1],gen)))}
// A top player's tree: every big point they have and this player doesn't, each tested on this build
$("ttGo").onclick=()=>run($("ttGo"),"Testing their points...",async()=>{if(!forId)throw Error("Check your build first.");const mineId=forId,out=$("ttOut");out.replaceChildren();const d=await api("tree-learn",{id:forId,other:$("ttCode").value.trim()});if(mineId!==forId)return;
 const read=i=>{i=String(i);const w=(mine[i]&&mine[i].text)||(L.text[i]||["Passive point"]);return{id:i,name:w[0],stats:w.slice(1)}};
 const n0=x=>Number(x).toLocaleString("en-US"),more=d.whole?d.whole.add.length-d.whole.remove.length:0,up=x=>`${x>0?"+":""}${x}%`,gap=d.them_dps-d.you_dps,put=(t,c)=>out.append(el("p",c||"",t));
 put(`They are level ${d.level} with ${n0(d.them_dps)} DPS and ${n0(d.them_ehp)} EHP. You are level ${d.your_level} with ${n0(d.you_dps)} DPS and ${n0(d.you_ehp)} EHP. You share ${d.both} points.`);
 if(d.their_skill!==d.your_skill)put(`Their main skill is ${d.their_skill} and yours is ${d.your_skill}, so their points may not suit you.`,"down");
 if(d.whole){out.append(el("h3","","Is it their tree or their gear?"));const w=d.whole;
  put(gap<=0?"Your DPS is already higher than theirs. ":w.dps>=5?`Their tree helps: with your own gear it gives you ${up(w.dps)} DPS.`:`It is not their tree. With your own gear it gives you ${up(w.dps)} DPS, so their lead is gear and gems.`);
  put(`If they used your tree, they would do ${n0(d.them_with_your_tree)} DPS.`,"note");
  if(w.homeless)put(`${w.homeless} of your jewels had no socket in their tree.`,"note");
  if(!d.same_ascendancy)put(`They are ${d.their_ascendancy}. Their whole tree includes that ascendancy.`,"down");
  if(more>0)put(`Their tree uses ${more} more point${more>1?"s":""} than you have, so you can't copy all of it now. The single changes below only use points you have.`,"down");
  if(w.add.length||w.remove.length){const r=line("learn,whole","Their whole tree, your gear");r.set({dps_pct:w.dps,ehp_pct:w.ehp,loses:w.loses,add:w.add.map(read),remove:w.remove.map(read)});out.append(...r.nodes)}
  if(w.with_items){const c=el("div","card"),g=el("p","");c.append(el("b","","Their whole tree with "+(w.items.length>1?"these two items":"this item")));for(const i of w.items){const p=el("p","");p.append(el("b","up","Put in: "),`${i.title} (${i.slot})`);if(i.price)p.append(" ",el("span","cost",i.price));p.append(el("br"),el("b","down","Take out: "),i.out);c.append(p)}g.append(pct(w.with_items.dps,"DPS")," ",pct(w.with_items.ehp,"EHP"));c.append(g);if(w.with_items.loses.length)c.append(el("p","down note","You lose: "+w.with_items.loses.join(", ")+"."));if(w.items.some(i=>!i.price))c.append(el("p","note","Rare items are one of a kind. Look for one like it."));out.append(c)}}
 out.append(el("h3","",d.rows.length?"Single changes worth copying":"No single change worth copying"),el("p","note",d.rows.length?"Each one was tested alone on your build. Pick one, change it, then update your build and check again.":d.tested?`I tested ${d.tested} of their big points on your build, one by one. None gives you more.`:"They have no big points that you don't."));
 out.append(...d.rows.flatMap((x,i)=>{const r=line("learn,"+i,x.title);r.set({dps_pct:x.dps,ehp_pct:x.ehp,loses:x.loses,add:x.add.map(read),remove:x.remove.map(read)});return r.nodes}))});
// Another player's tree over yours, or one of their changes: green to add, red to take off, gold stays
async function lay(p){if(cls!==own.class||asc!==own.ascendancy)await change(own.class,own.ascendancy);const w=new Map(Object.entries(p.words||{}));choose({key:"theirs",words:w,addSet:new Set((p.add||[]).map(String)),dropSet:new Set((p.drop||[]).map(String))});say(p.both?`Gold: you both have it (${p.keep.length}). Green: only they have it (${p.add.length}). Red: only you have it (${p.drop.length}).`:"Green: add these. Red: take these off. Gold: keep.")}
// The points that belong to a full set of gear: they were tested with that gear on, so they get their own line
window.showSpot=(spot,name)=>{auto=false;spot=String(spot);choose({key:"spot",words:new Map([[spot,[name+" goes in this socket"]]]),addSet:new Set(),dropSet:new Set(),look:[spot]})};
window.showSet=(t,title)=>{document.querySelectorAll('#plans [data-k="set"]').forEach(x=>x.remove());if(plan&&plan.key==="set")choose(null);wanted="";const r=line("set",title);r.set({dps_pct:t.dps,ehp_pct:t.ehp,add:t.add,remove:t.remove},"Only for that set of gear: tested with it on. Put the gear on first.");$("plans").prepend(...r.nodes);r.b.click()};
window.showPlan=goal=>{const b=[...document.querySelectorAll(".plan")].find(x=>x.dataset.k.split(",")[1]===goal);if(b&&!b.disabled&&!b.hidden){if(b.getAttribute("aria-expanded")!=="true")b.click()}else wanted=goal};
let opening=null;
window.openTree=(build,other)=>{const before=opening,p=(async()=>{await before;await openNow(build,other)})();opening=p;return p};
const openNow=async(build,other)=>{try{if(build===forId&&L){if(other&&build)await lay(other);else draw();return}
 if(!build){forId="";own={};mine={};planGen++;$("plans").replaceChildren(el("p","note","Paste your code in the box at the top of the Passive tree page, or check your build on My build. Then your points light up here, with plans for what to add and what to take off, and every click shows your real DPS."));say(HOW);$("tBack").hidden=true;await show(cls,asc);all();wake();return}
 say("Reading your points...");forId=build;plan=null;own=await api("tree-mine",{id:build});if(own.ascendancy==="None")own.ascendancy="";await show(own.class,own.ascendancy);mine=own.taken;fresh();$("tBack").hidden=true;say(`${Object.values(mine).filter(t=>!t.free).length} points lit up. Gold is yours. Click any point to try a change.`);$("zmine").click();ask();if(saved(ed.key))auto=false;if(!cv.closest("#treeHere")||saved(ed.key))wake();if(other)await lay(other)}catch(e){forId="";say("");fail(e);return false}};
})();
