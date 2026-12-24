'use strict'
const get = id => document.getElementById(id)
const count = n => n.toLocaleString('en-US')
const years = Array.from({length:47},(_,i)=>1949+i)
const ticks = [1949,1955,1960,1965,1970,1975,1980,1985,1990,1995]
const label = (n, noun='item') => count(n)+' '+noun+(n===1?'':'s')

function node(name, cls, text) {
  const el = document.createElement(name)
  if (cls) el.className = cls
  if (text != null) el.textContent = text
  return el
}
function button(cls, action, text) {
  const el = node('button',cls,text)
  el.onclick = action
  return el
}
function vector(tag, attributes) {
  const el = document.createElementNS('http://www.w3.org/2000/svg',tag)
  for(const [name,value] of Object.entries(attributes)) el.setAttribute(name,value)
  return el
}
function icon(name) {
  const svg = vector('svg',{'aria-hidden':true})
  svg.append(vector('use',{href:'#'+name}))
  return svg
}
function distribution(rows) {
  const bins = years.map(()=>0)
  for(const r of rows) bins[r.year-1949]++
  return bins
}
function sparkline(rows) {
  const svg = vector('svg',{viewBox:'0 0 94 26','aria-hidden':true,class:'spark'})
  const bins = distribution(rows)
  const scale = 25/Math.max(1,...bins)
  const d = bins.map((n,i)=>n?'M'+(2*i+1)+' 26v-'+Math.max(1,Math.round(n*scale)):'').join('')
  svg.append(vector('path',{d,'stroke-width':1.4}))
  return svg
}

function drawYears(rows, extras, year, through) {
  const chart = get('years'), hint = get('hint')
  const bins = distribution(rows)
  const added = distribution(rows.filter(r=>extras.has(r.id)))
  const peak = Math.max(...bins)
  const step = [1,2,5,10,20,25,50,100,200,250,500].find(n=>n*4>=peak) || 1000
  const max = step*Math.max(1,Math.ceil(peak/step))
  const scale = get('scale')
  scale.replaceChildren()
  for(let n=0;n<=max;n+=step) {
    const line = node('span','gridline')
    line.append(node('span','',count(n)))
    line.style.bottom = 100*n/max+'%'
    scale.append(line)
  }
  chart.replaceChildren()
  hint.hidden = true
  const firstPeak = bins.indexOf(peak)
  const pointer = year ? +year-1949 : firstPeak
  for (const [i,y] of years.entries()) {
    const n = bins[i], extra = added[i]
    const b = button('bucket',e=>{
      get('year').value = y===+get('year').value && !through ? '' : String(y)
      get('through').value = ''
      refresh()
      if (e.detail===0) {
        for (const yearButton of chart.children) yearButton.tabIndex = -1
        chart.children[i].tabIndex = 0
        get('years').children[i].focus({preventScroll:true})
      }
    })
    const description = String(y)+' · '+label(n)+(extra?' ('+count(extra)+' added)':'')
    b.setAttribute('aria-label',description)
    b.setAttribute('aria-pressed',String(Boolean(year) && y>=+year && y<=+(through||year)))
    b.tabIndex = i===pointer ? 0 : -1
    const bar = node('span','bar')
    bar.style.height = 100*n/max+'%'
    if (n) bar.style.minHeight = '1px'
    if (extra) {
      const top = node('span','added')
      top.style.height = (100*extra/n)+'%'
      bar.append(top)
    }
    b.append(bar)
    if (ticks.includes(y)) b.append(node('span','tick',y))
    if (i===firstPeak && n) {
      const peakValue = node('span','peak',count(n))
      peakValue.style.bottom = (100*n/max)+'%'
      b.append(peakValue)
    }
    function show() {
      hint.textContent = description
      hint.hidden = false
      const center = b.offsetLeft+b.offsetWidth/2
      hint.style.left = Math.max(0,Math.min(center-hint.offsetWidth/2,chart.offsetWidth-hint.offsetWidth))+'px'
    }
    b.onpointerenter = show
    b.onfocus = show
    b.onpointerleave = b.onblur = ()=>hint.hidden = true
    b.onkeydown = e=>{
      const target = {ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:years.length-1}[e.key]
      if (target==null) return
      e.preventDefault()
      const next = chart.children[target]
      if (next) {
        b.tabIndex = -1
        next.tabIndex = 0
        next.focus()
      }
    }
    chart.append(b)
  }
}

// Each position represents one agenda item. Equal spacing keeps same-day meetings distinct.
function drawArcs(row, links, entries) {
  const chart = node('div','arcs')
  const ordered = [...links,row].sort(chronological)
  const origin = ordered.indexOf(row)
  const width = 480
  const x = i=>10+(width-20)*i/links.length
  const center = x(origin)
  const svg = vector('svg',{viewBox:'0 0 480 78',preserveAspectRatio:'none','aria-hidden':true})
  const axis = vector('line',{x1:0,y1:69,x2:width,y2:69,class:'axis'})
  svg.append(axis)
  chart.append(svg)
  const left = node('time','first-date',shortDate(ordered[0]))
  const right = node('time','last-date',shortDate(ordered.at(-1)))
  const caption = node('div','arc-label')
  caption.append(left,right)
  const description = node('span','arc-tip')
  chart.append(caption,description)
  for (const [i,item] of ordered.entries()) {
    const anchor = node('span','anchor')
    anchor.style.left = 100*x(i)/width+'%'
    chart.append(anchor)
    if (item===row) {
      anchor.classList.add('origin')
      anchor.title = 'Open item · '+shortDate(item)
      continue
    }
    const distance = Math.abs(i-origin)
    const type = directionName(row.refs.get(item.id))
    anchor.classList.add(type)
    const height = 60*Math.pow(distance/Math.max(origin,links.length-origin),.72)
    const path = vector('path',{
      d:'M'+center+' 69 C'+center+' '+(69-height*1.333)+' '+x(i)+' '+(69-height*1.333)+' '+x(i)+' 69',
      'vector-effect':'non-scaling-stroke',class:type
    })
    svg.append(path)
    const entry = entries.get(item.id)
    function highlight(active) {
      path.classList.toggle('lit',active)
      anchor.classList.toggle('lit',active)
      entry.classList.toggle('lit',active)
      chart.classList.toggle('highlight',active)
      description.textContent = active ? shortDate(item)+' · Item '+item.position : ''
    }
    entry.onfocus = entry.onpointerenter = ()=>highlight(true)
    entry.onblur = entry.onpointerleave = ()=>highlight(false)
    // The full-size link immediately below the drawing is the keyboard/touch target.
    anchor.onpointerenter = ()=>highlight(true)
    anchor.onpointerleave = ()=>highlight(false)
    anchor.onclick = ()=>entry.click()
  }
  return chart
}
