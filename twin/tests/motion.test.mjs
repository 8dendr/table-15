import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { replay, sweep, angles, deg } from '../web/motion.js'

const read = name => JSON.parse(readFileSync(new URL('../fixtures/' + name + '.json', import.meta.url)))
const limits = read('table15').limits_rad
const samples = read('pick-place')
const frames = samples.map(s => angles(s,limits))
const ref = frames.at(-1)
const near = (a,b) => assert.ok(Math.abs(a-b) < 1e-10, a+' vs '+b)

test('Each pose is reproduced in order, without nominal URDF clipping', () => {
  frames.forEach((q,i) => {
    const pose = replay(frames,i/(frames.length-1))
    assert.equal(pose.index,i)
    pose.q.forEach((v,j) => near(v,q[j]))
  })
  near(frames[0][1]*deg,-105.8)
  near(angles({q:ref.slice(0,5),opening:1},limits)[5],limits[5][1])
})
test('All six independent sweeps hit both endpoints and restore the initial pose', () => {
  const extrema=limits.map(()=>[Infinity,-Infinity])
  for(let n=0;n<=6000;n++){
    const {q,index}=sweep(ref,limits,n/6000)
    for(let j=0;j<6;j++){
      if(j!==index) near(q[j],ref[j])
      extrema[j][0]=Math.min(extrema[j][0],q[j])
      extrema[j][1]=Math.max(extrema[j][1],q[j])
    }
  }
  extrema.forEach((pair,i)=>pair.forEach((v,j)=>near(v,limits[i][j])))
  sweep(ref,limits,1).q.forEach((v,i)=>near(v,ref[i]))
})
test('The observed gripper check changes only the jaw in its opening steps', () => {
  const points = read('gripper-check').map(sample=>angles(sample,limits))
  assert.equal(points.length,4)
  for(const k of [0,2]){
    assert.deepEqual(points[k].slice(0,5),points[k+1].slice(0,5))
    assert.ok(points[k+1][5] > points[k][5])
  }
  near(points[1][5],points[2][5])
  near(Math.round((points[2][4]-points[1][4])*deg*10)/10,-20.6)
})
