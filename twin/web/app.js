import { createSorting } from './sorting.js'
import { createView } from './scene.js'
import { angles, clamp, deg, replay, sweep } from './motion.js'

const $ = id => document.getElementById(id)
const names = ['Shoulder pan','Shoulder lift','Elbow flex','Wrist flex','Wrist roll','Gripper']
const tabs = ['live','replay','study']
const display = q => (q * deg).toFixed(1).replace('-','−') + '°'
const percent = x => (100*clamp(x)).toFixed(2) + '%'
const fraction = (v, [a,b]) => (v-a)/(b-a)
function status(text, flag='') {
  $('status').textContent=text
  $('status').className=flag
}
// Nominal table intersections for a one-axis sweep around the recorded Retract pose.
// Reproduce with scripts/sweep.py. These intervals cannot validate arbitrary motion.
function tableCrossing(j, q) {
  const angle = q[j]*deg
  return (j===1 && angle>=20.60) ||
    (j===2 && ((angle>=47.66 && angle<=62.09) || angle>=70.25))
}

async function main() {
  const rig = await (await fetch('/api/rig')).json()
  const limits = rig.profile.limits_rad
  const frames = rig.samples.map(sample => angles(sample, limits))
  const ref = frames.at(-1)
  const recordings = {samples:frames,check:rig.check.map(sample=>angles(sample,limits))}
  const recording = $('recording')
  recording.onchange = () => select('replay')
  const view = await createView($('view'),rig)
  $('wait').hidden=true
  let mode, playing=false, progress=0, speed=1, q=ref, changed=true, custom=null
  let sort
  if(rig.sorting){
    $('projected').hidden=$('goals').hidden=false
    $('projected').disabled=$('goals').disabled=true
    tabs.push('projected','goals')
    sort=createSorting(view,limits,()=>{changed=true})
  }
  const staticMode=()=>['live','goals'].includes(mode)
  const rows=names.map((name,i)=>{
    const row=document.createElement('div')
    row.className='joint'
    const [min,max]=limits[i]
    const samples=frames.map(q=>q[i])
    const low=Math.min(...samples),high=Math.max(...samples)
    const start=percent(fraction(low,limits[i])),end=percent(fraction(high,limits[i]))
    row.innerHTML='<div class="pair"><span class="name"><small>0'+(i+1)+'</small>'+name+
      '</span><output>—</output></div><input type="range" aria-label="'+name+'"><div class="pair bounds"><span>'+
      display(min)+'</span><span>'+display(max)+'</span></div>'
    const input=row.querySelector('input'), out=row.querySelector('output')
    Object.assign(input,{min,max,step:'any'})
    input.style.setProperty('--track','linear-gradient(to right,#445054 '+start+
      ',#8bb5b0 '+start+' '+end+',#445054 '+end+')')
    row.title='Recorded '+display(low)+' to '+display(high)+' · drag for local simulation'
    input.oninput=()=>{
      const value=Number(input.value)
      if(mode!=='study') select('study')
      play(false)
      custom=i
      q=[...ref]
      q[i]=value
      const u=fraction(value,limits[i])
      // Invert smoothstep so playback resumes at the selected angle.
      progress=(i+.22+.56*(.5-Math.sin(Math.asin(1-2*clamp(u))/3)))/6
      showPlayer(i)
      changed=true
    }
    $('joints').append(row)
    return {row,input,out}
  })
  function play(on) {
    playing=on
    $('play').textContent=playing?'Ⅱ':'▶'
    $('play').setAttribute('aria-label',playing?'Pause':'Play')
  }
  function select(next) {
    mode=next
    progress=0
    custom=null
    play(false)
    tabs.forEach(id=>$(id).setAttribute('aria-pressed',id===mode))
    $('monitor').hidden=!staticMode()
    $('view').querySelector('.info').hidden=mode==='goals'
    $('axes').disabled=mode==='goals'
    $('player').hidden=staticMode()
    recording.hidden=mode!=='replay'
    $('note').textContent=({
      live:'State only. Drag a joint to switch to a local simulation.',
      projected:'Projected joint path from the first pickup. Timing is illustrative.',
      goals:'Goal positions are layout estimates. The arm is hidden in this view.',
      replay:'Recorded joint samples with interpolated motion. Playback timing is illustrative.',
      study:'Simulation only. The shoulder and elbow sweeps intersect the table. Drag one joint at a time.'
    })[mode]
    rows.forEach(({row})=>row.classList.remove('active'))
    view.wide(mode==='study')
    sort?.select(mode)
    if(mode==='goals'){
      status('Goal layout · estimates')
      $('feed').textContent='Planned color groups'
      $('error').textContent='Layout only'
    }else if(mode==='live') {
      status('Waiting for RUA')
      $('feed').textContent='Reading arm state…'
      $('error').textContent=''
      q=ref
      latest=0
      lastStamp=''
    } else {
      updateTimeline()
      if(mode==='projected')play(true)
    }
    changed=true
  }
  function showPlayer(index) {
    const sweepMode=mode==='study'
    const projecting=mode==='projected'
    const label=projecting?sort.frames[index].label:sweepMode?names[index]:rig[recording.value][index].label
    const total=projecting?sort.frames.length:sweepMode?6:recordings[recording.value].length
    $('caption').textContent=label
    $('pos').textContent=String(index+1).padStart(2,'0')+' / '+total
    $('scrub').value=Math.round(10000*progress)
    const w=percent(progress)
    $('scrub').style.setProperty('--track','linear-gradient(to right,#ff873c '+w+',#445054 '+w+')')
    rows.forEach(({row},i)=>row.classList.toggle('active',sweepMode && index===i))
    if(projecting)status('Projected · simulation only')
    else if(!sweepMode) status('Recorded poses · interpolated')
    else if(tableCrossing(index,q)) status('Model intersects table','warn')
    else status('Local simulation · '+(custom===null?'6 axes':'manual'))
  }
  function updateTimeline() {
    custom=null
    if(mode==='projected')sort.stage(progress)
    const pose=mode==='projected'?replay(sort.poses,progress):mode==='study'?sweep(ref,limits,progress):replay(recordings[recording.value],progress)
    q=pose.q
    showPlayer(pose.index)
    changed=true
  }
  function present(mm) {
    rows.forEach(({input,out},i)=>{
      input.value=q[i]
      out.textContent=display(q[i])
      input.setAttribute('aria-valuetext',out.textContent)
    })
    $('tcp').innerHTML=mm.map((v,i)=>'<b>'+'XYZ'[i]+'</b> '+v.toFixed(1)).join('  ')
    $('opening').textContent=(fraction(q[5],limits[5])*100).toFixed(1)+'% open'
  }
  let latest=0, lastStamp=''
  async function poll() {
    if (mode==='live' && !document.hidden) {
      try {
        const sample=await (await fetch('/api/state',{signal:AbortSignal.timeout(3500)})).json()
        if (sample.error) throw Error(sample.error)
        if (mode==='live' && sample.stamp !== lastStamp) {
          lastStamp=sample.stamp
          latest=performance.now()-Math.max(0,sample.age*1000)
          const next=angles(sample,limits)
          changed ||= next.some((v,i)=>v!==q[i])
          q=next
          const actual=view.set(q)
          present(actual)
          const diff=Math.hypot(...actual.map((v,i)=>v-sample.mm[i]))
          status(sample.fault?'Check RUA interlocks':'Live · '+sample.mode,sample.fault?'warn':'good')
          $('feed').textContent='Measured pose · '+sample.mode
          $('error').textContent='Model difference  '+diff.toFixed(2)+' mm'
        }
      } catch {
        if(mode==='live') offline()
      }
    }
    setTimeout(poll,450)
  }
  function offline() {
    status('Feedback unavailable','warn')
    $('feed').textContent=lastStamp?'Frozen at last feedback':'Showing recorded pose'
    $('error').textContent='Waiting for RUA'
  }
  function togglePlay() {
    if(staticMode()) return
    if(!playing && progress>=1) progress=0
    play(!playing)
  }
  $('play').onclick=togglePlay
  $('scrub').oninput=()=>{
    play(false)
    progress=Number($('scrub').value)/10000
    updateTimeline()
  }
  $('speed').onclick=()=>{
    speed=({1:2,2:.5,.5:1})[speed]
    $('speed').textContent=speed+'×'
  }
  $('live').disabled=!rig.live
  if(!rig.live) $('live').title='Run server.py --live with an assigned RUA_ROBOT'
  tabs.forEach(id=>$(id).onclick=()=>select(id))
  $('home').onclick=()=>sort&&['live','projected','goals'].includes(mode)?sort.home():view.wide(mode==='study')
  for(const id of ['grid','axes']) $(id).onclick=()=>$(id).setAttribute('aria-pressed',view[id]())
  $('cameraNote').textContent='Single-pose fit · '+rig.median.toFixed(2)+' mm median surface error on withheld points.'
  if(rig.still) {
    $('camera').hidden=false
    $('camera').onclick=()=>{$('photo').src='/api/still.jpg'; $('modal').showModal()}
    $('close').onclick=()=>$('modal').close()
  }
  if(rig.hands) startHandPreview()
  select(rig.live?'live':'replay')
  if(rig.live) poll()
  let lastTime=performance.now()
  function render(t) {
    if(sort && $('projected').disabled && sort.frames.length>1)$('projected').disabled=$('goals').disabled=false
    if(playing) {
      const duration=mode==='projected'?11500:mode==='study'?30000:recording.value==='check'?7200:17000
      progress=clamp(progress+Math.min(t-lastTime,100)*speed/duration)
      updateTimeline()
      if(progress>=1) play(false)
    }
    if(mode==='live' && latest && t-latest>1500) offline()
    lastTime=t
    if(changed) present(view.set(q))
    view.draw(changed)
    changed=false
    requestAnimationFrame(render)
  }
  requestAnimationFrame(render)
}

// Independent display only. Landmarks never enter the playback or RUA code.
function startHandPreview() {
  const card=$('hand')
  card.hidden=false
  const ctx=$('skeleton').getContext('2d')
  const links=[[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[17,0]]
  async function refresh() {
    if (!document.hidden) {
      let frame
      try {
        frame=await (await fetch('/api/hand',{signal:AbortSignal.timeout(800)})).json()
      } catch { frame={error:'Feed offline',points:[]} }
      const points=frame.points.map(([x,y])=>[x*384,y*216])
      ctx.clearRect(0,0,384,216)
      $('tracking').textContent=frame.error || (points.length===21?'21 landmarks':'Waiting for hand')
      if(points.length===21) {
        ctx.strokeStyle='#80e9c4'
        ctx.lineWidth=3.4
        for (const path of links) {
          ctx.beginPath()
          path.forEach((i,j)=>j?ctx.lineTo(...points[i]):ctx.moveTo(...points[i]))
          ctx.stroke()
        }
        ctx.fillStyle='#ff914a'
        for(const pt of points) {
          ctx.beginPath()
          ctx.arc(...pt,4.5,0,Math.PI*2)
          ctx.fill()
        }
      }
    }
    setTimeout(refresh,80)
  }
  refresh()
}
main().catch(err=>{
  $('wait').hidden=false
  $('wait').textContent='Could not load the twin. '+err.message
  console.error(err)
})
