import * as T from 'three'
import {OrbitControls} from './vendor/OrbitControls.js'
import {STLLoader} from './vendor/STLLoader.js'

const vec = x => new T.Vector3(...x)
function place(object, pose) {
  object.position.fromArray(pose.xyz || [0, 0, 0])
  object.rotation.set(...(pose.rpy || [0, 0, 0]), 'ZYX')
}
const materials = {
  body: new T.MeshStandardMaterial({color:0xf98028, roughness:.53, metalness:.10}),
  motor: new T.MeshStandardMaterial({color:0x293037, roughness:.56, metalness:.2}),
  jaw: new T.MeshStandardMaterial({color:0xf2f0df, roughness:.75}),
  sensor: new T.MeshStandardMaterial({color:0x263535, roughness:.55, metalness:.25}),
}
function finish(name) {
  if (!name || name.includes('camera_mount')) return materials.sensor
  if (name.includes('finger')) return materials.jaw
  if (/sts3215|waveshare/.test(name)) return materials.motor
  return materials.body
}
export async function createView(el, rig) {
  T.Object3D.DEFAULT_UP.set(0,0,1)
  const renderer = new T.WebGLRenderer({antialias:true, alpha:true})
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFShadowMap
  el.prepend(renderer.domElement)
  const scene = new T.Scene()
  const camera = new T.PerspectiveCamera(34,1,.005,8)
  const controls = new OrbitControls(camera,renderer.domElement)
  controls.enableDamping = true
  controls.minDistance = .16
  controls.maxDistance = 2.5
  const focus = new T.Vector3(.119,-.051,.15)
  function home() {
    controls.target.copy(focus)
    camera.position.copy(focus).add(new T.Vector3(-.27,.75,.29))
    controls.update()
  }
  home()
  const hemi = new T.HemisphereLight(0xffffff,0xd3dcf1,1.65)
  scene.add(hemi)
  const key = new T.DirectionalLight(0xfff9ef,2.25)
  key.position.set(.55,.28,1.20)
  key.target.position.copy(focus)
  key.castShadow = true
  Object.assign(key.shadow.camera, {left:-.52,right:.52,bottom:-.52,top:.52,near:.02,far:3})
  key.shadow.mapSize.set(2048,2048)
  key.shadow.bias = -.00018
  key.shadow.normalBias = .0003
  scene.add(key,key.target)
  const rim = new T.DirectionalLight(0xdceaff,1.4)
  rim.position.set(-1,-1,.4)
  scene.add(rim)
  const floor = new T.Mesh(new T.PlaneGeometry(4,4),new T.ShadowMaterial({opacity:.17,color:0x203044}))
  floor.receiveShadow = true
  scene.add(floor)
  const grid = new T.GridHelper(2.4,48,0xa4b1b4,0xb7c4c7)
  grid.rotation.x = Math.PI/2
  grid.material.transparent=true
  grid.material.opacity=.52
  grid.position.z=-.0002
  scene.add(grid)
  const links = {}, pivots = [], axes = []
  const loader = new STLLoader()
  const cache = new Map()
  const pending = []
  for (const [name, items] of Object.entries(rig.links)) {
    const group = links[name] = new T.Group()
    for (const item of items) {
      if (item.mesh && !cache.has(item.mesh)) cache.set(item.mesh, loader.loadAsync('/model/'+item.mesh))
      pending.push((async () => {
        const geo = item.mesh ? await cache.get(item.mesh) : new T.BoxGeometry(...item.box)
        const obj = new T.Mesh(geo,finish(item.mesh))
        obj.castShadow=obj.receiveShadow=true
        place(obj,item)
        group.add(obj)
      })())
    }
  }
  for (const joint of rig.joints) {
    const origin = new T.Group()
    place(origin,joint)
    links[joint.parent].add(origin)
    origin.add(links[joint.child])
    if (joint.index != null) {
      pivots[joint.index] = links[joint.child]
      axes[joint.index] = vec(joint.axis).normalize()
    }
  }
  scene.add(links.base_link)
  const tool = links.gripper_frame_link
  const tcp = new T.AxesHelper(.036)
  tool.add(tcp)
  const pin = new T.Mesh(new T.SphereGeometry(.003,12,12),new T.MeshBasicMaterial({color:0x00a190}))
  tool.add(pin)
  await Promise.all(pending)
  function set(q) {
    pivots.forEach((p,i) => p.quaternion.setFromAxisAngle(axes[i],q[i]))
    return tool.getWorldPosition(new T.Vector3()).multiplyScalar(1000).toArray()
  }
  // Include the entire single-joint orbit when previewing the configured limits.
  function wide(enabled) {
    if (!enabled) return home()
    controls.target.set(.07,-.03,.12)
    camera.position.set(-.36,1.27,.53)
    controls.update()
  }
  const resize = () => {
    const w = el.clientWidth, h = el.clientHeight
    if (!w || !h) return
    camera.aspect=w/h
    camera.updateProjectionMatrix()
    renderer.setSize(w,h,false)
    dirty=true
  }
  let dirty = true
  controls.addEventListener('change',()=>{dirty=true})
  new ResizeObserver(resize).observe(el)
  resize()
  return {
    home, wide, set, scene, tool, controls, camera, robot:links.base_link,
    grid(){grid.visible=!grid.visible;dirty=true;return grid.visible},
    axes(){tcp.visible=pin.visible=!tcp.visible;dirty=true;return tcp.visible},
    draw(changed) {
      controls.update()
      if (dirty || changed) renderer.render(scene,camera)
      dirty=false
    }
  }
}
