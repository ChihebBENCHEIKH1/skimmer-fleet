// One box from the side, cut open. It shows only what the last message said: nobody sees the real one.

import { draw } from './draw.js'

const WATER = 170, FLOOR = 430, MIDDLE = 380   // 1 mm of water is half a unit
const PIECES = 24                              // in a full bag
const COLOURS = ['#d8423f', '#f0c23a', '#3f7fc4', '#e9eef0']

const level = draw('rect', { class: 'inside', x: MIDDLE - 82, width: 164 })
const line = draw('path', { class: 'level' })   // an arrow from the floor of the bin up to the water
const millimetres = draw('text', { class: 'millimetres', x: MIDDLE - 122, y: FLOOR - 90, 'text-anchor': 'end' })
const pieces = Array.from({ length: PIECES }, (_, i) => piece((i % 4) * 27 - 40 + (i * 13) % 9, 112 - Math.floor(i / 4) * 17, i))
const seen = draw('g', { class: 'seen' }, draw('g', {}, piece(150, -4, 1), draw('rect', { class: 'spotted', x: 124, y: -28, width: 52, height: 46 })))

function piece(x, y, i) {
  const [width, height] = [[34, 14], [22, 22], [28, 18], [38, 13]][i % 4]
  return draw('rect', { class: 'piece', x: x - width / 2, y: y - height / 2, width, height, rx: height / 2.4, fill: COLOURS[i % 4],
    transform: `rotate(${(i * 37) % 50 - 25} ${x} ${y})` })
}

function float(x, y, r) {
  return [draw('circle', { class: 'shell', cx: x, cy: y, r }), draw('rect', { class: 'orange', x: x - r, y: y + 6, width: 2 * r, height: 8, rx: 4 })]
}

function panel(x, y, width, tilt) {
  return [draw('rect', { class: 'shell', x: x - 20, y, width: 40, height: 18 }),
    draw('rect', { class: 'panel', x: x - width / 2, y: y - 9, width, height: 9, transform: `rotate(${tilt} ${x} ${y})` })]
}

function motor(x) {
  return [draw('rect', { class: 'dark', x: x - 3, y: WATER + 30, width: 6, height: 16 }),
    draw('rect', { class: 'dark', x: x - 16, y: WATER + 44, width: 32, height: 14, rx: 7 }),
    draw('ellipse', { class: 'propeller', cx: x + 20, cy: WATER + 51, rx: 3, ry: 15 }),
    draw('path', { class: 'wake', d: `M${x + 30} ${WATER + 51} h70` })]
}

function net() {
  const lines = [`M${MIDDLE - 66} ${WATER + 14} l8 104 q58 30 116 0 l8 -104`]
  for (let i = -2; i <= 2; i++) lines.push(`M${MIDDLE + i * 24} ${WATER + 14} L${MIDDLE + i * 21} ${WATER + 132 - Math.abs(i) * 5}`)
  for (let i = 1; i < 5; i++) lines.push(`M${MIDDLE - 66 + i * 2} ${WATER + 14 + i * 24} H${MIDDLE + 66 - i * 2}`)
  return draw('path', { class: 'net', d: lines.join(' ') })
}

const name = (x, y, text) => draw('text', { class: 'name', x, y }, text)
const surface = (from, to) => draw('path', { class: 'surface', d: `M${from} ${WATER} ${'q15 -7 30 0 t30 0 '.repeat(Math.ceil((to - from) / 60))}` })

export function setUpBox(svg) {
  svg.append(
    draw('rect', { class: 'sea', x: 0, y: WATER, width: 760, height: 300 }),
    draw('path', { class: 'view', d: `M${MIDDLE} -58 L${MIDDLE - 235} ${WATER} H${MIDDLE + 235} Z` }),
    draw('path', { class: 'arm', d: `M${MIDDLE} -48 V90` }), ...float(MIDDLE, WATER - 28, 36), ...panel(MIDDLE, 92, 110, 0),
    draw('rect', { class: 'shell', x: MIDDLE - 17, y: -72, width: 34, height: 24, rx: 5 }), draw('circle', { class: 'dark', cx: MIDDLE, cy: -56, r: 6 }),
    draw('path', { class: 'arm', d: `M170 ${WATER + 8} Q210 ${WATER + 70} ${MIDDLE - 88} ${WATER + 76}` }),
    draw('path', { class: 'arm', d: `M590 ${WATER + 8} Q550 ${WATER + 70} ${MIDDLE + 88} ${WATER + 76}` }),
    ...float(170, WATER - 14, 47), ...float(590, WATER - 14, 47), ...panel(170, 98, 118, -7), ...panel(590, 98, 118, 7),
    ...motor(170), ...motor(590),
    draw('path', { class: 'rope', d: `M590 ${WATER + 58} V${FLOOR + 24}` }),
    draw('g', { class: 'anchor' }, draw('path', { class: 'dark', d: `M572 ${FLOOR + 30} l8 -14 h20 l8 14 Z` }), name(618, FLOOR + 26, 'Anchor')),
    draw('path', { class: 'shell', d: `M${MIDDLE - 90} ${WATER + 30} V${FLOOR} H${MIDDLE + 90} V${WATER + 30} Z` }),
    draw('rect', { class: 'hollow', x: MIDDLE - 82, y: WATER + 2, width: 164, height: FLOOR - WATER - 10 }),
    level, draw('g', { transform: `translate(${MIDDLE} ${WATER})` }, ...pieces), net(),
    draw('rect', { class: 'orange', x: MIDDLE - 96, y: WATER + 3, width: 14, height: 44, rx: 4 }),
    draw('rect', { class: 'orange', x: MIDDLE + 82, y: WATER + 3, width: 14, height: 44, rx: 4 }),
    draw('rect', { class: 'dark', x: MIDDLE - 30, y: FLOOR - 38, width: 60, height: 30, rx: 9 }),
    draw('rect', { class: 'orange', x: MIDDLE - 30, y: FLOOR - 26, width: 60, height: 6 }),
    draw('rect', { class: 'dark', x: MIDDLE + 20, y: FLOOR - 22, width: 100, height: 10, rx: 5 }),
    draw('path', { class: 'stream', d: `M${MIDDLE + 126} ${FLOOR - 17} h110` }),
    draw('path', { class: 'stream', d: `M${MIDDLE} ${WATER + 150} v62` }),
    draw('path', { class: 'stream', d: `M${MIDDLE - 170} ${WATER + 14} h70 M${MIDDLE + 170} ${WATER + 14} h-70` }),
    surface(0, MIDDLE - 100), surface(MIDDLE + 98, 740),
    draw('g', { transform: `translate(${MIDDLE} ${WATER})` }, seen), line, millimetres,
    name(MIDDLE + 28, -56, 'Camera'), name(664, 100, 'Solar'), draw('text', { class: 'name', x: 144, y: WATER + 57, 'text-anchor': 'end' }, 'Motor'), name(MIDDLE + 104, WATER + 140, 'Net bag'),
    name(MIDDLE + 104, FLOOR - 40, 'Pump'))
}

export function showBox(svg, device, moving) {
  const known = device.state !== null
  const height = (device.levelMm ?? 510) / 2
  const top = FLOOR - 5 - height
  svg.setAttribute('class', ['box', device.state === 'RUNNING' ? 'is-pumping' : '', moving ? 'is-moving' : '',
    device.online && known ? '' : 'is-silent', device.trashPictures > 0 ? 'sees-trash' : ''].join(' '))
  level.setAttribute('y', top)
  level.setAttribute('height', height - 3)
  const x = MIDDLE - 108
  line.setAttribute('d', `M${x - 8} ${FLOOR - 5} h16 M${x} ${FLOOR - 5} V${top} m-5 9 l5 -9 l5 9 M${x - 8} ${top} H${MIDDLE - 66}`)
  millimetres.textContent = known ? `${device.levelMm} mm` : ''
  const shown = Math.round(((device.bagPercent ?? 0) / 100) * PIECES)
  pieces.forEach((one, i) => one.setAttribute('visibility', i < shown ? 'visible' : 'hidden'))
}
