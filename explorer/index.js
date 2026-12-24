const catalog = new Map(), topics = new Map()
const compact = matchMedia('(max-width: 1020px)')
const narrow = matchMedia('(max-width: 780px)')
const drawer = node('dialog','drawer')
drawer.setAttribute('aria-label','Browse topics')
document.body.append(drawer)
const controls = ['query','year','body','scope','order']
let all = [], filtered = [], current, added = new Set(), topic = '', shown = 0
let alphabetical = false
let listTop = 0, stepsToList = 0
let originId = '', returning = null
// Browser Back/Forward can leave an entry without calling navigate(). Remember
// the outgoing panes locally, without writing history on every scroll event.
const positions = new Map()
let visit = '', sequence = 0
const nextVisit = ()=>performance.timeOrigin+'-'+(++sequence)
const normalize = s=>s.toLocaleLowerCase('de').replaceAll('ß','ss')
const linkCount = (a,b)=>b.refs.size-a.refs.size || chronological(a,b)
const sorts = {oldest:chronological,newest:(a,b)=>chronological(b,a),linked:linkCount}

function configureTopics() {
  const panel = get('topics')
  if (compact.matches) drawer.append(panel)
  else {
    drawer.close()
    get('workspace').prepend(panel)
  }
}
function drawTopics() {
  const list = get('topic-list')
  const rows = [...topics].sort(([a,x],[b,y])=>
    (!alphabetical && y.length-x.length) || a.localeCompare(b,'de'))
  get('topic-order').textContent = alphabetical?'By count':'A–Z'
  get('topic-order').title = alphabetical?'Sort topics by item count':'Sort topics alphabetically'
  get('topic-count').textContent = topics.size
  list.replaceChildren()
  function make(name,items) {
    const b = button('topic',()=>chooseTopic(name))
    b.dataset.topic = name
    b.append(node('span','topic-name',name || 'All agenda items'))
    if (name) b.append(sparkline(items))
    else b.prepend(icon('list'))
    b.append(node('span','topic-total',count(items.length)))
    return b
  }
  get('all-row').replaceChildren(make('',all))
  for (const [name,items] of rows) list.append(make(name,items))
  highlightTopic()
}
function highlightTopic() {
  for (const el of get('topics').querySelectorAll('[data-topic]')) {
    el.setAttribute('aria-pressed',String(!get('query').value.trim() && el.dataset.topic===topic))
  }
}
function chooseTopic(name) {
  drawer.close()
  topic = name
  for (const id of ['query','year','body','scope']) get(id).value = ''
  get('expand').checked = false
  refresh()
  if (narrow.matches) get('open-topics').focus({preventScroll:true})
}
function makeState() {
  // A hidden mobile list reports zero scrollTop even after the reader scrolled.
  if (get('results').clientHeight) listTop = get('results').scrollTop
  return {
    ...Object.fromEntries(controls.map(id=>[id,get(id).value])),
    expand:get('expand').checked,topic,shown,
    top:listTop,readingTop:get('reading').scrollTop,pageTop:window.scrollY,
    stepsToList,originId,visit,
    detail:get('workspace').classList.contains('detail')
  }
}
function address() {
  return current?'#'+encodeURIComponent(current.id):'#'
}
function remember() {
  history.replaceState(makeState(),'',address())
}
function navigate(row,fromResult=false) {
  const fromList = !get('workspace').classList.contains('detail')
  // The list should focus the row just chosen. An earlier discussion keeps
  // its own origin when the next row is opened alongside it on desktop.
  if (fromList && fromResult) originId = row.id
  remember()
  if (fromResult) originId = row.id
  const push = row!==current || (narrow.matches && fromList)
  if (push && (fromList || stepsToList)) stepsToList++
  // The media query changes the layout. Keep the chosen view through rotations.
  get('workspace').classList.add('detail')
  read(row)
  if (push) {
    visit = nextVisit()
    history.pushState(makeState(),'',address())
  } else remember()
  if (narrow.matches) get('to-list').focus({preventScroll:true})
  else get('reading').focus({preventScroll:true})
}
function restore(event) {
  for (const modal of document.querySelectorAll('dialog[open]')) modal.close()
  const wasReading = get('workspace').classList.contains('detail')
  if (event && visit) {
    const {top,readingTop,pageTop} = makeState()
    positions.set(visit,{top,readingTop,pageTop})
    if (positions.size>history.length) positions.delete(positions.keys().next().value)
  }
  // Back to results consumes the initial list entry. Apply the latest list
  // settings even when a wider layout allowed changes alongside the reader.
  const destination = returning
  returning = null
  const saved = history.state
  visit = saved?.visit || nextVisit()
  const previous = saved && {...saved,...positions.get(visit)}
  const state = destination ? {...destination,pageTop:previous?.pageTop ?? 0} : previous
  positions.delete(visit)
  let row
  try { row = catalog.get(decodeURIComponent(location.hash.slice(1))) } catch { /* Invalid fragment. */ }
  if (destination) row = catalog.get(destination.originId)
  topic = state?.topic ?? (row?'':'Europa')
  for(const key of controls) get(key).value = state?.[key] ?? (key==='order'?'linked':'')
  get('expand').checked = state?.expand ?? false
  refresh(row,state)
  if (destination || (wasReading && narrow.matches && state && !state.detail)) {
    const list = get('results')
    const bounds = list.getBoundingClientRect()
    const buttons = Array.from(list.querySelectorAll('.result'))
    const active = buttons.find(el=>el.dataset.key===state.originId) ||
      buttons.find(el=>el.getBoundingClientRect().top>=bounds.top) || list.querySelector('button')
    if (!active) return
    active.focus({preventScroll:true})
    // The row height can change between viewports. Preserve the restored
    // position if possible and scroll only the list when focus falls outside it.
    const item = active.getBoundingClientRect()
    if (item.top<bounds.top) list.scrollTop += item.top-bounds.top
    else if (item.bottom>bounds.bottom) list.scrollTop += item.bottom-bounds.bottom
    active.scrollIntoView({block:'nearest',inline:'nearest'})
  }
}

function appendRows() {
  const results = get('results')
  results.querySelector('.more')?.remove()
  for (const row of filtered.slice(shown,shown+70)) {
    results.append(result(row,added.has(row.id)))
    shown++
  }
  if (shown<filtered.length) results.append(button('more',()=>{
    const start = shown
    appendRows()
    results.children[start].focus({preventScroll:true})
    remember()
  },'Show more items'))
}
function renderResults(limit=0,top=0) {
  const results = get('results')
  results.replaceChildren()
  shown = 0
  if (!filtered.length) {
    results.append(node('p','empty','No matching items.'),button('more',()=>chooseTopic(''),'Clear search and filters'))
  } else {
    do { appendRows() } while (shown < limit && shown < filtered.length)
  }
  results.scrollTop = top
}

function refresh(preferred,state) {
  get('workspace').classList.remove('detail')
  stepsToList = state?.stepsToList ?? 0
  originId = state?.originId || ''
  const raw = get('query').value.trim()
  const query = normalize(raw)
  const scope = get('scope').value, body = get('body').value, year = get('year').value
  const allowed = r=>(!body || r.kind===body) &&
    (!scope || (scope==='linked'?r.refs.size:r[scope]))
  const dateQuery = /^\d{4}(?:-\d{0,2}(?:-\d{0,2})?)?$/.test(query)
  const direct = (topics.get(topic) || all).filter(r=>allowed(r) &&
    (dateQuery ? r.date.startsWith(query) : r.search.includes(query)))
  const selected = new Set(direct)
  added.clear()
  if (query || topic) for (const row of direct) {
    for(const [id,ref] of row.refs) {
      const other = catalog.get(id)
      if (ref.out && !selected.has(other) && allowed(other)) added.add(id)
    }
  }
  const include = get('expand')
  include.disabled = !added.size && !include.checked
  get('coverage').querySelector('span').textContent = scope || include.checked || !topic && !query
    ? 'Few references after 1976' : 'Sparse topic tags in 1992–95'
  const hits = include.checked ? direct.concat(Array.from(added,id=>catalog.get(id))) : direct
  get('extra').textContent = '+'+count(added.size)
  get('term').textContent = topic || (raw?'“'+raw+'”':'All agenda items')
  get('term').title = get('term').textContent
  get('summary').textContent = label(hits.length,'item')+' by year'
  drawYears(hits,added,year)
  highlightTopic()
  filtered = hits.filter(r=>!year || r.year===+year).sort(sorts[get('order').value])
  get('matches').textContent = label(filtered.length,'agenda item')
  get('export').disabled = !filtered.length
  for(const id of ['body','scope','year']) get(id).parentNode.classList.toggle('active',!!get(id).value)
  renderResults(state?.shown,state?.top)
  read(preferred || filtered[0])
  if (!originId && current) originId = current.id
  listTop = get('results').scrollTop
  if (preferred && (state?.detail ?? true)) get('workspace').classList.add('detail')
  get('reading').scrollTop = state?.readingTop ?? 0
  if (state) window.scrollTo(0,state.pageTop ?? 0)
  remember()
}

function download() {
  const rows = [['date','match','topics','type','position','item_id','source_url']]
  for(const r of filtered) rows.push([r.date,added.has(r.id)?'cited':'direct',r.tags.join(' | '),r.kind,r.position,r.id,itemUrl(r)])
  const quote = value=>'"'+String(value).replace(/^\s*[=+@-]/,"'$&").replaceAll('"','""')+'"'
  const csv = rows.map(row=>row.map(quote).join(',')).join('\r\n')
  const a = node('a')
  a.href = URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}))
  a.download = 'cabinet-citations.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}

function configure() {
  history.scrollRestoration = 'manual'
  for (const y of years) get('year').add(new Option(y,y))
  for (const id of ['year','body','scope','expand']) get(id).onchange = ()=>refresh()
  get('order').onchange = ()=>{
    filtered.sort(sorts[get('order').value])
    renderResults(shown)
    remember()
  }
  get('query').oninput = ()=>{
    topic = ''
    refresh()
  }
  get('export').onclick = download
  get('reset').onclick = ()=>chooseTopic('')
  get('topic-order').onclick = ()=>{
    alphabetical = !alphabetical
    drawTopics()
    get('topic-list').scrollTop = 0
  }
  get('to-list').onclick = ()=>{
    if (returning) return
    returning = {...makeState(),stepsToList:0,readingTop:0,detail:false}
    // A shared link or a long trail can have no surviving list entry.
    const available = window.navigation?.currentEntry?.index ?? history.length-1
    if (stepsToList && stepsToList<=available) history.go(-stepsToList)
    else restore()
  }
  get('about').onclick = ()=>get('about-index').showModal()
  get('coverage').onclick = get('about').onclick
  get('open-topics').onclick = ()=>drawer.showModal()
  get('close-topics').onclick = ()=>drawer.close()
  for (const dialog of document.querySelectorAll('dialog')) {
    dialog.onclick = e=>{
      if (e.target!==dialog) return
      const r=dialog.getBoundingClientRect()
      if (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) dialog.close()
    }
  }
  document.addEventListener('keydown',e=>{
    if (e.key==='/' && !e.ctrlKey && !e.metaKey && !e.altKey &&
        e.target!==get('query') && !document.querySelector('dialog[open]')) {
      e.preventDefault()
      get('query').focus()
      get('query').select()
    }
  })
  compact.addEventListener('change',configureTopics)
  get('results').onscroll = ()=>{
    if (get('results').clientHeight) listTop = get('results').scrollTop
  }
  configureTopics()
  drawTopics()
  get('status').hidden = true
  get('workspace').hidden = false
  restore()
  addEventListener('popstate',restore)
}

async function start() {
  const raw = atob(get('archive').textContent.trim())
  const bytes = Uint8Array.from(raw,c=>c.charCodeAt(0))
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  const data = await new Response(stream).json()
  get('archive').remove()
  for (const t of data.topics) topics.set(t,[])
  for (const [id,date,kind,position,tags] of data.items) {
    const item = {id,date,kind,position,tags,year:+date.slice(0,4),meeting:id.split('#')[0],
      search:normalize([...tags,date,id].join(' ')),refs:new Map()}
    catalog.set(id,item)
    for (const t of tags) topics.get(t).push(item)
  }
  for(const [a,b,n] of data.links) {
    const source = catalog.get(a), target = catalog.get(b)
    if (!source.refs.has(b)) source.refs.set(b,{})
    if (!target.refs.has(a)) target.refs.set(a,{})
    source.refs.get(b).out = n
    target.refs.get(a).incoming = n
    source.citing = true
    target.cited = true
  }
  all = Array.from(catalog.values())
  configure()
}
start().catch(e=>{
  get('status').hidden=false
  get('status').textContent='The index could not open. Use a current browser with gzip support.'
  console.error(e)
})
