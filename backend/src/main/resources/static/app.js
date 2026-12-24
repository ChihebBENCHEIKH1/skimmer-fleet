// The live page. The server sends every box once, then only those that changed.

import { setUpBox, showBox } from './box.js'
import { draw, make } from './draw.js'

const KINDS = {
  BAG_FULL: 'Bag full', JAMMED: 'Pump jammed', NO_WATER: 'No water',
  SENSOR_FAULT: 'Sensor broken', LOW_BATTERY: 'Low battery', OFFLINE: 'No connection',
}
const STATES = {
  WAITING: 'Waiting for trash', RUNNING: 'Pumping', RESTING: 'Short break for animals', LOW_BATTERY: 'Low battery',
  BAG_FULL: 'Stopped: bag full', DRY: 'Stopped: no water', JAMMED: 'Stopped: pump jammed',
  SENSOR_FAULT: 'Stopped: sensor broken',
}
const LOOKS = {
  idle: 'Waiting', pumping: 'Pumping', moving: 'Moving', low: 'Low battery', stopped: 'Needs a person', offline: 'No connection',
}
const VOLTS = { low: 11.4, high: 13.8, stop: 12.0, resume: 13.1 }   // stop and resume: firmware/pump_control.c
const ORDER_STATES = {
  SENT: 'sent, no answer yet', MOVING: 'on its way', ARRIVED: 'arrived', STOPPED: 'stopped',
  EXPIRED: 'came too late, so it did not move', LOW_BATTERY: 'battery too low', NO_POSITION: 'lost its position',
  GAVE_UP: 'gave up, something holds it', REPLACED: 'replaced by a newer order',
}
const TRIP = { metresPerSecond: 0.3, watts: 14, batteryWh: 128 }   // simulator/device.c
const PIER = { xMetres: 0, yMetres: -385 }                        // model/Lake.kt

const $ = (id) => document.getElementById(id)
const devices = new Map()
const marks = new Map()
let chosen = null
let now = new Date(0)
let password = null

// ---- Small helpers ----

const clockTime = (date) => date.toISOString().slice(11, 16)
const volts = (millivolts) => `${(millivolts / 1000).toFixed(2)} V`
const count = (number) => number.toLocaleString('en-GB')

function ago(time) {
  const minutes = Math.max(0, Math.round((now - new Date(time)) / 60000))
  if (minutes < 1) return 'just now'
  return minutes < 60 ? `${minutes} min ago` : `${Math.floor(minutes / 60)} h ${minutes % 60} min ago`
}

const isMoving = (device) => device.order?.state === 'MOVING'
const isWaitingForAnswer = (device) => device.order?.state === 'SENT' && now < new Date(device.order.expiresAt)
const samePlace = (a, b) => a.xMetres === b.xMetres && a.yMetres === b.yMetres
const metresBetween = (a, b) => Math.hypot(a.xMetres - b.xMetres, a.yMetres - b.yMetres)

function stateText(device) {
  if (!device.online) return LOOKS.offline
  if (device.state === null) return 'Waiting for its first message'
  return isMoving(device) ? 'Moving' : STATES[device.state]
}

function bagText(percent) {
  if (percent === null) return 'not known yet'
  return { 0: 'empty', 100: 'full' }[percent] ?? `about ${percent} %`
}

function placeText({ xMetres, yMetres }) {
  if (samePlace({ xMetres, yMetres }, PIER)) return 'the pier'
  const east = `${Math.abs(xMetres)} m ${xMetres < 0 ? 'west' : 'east'}`
  return `${east}, ${Math.abs(yMetres)} m ${yMetres < 0 ? 'south' : 'north'}`
}

function showTip(event, title, text) {
  const tip = $('tip')
  tip.replaceChildren(make('strong', '', title), text)
  tip.hidden = false
  const left = Math.min(event.clientX + 14, innerWidth - tip.offsetWidth - 8)
  const top = Math.max(8, event.clientY - tip.offsetHeight - 10)
  tip.style.left = `${left}px`
  tip.style.top = `${top}px`
}
const hideTip = () => { $('tip').hidden = true }

// ---- The lake ----

function look(device) {
  if (!device.online) return 'offline'
  if (isMoving(device)) return 'moving'
  if (device.state === 'RUNNING') return 'pumping'
  if (device.state === 'LOW_BATTERY') return 'low'
  return device.alerts.length > 0 ? 'stopped' : 'idle'
}

// Every look has its own shape, so colour is never the only difference.
function shapes(kind) {
  if (kind === 'pumping') return [draw('circle', { class: 'wave', r: 21 }), draw('circle', { class: 'body', r: 14 })]
  if (kind === 'stopped') {
    return [draw('rect', { class: 'body', x: -15, y: -15, width: 30, height: 30, rx: 5 }), draw('text', {}, '!')]
  }
  if (kind === 'moving') return [draw('path', { class: 'body', d: 'M0 -18 L13 13 L0 6 L-13 13 Z' })]
  if (kind === 'low') return [draw('path', { class: 'body', d: 'M0 -19 L19 14 H-19 Z' })]
  return [draw('circle', { class: 'body', r: 12 })]
}

function sign(kind) {
  return draw('svg', { class: 'sign', viewBox: '-24 -24 48 48', 'aria-hidden': 'true' },
    draw('g', { class: `mark ${kind}` }, ...shapes(kind)))
}

function drawLake() {
  const outline = (size) => {
    const points = Array.from({ length: 120 }, (_, i) => {
      const angle = (i / 120) * 2 * Math.PI
      const radius = size * (447 + 14 * Math.sin(3 * angle + 1) + 8 * Math.sin(5 * angle))
      return `${(radius * Math.cos(angle)).toFixed(1)},${(radius * Math.sin(angle)).toFixed(1)}`
    })
    return `M${points.join('L')}Z`
  }
  $('shore').setAttribute('d', outline(1))
  $('deep').setAttribute('d', outline(0.62))
  $('legend').replaceChildren(...Object.entries(LOOKS).map(([kind, name]) => make('li', '', sign(kind), name)))
}

function addMark(device) {
  const mark = draw('g')
  mark.addEventListener('click', () => choose(device.id))
  mark.addEventListener('pointermove', (event) => {
    const latest = devices.get(device.id)
    showTip(event, latest.name, `${stateText(latest)}, bag ${bagText(latest.bagPercent)}`)
  })
  mark.addEventListener('pointerleave', hideTip)
  $('devices').append(mark)
  marks.set(device.id, { mark, shown: '' })
  $('device-choice').append(new Option(device.name, device.id))
}

const RING = 2 * Math.PI * 23

function updateMark(device) {
  const entry = marks.get(device.id)
  entry.mark.style.transform = `translate(${device.xMetres}px, ${-device.yMetres}px)`
  const kind = look(device)
  const goal = kind === 'moving' ? device.order.goTo : null
  const course = goal ? Math.round(Math.atan2(goal.xMetres - device.xMetres, goal.yMetres - device.yMetres) * 180 / Math.PI) : 0
  const wanted = [kind, device.id === chosen, device.bagPercent, course].join()
  if (entry.shown === wanted) return
  entry.shown = wanted
  entry.mark.setAttribute('class', `mark ${kind}${device.id === chosen ? ' chosen' : ''}`)
  const parts = [draw('g', { transform: `rotate(${course})` }, ...shapes(kind))]
  if (device.bagPercent > 0) {
    parts.push(draw('circle', { class: 'bag', r: 23, transform: 'rotate(-90)', 'stroke-dasharray': `${(RING * device.bagPercent) / 100} ${RING}` }))
  }
  if (device.id === chosen) parts.push(draw('circle', { class: 'ring', r: 31 }))
  entry.mark.replaceChildren(...parts, draw('circle', { class: 'hit', r: 30 }))
}

function showTrips() {
  const parts = []
  for (const device of devices.values()) {
    const goal = device.order?.goTo
    if (!goal || !(isMoving(device) || isWaitingForAnswer(device))) continue
    parts.push(draw('line', { x1: device.xMetres, y1: -device.yMetres, x2: goal.xMetres, y2: -goal.yMetres }),
      draw('circle', { cx: goal.xMetres, cy: -goal.yMetres, r: 9 }))
  }
  $('trips').replaceChildren(...parts)
}

// ---- Choosing a place on the lake ----

let picking = null

function pick(text, then) {
  picking = then
  $('hint').textContent = text
  $('lake').classList.toggle('picking', then !== null)
  $('add').textContent = then ? 'Cancel' : 'Add a box'
}

function placeAt(event) {
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform($('lake').getScreenCTM().inverse())
  return { xMetres: Math.round(point.x), yMetres: Math.round(-point.y) }
}

function onLakeClick(event) {
  if (!picking) return
  event.stopPropagation()   // a click on a mark is a place now
  const then = picking
  const place = placeAt(event)
  if (Math.hypot(place.xMetres, place.yMetres) > 400) return pick('Too close to the shore. Choose a place on the water.', then)
  pick('', null)
  then(place)
}

function addBox() {
  if (picking) return pick('', null)
  pick('Click on the lake where the new box goes into the water.', (place) => asOperator('/api/devices', place, (device) => {
    receive(device)
    choose(device.id)
    $('hint').textContent = `${device.name} is registered and switched on.`
    $('lake').scrollIntoView({ block: 'nearest' })
  }))
}

// ---- Orders ----

function moveBox() {
  const device = devices.get(chosen)
  pick(`Click on the lake where ${device.name} should go.`, (place) => sendOrder(device, { kind: 'GO', place }, place))
  $('lake').scrollIntoView({ block: 'nearest' })
}

function sendOrder(device, order, goal) {
  asOperator(`/api/devices/${device.id}/orders`, order, () => {
    if (!goal) return
    const metres = Math.round(metresBetween(device, goal))
    const seconds = metres / TRIP.metresPerSecond
    const share = (100 * TRIP.watts * seconds) / 3600 / TRIP.batteryWh
    $('hint').textContent = `${device.name}: ${metres} m to go, about ${Math.ceil(seconds / 60)} minutes and ${Math.ceil(share)} % of its battery.`
  })
}

let shownOrders = ''

async function loadOrders() {
  const device = devices.get(chosen)
  if (!device) return
  const wanted = [device.id, device.order?.number, device.order?.state, device.order && isWaitingForAnswer(device)].join()
  if (wanted === shownOrders) return
  shownOrders = wanted
  try {
    const answer = await fetch(`/api/devices/${encodeURIComponent(device.id)}/orders`)
    const orders = answer.ok ? await answer.json() : []
    if (wanted === shownOrders) $('orders').replaceChildren(...orders.slice(0, 4).map(orderRow))
  } catch {
    shownOrders = ''   // The live connection already says that the server is away.
  }
}

function orderRow(order) {
  const what = order.goTo ? `Go to ${placeText(order.goTo)}` : 'Stop'
  const noAnswer = order.state === 'SENT' && now >= new Date(order.expiresAt)
  const how = noAnswer ? 'no answer' : ORDER_STATES[order.state]
  return make('li', '', make('span', '', clockTime(new Date(order.sentAt))), make('span', '', `${what}: ${how}`))
}

// ---- Alerts ----

function alertLook(kind) {
  return { LOW_BATTERY: 'low', OFFLINE: 'offline' }[kind] ?? 'stopped'
}

const alertRows = new Map()

function alertRow(alert) {
  const link = make('button', 'link', `${KINDS[alert.kind]}, ${devices.get(alert.deviceId).name}`)
  link.addEventListener('click', () => choose(alert.deviceId))
  const accept = make('button', 'plain', 'Accept')
  accept.addEventListener('click', () => asOperator(`/api/alerts/${alert.id}/accept`))
  const row = { time: make('p'), accept, node: null }
  row.node = make('li', '', sign(alertLook(alert.kind)), make('div', '', link, row.time), accept)
  return row
}

// Rows are kept, so a button does not disappear under the pointer at every update.
function showAlerts(alerts) {
  const open = new Set(alerts.map((alert) => alert.id))
  for (const [id, row] of alertRows) {
    if (!open.has(id)) {
      row.node.remove()
      alertRows.delete(id)
    }
  }
  for (const alert of alerts) {   // oldest first, so the newest ends up on top
    if (!alertRows.has(alert.id)) {
      alertRows.set(alert.id, alertRow(alert))
      $('alerts').prepend(alertRows.get(alert.id).node)
    }
    const row = alertRows.get(alert.id)
    row.time.textContent = ago(alert.openedAt) + (alert.acceptedAt ? ', accepted' : '')
    row.accept.hidden = alert.acceptedAt !== null
  }
  $('no-alerts').hidden = alerts.length > 0
  $('alert-count').textContent = count(alerts.length)
}

// ---- Which bags to empty ----

let shownFullest = ''

function showFullest() {
  const known = [...devices.values()].filter((device) => device.bagPercent > 0)
  const fullest = known.sort((a, b) => b.bagPercent - a.bagPercent || a.id.localeCompare(b.id)).slice(0, 6)
  const wanted = fullest.map((device) => device.id + device.bagPercent).join()
  if (wanted === shownFullest) return   // so a name does not disappear under the pointer at every update
  shownFullest = wanted
  $('none-known').hidden = fullest.length > 0
  $('fullest').replaceChildren(...fullest.map((device) => {
    const link = make('button', 'link', device.name)
    link.addEventListener('click', () => choose(device.id))
    const fill = make('i')
    fill.style.width = `${device.bagPercent}%`
    return make('li', '', link, make('div', 'bar', fill), make('span', '', bagText(device.bagPercent)))
  }))
}

// ---- One box ----

function choose(id) {
  if (!devices.has(id)) return
  const before = chosen
  chosen = id
  history.replaceState(null, '', `#${id}`)
  $('device-choice').value = id
  for (const changed of [before, id]) if (changed) updateMark(devices.get(changed))
  showFacts()
  loadOrders()
  loadHistory()
}

function showFacts() {
  const device = devices.get(chosen)
  if (!device) return
  $('device-title').textContent = device.name
  $('cut-name').textContent = device.name
  showBox($('box'), device, isMoving(device))
  $('stop').disabled = !(isMoving(device) || (isWaitingForAnswer(device) && device.order.goTo))
  $('fact-state').textContent = stateText(device)
  $('fact-bag').textContent = bagText(device.bagPercent)
  $('fact-place').textContent = placeText(device)
  $('fact-battery').textContent = device.batteryMv === null ? '-' : volts(device.batteryMv)
  $('fact-level').textContent = device.levelMm === null ? '-' : `${device.levelMm} mm`
  $('fact-current').textContent = device.currentMa === null ? '-' : `${(device.currentMa / 1000).toFixed(1)} A`
  $('fact-seen').textContent = device.lastSeenAt === null ? '-' : ago(device.lastSeenAt)
}

async function loadHistory() {
  const id = chosen
  if (!id) return
  try {
    const answer = await fetch(`/api/devices/${encodeURIComponent(id)}/history`)
    if (!answer.ok) return
    const points = await answer.json()
    if (id === chosen) showHistory(points.map((point) => ({ ...point, at: new Date(point.at) })))
  } catch {
    // The live connection already says that the server is away.
  }
}

const AREA = { left: 48, right: 0, top: 12, bottom: 190 }   // right: the chart's real width, so its text keeps its size
let shownPoints = []

function scales(points) {
  const end = points.at(-1).at.getTime()
  const start = Math.min(points[0].at.getTime(), end - 3600_000)
  return {
    x: (time) => AREA.left + ((time - start) / (end - start)) * (AREA.right - AREA.left),
    y: (value) => AREA.bottom - ((value - VOLTS.low) / (VOLTS.high - VOLTS.low)) * (AREA.bottom - AREA.top),
    start, end,
  }
}

function showHistory(points) {
  shownPoints = points
  const chart = $('chart')
  const width = Math.max(240, chart.clientWidth)
  chart.setAttribute('viewBox', `0 0 ${width} 220`)
  AREA.right = width - 12
  if (points.length === 0) return chart.replaceChildren(draw('text', { x: AREA.left, y: 100 }, 'No measurements yet'))
  const { x, y, start, end } = scales(points)
  const parts = []
  for (const value of [11.5, 12.5, 13.5]) {
    parts.push(draw('line', { class: 'grid', x1: AREA.left, x2: AREA.right, y1: y(value), y2: y(value) }))
    parts.push(draw('text', { x: AREA.left - 8, y: y(value) + 4, 'text-anchor': 'end' }, `${value} V`))
  }
  for (const [value, text] of [[VOLTS.stop, 'Pump stops below 12.0 V'], [VOLTS.resume, 'Starts again at 13.1 V']]) {
    parts.push(draw('line', { class: 'limit', x1: AREA.left, x2: AREA.right, y1: y(value), y2: y(value) }))
    parts.push(draw('text', { x: AREA.left + 6, y: y(value) + 15 }, text))
  }
  const steps = width < 480 ? 2 : 4
  for (let i = 0; i <= steps; i++) {
    const time = start + ((end - start) * i) / steps
    const anchor = { 0: 'start', [steps]: 'end' }[i] ?? 'middle'
    parts.push(draw('text', { x: x(time), y: 210, 'text-anchor': anchor }, clockTime(new Date(time))))
  }
  const line = points.map((point) => `${x(point.at.getTime()).toFixed(1)},${y(point.batteryMv / 1000).toFixed(1)}`)
  parts.push(draw('path', { class: 'battery', d: `M${line.join('L')}` }))
  parts.push(draw('g', { id: 'pointer' }))
  chart.replaceChildren(...parts)
  if ($('history').closest('details').open) fillTable()
}

function fillTable() {
  $('history').replaceChildren(...shownPoints.toReversed().map((point) => make('tr', '',
    make('td', '', clockTime(point.at)), make('td', '', volts(point.batteryMv)), make('td', '', STATES[point.state]))))
}

function pointAtChart(event) {
  if (shownPoints.length === 0) return
  const box = $('chart').getBoundingClientRect()
  const { x, y } = scales(shownPoints)
  const wanted = event.clientX - box.left
  const distance = (point) => Math.abs(x(point.at.getTime()) - wanted)
  const point = shownPoints.reduce((best, other) => (distance(other) < distance(best) ? other : best))
  const left = x(point.at.getTime())
  $('pointer').replaceChildren(
    draw('line', { class: 'cross', x1: left, x2: left, y1: AREA.top, y2: AREA.bottom }),
    draw('circle', { class: 'dot', cx: left, cy: y(point.batteryMv / 1000), r: 5 }))
  showTip(event, volts(point.batteryMv), `${clockTime(point.at)}, ${STATES[point.state].toLowerCase()}`)
}

// ---- What only the operator may do ----

let waitingFor = null

// Calls done with the answer. Asks for the password first when needed.
async function asOperator(path, body = null, done = () => {}) {
  if (password === null) return askPassword([path, body, done], '')
  const bytes = new TextEncoder().encode(`operator:${password}`)
  const headers = { Authorization: `Basic ${btoa(String.fromCharCode(...bytes))}` }
  if (body) headers['Content-Type'] = 'application/json'
  let answer
  try {
    answer = await fetch(path, { method: 'POST', headers, body: body && JSON.stringify(body) })
  } catch {
    return   // The live connection already says that the server is away.
  }
  if (answer.status === 401 || answer.status === 429) {
    password = null
    const seconds = answer.headers.get('Retry-After')
    return askPassword([path, body, done],
      seconds ? `Too many wrong passwords. Try again in ${seconds} seconds.` : 'Wrong password.')
  }
  const text = await answer.text()
  if (answer.ok) done(text ? JSON.parse(text) : null)
  else $('hint').textContent = JSON.parse(text).detail
}

function askPassword(call, problem) {
  waitingFor = call
  $('login-error').textContent = problem
  $('password').value = ''
  $('login').showModal()
}

// ---- Live updates ----

let wasDown = false

function showNumbers(numbers) {
  now = new Date(numbers.now)
  $('clock').textContent = clockTime(now)
  $('online').textContent = `${count(numbers.online)} of ${count(numbers.devices)}`
  $('saved').textContent = count(numbers.saved)
  $('waiting').textContent = count(numbers.waiting)
  $('missing').textContent = count(numbers.missing)
  $('crash').disabled = !numbers.listening
  if (!numbers.listening) {
    wasDown = true
    $('crash-state').textContent = `The intake is down. ${count(numbers.waiting)} messages are waiting.`
  } else if (wasDown) {
    wasDown = false
    $('crash-state').textContent = `Back at work. ${count(numbers.missing)} messages missing.`
  }
}

function receive(device) {
  devices.set(device.id, device)
  if (!marks.has(device.id)) addMark(device)
  updateMark(device)
}

function connect() {
  const live = new EventSource('/api/live')
  live.onmessage = (event) => {
    const update = JSON.parse(event.data)
    $('connection').textContent = 'on the lake'
    showNumbers(update.numbers)
    update.devices.forEach(receive)
    if (chosen === null) choose(devices.has(location.hash.slice(1)) ? location.hash.slice(1) : [...devices.keys()][0])
    showAlerts(update.alerts)
    showTrips()
    showFullest()
    showFacts()
    loadOrders()
  }
  live.onerror = () => { $('connection').textContent = 'Connection lost, trying again' }
}

drawLake()
setUpBox($('box'))
connect()
setInterval(loadHistory, 3000)
$('device-choice').addEventListener('change', (event) => choose(event.target.value))
new ResizeObserver(() => showHistory(shownPoints)).observe($('chart').parentElement)
$('chart').addEventListener('pointermove', pointAtChart)
$('chart').addEventListener('pointerleave', () => { hideTip(); $('pointer')?.replaceChildren() })
$('history').closest('details').addEventListener('toggle', fillTable)
$('crash').addEventListener('click', () => asOperator('/api/demo/crash'))
$('lake').addEventListener('click', onLakeClick, true)
addEventListener('keydown', (event) => { if (event.key === 'Escape' && picking) pick('', null) })
$('add').addEventListener('click', addBox)
$('move').addEventListener('click', moveBox)
$('to-pier').addEventListener('click', () => sendOrder(devices.get(chosen), { kind: 'PIER' }, PIER))
$('stop').addEventListener('click', () => sendOrder(devices.get(chosen), { kind: 'STOP' }))
$('cut').addEventListener('click', () => asOperator(`/api/demo/cut/${chosen}`, null, () => {
  $('hint').textContent = `${devices.get(chosen).name} hears nothing for 10 minutes.`
}))
$('login-cancel').addEventListener('click', () => $('login').close())
$('login').querySelector('form').addEventListener('submit', () => {
  password = $('password').value
  asOperator(...waitingFor)
})
