'use strict';
const byId=id=>document.getElementById(id);
const base=new URL('.',document.currentScript.src);
const asset=file=>new URL(file,base).href;
const video=byId('movie'), seek=byId('seek'), plot=byId('plot'), rate=byId('rate');
const labels=['Scan','Approach','Align','Descend','Grip','Lift'];
const f=t=>t.toFixed(2), two=n=>String(n).padStart(2,'0');
const first=n=>n.id===4;
let active=runs[3], idle=true, tick, knots=[], duration;
const sx=t=>6+348*Math.min(1,t/active.t);
const sy=z=>80-z*1.34;
function trace() {
  knots=active.sample.map(([t,z])=>[t,z]);
  knots.push([active.t,active.finish]);
  const d=knots.map(([t,z],i)=>(i?'L':'M')+sx(t)+','+sy(z)).join(' ');
  byId('curve').setAttribute('d',d);
  byId('wash').setAttribute('d',d+' L354,82 L'+sx(knots[0][0])+',82 Z');
  byId('minimum').textContent='Low '+active.low.toFixed(1)+' mm';
  byId('plotEnd').textContent=f(active.t)+' s';
}
function update(){
  const t=idle ? active.t : Math.min(duration,video.currentTime);
  const pos=idle?0:t;
  seek.value=pos;
  seek.style.setProperty('--done',100*pos/duration+'%');
  byId('elapsed').textContent=f(pos);
  const stage=active.times.reduce((prev,mark,i)=>mark<=t+.002?i:prev,0);
  Array.from(byId('chapters').children).forEach((el,i)=>el.classList.toggle('active',!idle&&i===stage));
  byId('frameLabel').textContent=idle?'Last frame':(t>active.t?'After lift':t>active.last?'Frame held':labels[stage]);
  let z=active.finish;
  if(t<knots[0][0])z=null;
  else for(let i=1;i<knots.length;i++){
    const [b,v]=knots[i], [a,u]=knots[i-1];
    if(t<=b){z=u+(t-a)/(b-a)*(v-u);break;}
  }
  byId('z').innerHTML=(z===null?'–':z.toFixed(1))+' <small>mm</small>';
  byId('cursor').setAttribute('d','M'+sx(t)+' 2v82');
  byId('point').style.visibility=z===null?'hidden':'visible';
  byId('point').setAttribute('cx',sx(t));
  byId('point').setAttribute('cy',sy(z||0));
  const i=t>=active.wrist[1]?1:0;
  byId('pending').hidden=t>=active.wrist[0];
  const src=asset(active.id+(i?'-hover.jpg':'-scan.jpg'));
  if(byId('wrist').src!==src)byId('wrist').src=src;
  byId('snapTime').textContent=f(active.wrist[i])+' s';
  byId('ring').style.left=active.points[i][0]/3.2+'%';
  byId('ring').style.top=active.points[i][1]/2.4+'%';
}
function refresh(){
  update();
  if(!video.paused)tick=requestAnimationFrame(refresh);
}
function setPlay(now){
  byId('bigPlay').hidden=now;
  byId('playing').setAttribute('aria-label',now?'Pause':'Play');
  byId('playing').firstChild.firstChild.setAttribute('href',now?'#pause':'#play');
  cancelAnimationFrame(tick);
  if(now)refresh();else update();
}
async function play(){
  idle=false;
  if(video.ended||video.currentTime>=duration-.016)video.currentTime=0;
  video.playbackRate=Number(rate.value);
  try{await video.play()}catch(e){if(e.name!=='AbortError')byId('fallback').hidden=false;}
}
function toggle(){ if(video.paused)play(); else video.pause(); }
function jump(s){
  idle=false;
  video.currentTime=Math.max(0,Math.min(s,duration));
  update();
}
function choose(id,scroll){
  active=runs[id-1];
  const ok=first(active);
  video.pause();
  cancelAnimationFrame(tick);
  idle=true;
  byId('fallback').hidden=true;
  byId('target').textContent=active.label;
  byId('count').textContent='Trial '+two(id)+' / 04';
  byId('status').className='status '+(ok?'good':'bad');
  byId('status').textContent=active.outcome;
  byId('duration').innerHTML=f(active.t)+'<span> s</span>';
  byId('margin').textContent=f(15-active.t)+' s under the target';
  byId('caption').textContent=active.caption;
  video.poster=asset(id+'-last.jpg');
  byId('openClip').href=video.src=asset(id+'.mp4');
  video.load();
  video.defaultPlaybackRate=video.playbackRate=Number(rate.value);
  duration=Math.max(active.t,active.last);
  byId('total').textContent=f(duration);
  seek.max=String(duration);
  byId('chapters').replaceChildren(...labels.map((name,i)=>{
    const b=document.createElement('button');
    const t=active.times[i];
    b.innerHTML='<span>'+f(t)+' s</span>'+name;
    b.setAttribute('aria-label','Jump to '+name+', '+f(t)+' seconds');
    b.onclick=()=>{jump(t);if(video.paused)play()};
    return b;
  }));
  document.querySelectorAll('button.row').forEach((row,k)=>row.setAttribute('aria-current',String(id===k+1)));
  trace();setPlay(false);
  if(scroll){byId('review').scrollIntoView({block:'start'});byId('playing').focus({preventScroll:true});}
}
for(const r of runs){
  const row=document.createElement('button');
  row.className='row';
  row.setAttribute('aria-label','Review trial '+r.id+', '+r.label+', '+f(r.t)+' seconds, '+r.outcome);
  row.innerHTML='<span>'+two(r.id)+'</span><span>'+r.label+'</span><span class="optional">'+r.offset.toFixed(1)+' mm</span><span class="optional">'+r.low.toFixed(1)+' mm</span><span>'+f(r.t)+' s</span><span class="verdict '+(first(r)?'good':'bad')+'">'+r.outcome+'</span><svg><use href="#right"/></svg>';
  row.onclick=()=>choose(r.id,true);
  byId('rows').append(row);
}
byId('prev').onclick=()=>choose(active.id===1?4:active.id-1);
byId('next').onclick=()=>choose(active.id===4?1:active.id+1);
byId('playing').onclick=toggle;
byId('picture').onclick=e=>{if(!e.target.closest('#fallback'))toggle()};
video.onplay=()=>setPlay(true);
video.onpause=()=>setPlay(false);
video.onended=()=>setPlay(false);
video.onseeked=update;
video.onerror=()=>{byId('fallback').hidden=false};
video.onloadedmetadata=()=>{video.playbackRate=Number(rate.value);update()};
seek.oninput=()=>jump(Number(seek.value));
rate.onchange=()=>{video.playbackRate=Number(rate.value)};
plot.onclick=e=>{const b=plot.getBoundingClientRect();jump(active.t*(360*(e.clientX-b.x)/b.width-6)/348)};
const screenEl=document.querySelector('.screen');
if(!screenEl.requestFullscreen&&!video.webkitEnterFullscreen)byId('expandBtn').hidden=true;
byId('expandBtn').onclick=async()=>{
  if(document.fullscreenElement)await document.exitFullscreen();
  else if(screenEl.requestFullscreen)await screenEl.requestFullscreen();
  else if(video.webkitEnterFullscreen)video.webkitEnterFullscreen();
};
document.addEventListener('keydown',e=>{
  if(e.target!==document.body||byId('lab').getBoundingClientRect().bottom<0)return;
  if(e.code==='Space'){e.preventDefault();toggle()}
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();jump(video.currentTime+(e.key==='ArrowRight'?1:-1))}
});
choose(4);
