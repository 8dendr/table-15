import * as T from 'three'
import {angles} from './motion.js'

const $=id=>document.getElementById(id)
const palette={red:'#ef5361',yellow:'#f5c547',blue:'#3ba6ef',violet:'#aa85ff',review:'#a3aeb4'}
const barrel={red:0xc6243c,yellow:0xffc119,blue:0x038bc4,violet:0x6f52c8,review:0x868f96}
const title=s=>s[0].toUpperCase()+s.slice(1)
function material(color,alpha=1){
  return new T.MeshStandardMaterial({color,roughness:.52,transparent:alpha<1,opacity:alpha,depthWrite:alpha===1})
}
function add(parent,geo,mat,x=0,y=0,z=0){
  const m=new T.Mesh(geo,mat)
  m.position.set(x,y,z)
  m.castShadow=!mat.transparent
  m.receiveShadow=true
  parent.add(m)
  return m
}
function box(parent,xyz,dims,col,a=1){
  return add(parent,new T.BoxGeometry(...dims),material(col,a),...xyz)
}
function tube(parent,xyz,r,h,color,a=1){
  const m=add(parent,new T.CylinderGeometry(r,r,h,36),material(color,a),...xyz)
  m.rotation.x=Math.PI/2
  return m
}
function line(parent,points,color,dash=false){
  const geom=new T.BufferGeometry().setFromPoints(points.map(p=>new T.Vector3(...p)))
  const mat=dash?new T.LineDashedMaterial({color,dashSize:6,gapSize:4}):new T.LineBasicMaterial({color})
  const mesh=new T.Line(geom,mat)
  mesh.computeLineDistances()
  parent.add(mesh)
  return mesh
}
function pen(item){
  const group=new T.Group()
  const color=barrel[item.color], d=item.width, len=item.length
  function segment(x,width,r,col){
    const m=add(group,new T.CylinderGeometry(r,r,width,18),material(col),x)
    m.rotation.z=Math.PI/2
  }
  if(item.id==='04'){
    box(group,[0,0,0],[len,d,d*.86],color)
    box(group,[-len/2+15,0,0],[31,d+1,d*.9],0x1d2026)
  }else{
    segment(0,len,d/2,color)
    if(item.id==='01'&&!item.plain){
      segment(len/2-35,34,d*.54,0x25242c)
      segment(-len/2+7,14,d*.52,0xb8c5cc)
    }else if(['02','08','12'].includes(item.id)){
      for(const sign of [-1,1])segment(sign*(len/2-10),20,d*.53,0xf8f6ec)
    }else if(item.id==='03'||item.id==='06'){
      const tip=add(group,new T.ConeGeometry(d/2,13,20),material(0xd6ab72),len/2+4)
      tip.rotation.z=-Math.PI/2
    }else{
      segment(-len/2+8,15,d*.535,0xe2e5e0)
      box(group,[-len/2+22,0,d*.54],[37,2.6,2],color)
    }
  }
  return group
}
function fixtures(root){
  const tape=add(root,new T.TorusGeometry(36,7,12,56),material(0xe6ad3f,.68),289,-182,8)
  tape.scale.z=1.28
  tube(root,[343,-51,92],43,184,0x455f62,.18)
  tube(root,[343,-51,192],25,20,0x3f5158,.38)
  box(root,[130,-196,7],[85,21,14],0x8b9ea5,.33)
  box(root,[244,311,3],[298,175,6],0x53616b,.18)
  const curve=new T.CatmullRomCurve3([[410,203,5],[366,131,5],[365,10,4],[384,-86,6],[355,-152,6]].map(a=>new T.Vector3(...a)))
  add(root,new T.TubeGeometry(curve,50,2,8,false),material(0x334047,.47))
}
export function createSorting(view,limits,invalidate){
  const root=new T.Group(),held=new T.Group(),pathGroup=new T.Group()
  root.scale.setScalar(.001)
  held.scale.setScalar(.001)
  view.scene.add(root)
  view.tool.add(held)
  root.add(pathGroup)
  const props=new T.Group(); root.add(props); fixtures(props)
  let grasped=false, survey,mode='live',selected='01',stale=true,showItems=true,released=false
  const entries=new Map(), buttons=new Map()
  const dot=add(root,new T.SphereGeometry(4,16,12),material(0x00887d))
  const spot=add(root,new T.TorusGeometry(10,1.2,10,44),material(0x00887d))
  const relevant=()=>['live','projected','goals'].includes(mode)
  const projection=()=>mode==='projected'
  function home(){
    const v=view.camera, c=view.controls
    if(mode==='goals'){
      c.target.set(.163,-.006,0)
      v.position.set(.163,.0002,.845)
      if(survey?.sceneType==='row'){c.target.set(.22,-.09,0);v.position.set(.215,-.09,.72)}
    }else{
      c.target.set(.131,-.005,.127)
      v.position.copy(c.target).add(new T.Vector3(-.26,.71,.48))
    }
    if(v.aspect<1)v.position.lerp(c.target,-.15)
    c.update()
    invalidate()
  }
  function panes(){
    $('paneTabs').hidden=!relevant()
    $('itemsPane').hidden=!showItems||!relevant()
    $('jointPane').hidden=!$('itemsPane').hidden
    $('jointsTab').setAttribute('aria-pressed',!showItems)
    $('itemsTab').setAttribute('aria-pressed',showItems)
    $('viewKey').hidden=!relevant()||!survey
    $('pathText').textContent=mode==='goals'?'Selected goal':'Projected path'
  }
  $('itemsTab').onclick=()=>{showItems=true;panes()}
  $('jointsTab').onclick=()=>{showItems=false;panes()}
  function setup(data){
    props.visible=data.sceneType!=="row"
    if(data.sceneType==='row'){
      $('photoPanel').querySelector('span').textContent='Wrist · RGB'
      $('tablePhoto').alt='Recorded horizontal row, red above blue above yellow'
    }
    for(const color of (data.sceneType==='row'?['blue','yellow','red']:Object.keys(palette))){
      const group=document.createElement('div')
      group.className='itemRow'
      group.style.setProperty('--tint',palette[color])
      const name=document.createElement('label')
      name.innerHTML='<i style="background:var(--tint)"></i>'+title(color)
      group.append(name)
      const items=data.items.filter(i=>i.color===color)
      for(const item of items){
        const btn=document.createElement('button')
        btn.textContent=item.id
        btn.setAttribute('aria-label',item.id+' '+item.name+' · '+color)
        btn.onclick=()=>{selected=item.id;update()}
        group.append(btn)
        buttons.set(item.id,btn)
        const model=pen(item)
        root.add(model)
        let zone
        if(item.goal){
          zone=new T.Group()
          root.add(zone)
          const [x,y]=item.goal
          zone.position.set(x,y,.45)
          zone.rotation.z=(item.goalYaw??(color==='yellow'?(item.id==='02'?5:20):color==='red'?6:0))*Math.PI/180
          const w=item.length/2+4,h=item.width/2+3
          box(zone,[0,0,0],[2*w,2*h,.45],barrel[color],.11)
          line(zone,[[-w,h,1],[w,h,1],[w,-h,1],[-w,-h,1],[-w,h,1]],barrel[color],true)
        }
        entries.set(item.id,{model,zone})
      }
      const count=document.createElement('output')
      count.textContent=items.length
      group.append(count)
      $('inventory').append(group)
    }
    line(pathGroup,data.path,0x007369,true)
    for(const f of data.frames.slice(0,5))add(pathGroup,new T.SphereGeometry(2.8,14,10),material(0x008478),...f.xyz)
    const end=data.frames.find(f=>f.label==='Lower').xyz
    line(pathGroup,[end,[end[0],end[1],0]],0x007369,true)
  }
  function update(){
    panes()
    const goalMode=mode==='goals'
    root.visible=held.visible=relevant()&&!!survey
    view.robot.visible=!goalMode
    if(!root.visible){invalidate();return}
    pathGroup.visible=!goalMode && (projection() || !['placed','unconfirmed','stopped'].includes(survey.phase))
    $('viewKey').querySelector('.pathKey').hidden=!pathGroup.visible
    $('pathText').hidden=!pathGroup.visible
    const focus=survey.items.find(i=>i.id===selected)
    for(const i of survey.items){
      const {model,zone}=entries.get(i.id)
      const current=i.id===selected
      const atGoal=goalMode&&i.goal || projection()&&i.id==='01'&&released
      const inGrip=i.id==='01'&&!atGoal&&((projection()&&(survey.sceneType!=='row'||grasped))||['in grip','carrying','lowering'].includes(i.state))
      if(inGrip){
        held.add(model)
        model.position.set(0,survey.sceneType==='row'?0:-20,0)
        model.rotation.set(0,0,Math.PI/2)
      }else{
        root.add(model)
        model.position.fromArray(atGoal?i.goal:i.xyz)
        model.rotation.set(0,0,atGoal?zone.rotation.z:i.yaw*Math.PI/180)
      }
      const unknown=['unconfirmed','occluded','stopped'].includes(i.state)
      model.visible=mode!=='live'||!unknown
      if(zone)zone.children[0].material.opacity=current ? .34 : .11
      const btn=buttons.get(i.id)
      btn.setAttribute('aria-pressed',current)
      btn.classList.toggle('hiddenItem',unknown)
      btn.title=i.name+' · '+i.state
    }
    spot.visible=dot.visible=Boolean(focus.goal)
    if(focus.goal){
      spot.position.set(focus.goal[0],focus.goal[1],1)
      dot.position.set(focus.goal[0],focus.goal[1],12)
    }
    const placed=survey.items.filter(i=>i.state==='placed').length
    const targets=survey.items.filter(i=>i.goal).length
    $('itemCount').textContent=placed+' / '+targets+' placed'
    $('objectName').textContent=focus.id+' · '+focus.name
    $('objectState').textContent=goalMode?(focus.goal?'planned':'review'):projection()?'simulation':stale?'last seen':focus.state
    $('target').textContent=focus.goal?'Goal XYZ  '+focus.goal.map(n=>n.toFixed(0)).join('  ')+' mm':'No slot assigned · leave in place'
    $('survey').textContent='Table positions are estimated from RGB. Dashed slots show the color plan.'
    $('taskName').textContent=goalMode?'Color groups':projection()?'Red 01 · transfer':'Sort by barrel color'
    $('taskNote').textContent=goalMode?'Target layout only. Gray items stay in place.':projection()?'Simulated route from the grasp to the red lane.':stale?'Table feed unavailable · last estimate frozen':survey.note
    if(survey.sceneType==='row'){
      $('taskName').textContent=goalMode?'Blue · yellow · red':projection()?'Move red to the bottom':'Three horizontal pens'
      $('taskNote').textContent=goalMode?'Target order from top to bottom.':projection()?'Simulated insertion from the recorded wrist scan.':'Recorded positions. Live robot feedback is separate.'
      $('survey').textContent='Three pens from a saved wrist view. Dashed lines show the desired layout.'
      $('itemCount').textContent='3 pens'
    }
    $('taskNote').classList.toggle('stale',stale&&mode==='live')
    invalidate()
  }
  async function scan(){
    try{
      const res=await fetch('/api/scene.json',{signal:AbortSignal.timeout(1300)})
      const data=await res.json()
      if(data.error||!data.items||data.sceneType!=='row'&&Math.abs(Date.now()/1000-data.stamp)>1.8)throw Error()
      if(!survey)setup(data)
      if(survey && survey.frames.length!==data.frames.length){location.reload();return}
      survey=data
      stale=data.sceneType==='row'
      $('tablePhoto').src='/api/scene.jpg?t='+data.stamp
    }catch{stale=true}
    $('photoPanel').classList.toggle('stale',stale&&survey?.sceneType!=='row')
    $('senseState').classList.toggle('stale',stale&&survey?.sceneType!=='row')
    $('senseState').textContent=survey?.sceneType==='row'?'Recorded wrist':stale?'Check view':'● Tracking'
    update()
    setTimeout(scan,document.hidden?2000:620)
  }
  scan()
  return {
    select(next){
      mode=next
      released=false
      if(relevant()){showItems=true;home()}
      update()
    },
    home,
    get frames(){return survey?.frames||[]},
    get poses(){return this.frames.map(f=>angles(f,limits))},
    stage(t){
      const row=survey.sceneType==='row'
      const next=t>=(row?survey.frames.findIndex(f=>f.label==='Release'):survey.frames.length-2)/(survey.frames.length-1)
      const picked=row&&t>=survey.frames.findIndex(f=>f.label==='Grip')/(survey.frames.length-1)
      if(grasped!==picked){grasped=picked;update()}
      if(next!==released){released=next;update()}
    }
  }
}
