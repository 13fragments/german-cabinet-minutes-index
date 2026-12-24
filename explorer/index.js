let catalog = new Map()
const topics = new Map()
const compact = matchMedia('(max-width: 1020px)')
const narrow = matchMedia('(max-width: 780px)')
const drawer = node('dialog','drawer')
drawer.setAttribute('aria-label','Browse topics')
document.body.append(drawer)
const controls = ['query','year','through','body','scope','order']
let field = 'any', searchedTags = new Set()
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
  for (const id of ['query','year','through','body','scope']) get(id).value = ''
  field = 'any'
  get('expand').checked = false
  refresh()
  if (narrow.matches && !textMode) get('open-topics').focus({preventScroll:true})
}
function makeState() {
  // A hidden mobile list reports zero scrollTop even after the reader scrolled.
  if (get('results').clientHeight) listTop = get('results').scrollTop
  return {
    ...Object.fromEntries(controls.map(id=>[id,get(id).value])),
    expand:get('expand').checked,topic,field,shown,
    showTopics:!!get('record').querySelector('.more-tags[open]'),
    top:listTop,readingTop:get('reading').scrollTop,pageTop:window.scrollY,
    stepsToList,originId,visit,selectedId:current?.id,
    detail:get('workspace').classList.contains('detail')
  }
}
function address() {
  if(textMode)return textAddress()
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
    const {top,readingTop,pageTop,showTopics} = makeState()
    positions.set(visit,{top,readingTop,pageTop,showTopics})
    if (positions.size>history.length) positions.delete(positions.keys().next().value)
  }
  // Back to results consumes the initial list entry. Apply the latest list
  // settings even when a wider layout allowed changes alongside the reader.
  const destination = returning
  returning = null
  const saved = history.state
  visit = saved?.visit || nextVisit()
  const previous = saved && {...saved,...positions.get(visit)}
  let state = destination ? {...destination,pageTop:previous?.pageTop ?? 0} : previous
  positions.delete(visit)
  const text=location.hash.startsWith('#text?')
  if(text && !textCatalog){openEdition();return}
  activeLoad++
  get('status').hidden=true
  get('workspace').hidden=false
  get('query').disabled=false
  changeMode(text)
  let row
  if(text){
    const params=new URLSearchParams(location.hash.slice(6))
    state??=textState(params)
    row=catalog.get(state.selectedId || params.get('id'))
  } else {
    try { row = catalog.get(decodeURIComponent(location.hash.slice(1))) } catch { /* Invalid fragment. */ }
  }
  if (!state && !row && location.hash.startsWith('#find?')) {
    const params = new URLSearchParams(location.hash.slice(6))
    const name = params.get('topic')
    if (topics.has(name)) state = {topic:name,year:params.get('from'),through:params.get('to')}
  }
  if (destination) row = catalog.get(destination.originId)
  topic = state?.topic ?? (row?'':'Europa')
  field = state?.field ?? 'any'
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

function locationOf(row,tag) {
  const heading = row.heading.includes(tag), body = row.body.includes(tag)
  return heading && body ? 'both' : heading ? 'heading' : body ? 'body' : ''
}
function matchLocation(row) {
  if(textMode)return textLocation(row)
  const heading = row.heading.some(t=>searchedTags.has(t))
  const body = row.body.some(t=>searchedTags.has(t))
  return heading && body ? 'both' : heading ? 'heading' : body ? 'body' : ''
}
function updateRange(year) {
  const end = get('through')
  get('end-year').hidden = !year || +year===years.at(-1)
  if (!year || +end.value<=+year) end.value=''
  for (const option of end.options) {
    if (option.value) option.disabled = +option.value<=+year
  }
  return end.value
}
function refresh(preferred,state) {
  get('workspace').classList.remove('detail')
  stepsToList = state?.stepsToList ?? 0
  originId = state?.originId || ''
  const raw = textMode?get('query').value:get('query').value.trim()
  const query = normalize(raw)
  const scope = get('scope').value, body = get('body').value, year = get('year').value
  const through = updateRange(year)
  const inRange = r=>!year || (r.year>=+year && r.year<=+(through||year))
  const allowed = r=>(!body || r.kind===body) &&
    (!scope || (scope==='linked'?r.refs.size:r[scope]))
  const dateQuery = /^\d{4}(?:-\d{0,2}(?:-\d{0,2})?)?$/.test(query)
  term=textMode?raw:''
  foldedQuery=term.toLowerCase()
  searchedTags = new Set(textMode?[]:topic?[topic]:query?[...topics.keys()].filter(t=>normalize(t).includes(query)):[])
  if (!searchedTags.size && !term) field='any'
  get('fields').hidden = !searchedTags.size && !term
  const totals = {any:0,heading:0,body:0}
  const direct = (topics.get(topic) || all).filter(r=>{
    if (!allowed(r)) return false
    if(textMode && !term)return true
    if(!textMode && !searchedTags.size) return dateQuery ? r.date.startsWith(query) : r.search.includes(query)
    const where = matchLocation(r)
    if (!where) return false
    if (inRange(r)) {
      totals.any++
      if (where!=='body') totals.heading++
      if (where!=='heading') totals.body++
    }
    return field==='any' || where==='both' || where===field
  })
  for(const tab of get('fields').children) {
    const key = tab.dataset.field
    tab.setAttribute('aria-pressed',String(field===key))
    tab.querySelector('span').textContent=count(totals[key])
  }
  const selected = new Set(direct)
  added.clear()
  if (query || topic) for (const row of direct) {
    for(const [id,ref] of row.refs) {
      const other = catalog.get(id)
      if (ref.out && !selected.has(other) && allowed(other)) added.add(id)
    }
  }
  const include = get('expand')
  const extra = Array.from(added,id=>catalog.get(id))
  const visibleExtra = extra.filter(inRange).length
  include.disabled = !visibleExtra && !include.checked
  get('coverage').querySelector('span').textContent = textMode?'About this text':scope || include.checked || !topic && !query
    ? 'Few references after 1976' : 'Sparse topic tags in 1992–95'
  const hits = include.checked ? direct.concat(extra) : direct
  get('extra').textContent = '+'+count(visibleExtra)
  const resolved = searchedTags.size===1 ? [...searchedTags][0] : ''
  get('term').textContent = resolved || (raw?'“'+raw+'”':textMode?'Cabinet minutes':'All agenda items')
  get('term').title = get('term').textContent
  get('summary').textContent = label(hits.length,'item')+(year?' across all years':' by year')
  drawYears(hits,added,year,through)
  highlightTopic()
  filtered = hits.filter(inRange).sort(sorts[get('order').value])
  get('matches').textContent = label(filtered.length,'agenda item')
  get('export').disabled = !filtered.length
  for(const id of ['body','scope','year','through']) get(id).parentNode.classList.toggle('active',!!get(id).value)
  renderResults(state?.shown,state?.top)
  read(preferred || filtered[0])
  const more = get('record').querySelector('.more-tags')
  if (more && state?.showTopics) more.open = true
  if (!originId && current) originId = current.id
  listTop = get('results').scrollTop
  if (preferred && (state?.detail ?? true)) get('workspace').classList.add('detail')
  get('reading').scrollTop = state?.readingTop ?? 0
  if (state) window.scrollTo(0,state.pageTop ?? 0)
  remember()
}

function download() {
  const rows = [['date','match','topics','type','position','item_id','source_url','heading_topics','body_topics','matched_topics','matched_in']]
  if(textMode) rows[0]=['date','match','type','position','item_id','source_url','heading','status','matched_in']
  for(const r of filtered) {
    const cited = added.has(r.id)
    if(textMode){
      rows.push([r.date,cited?'cited':'direct',r.kind,r.position,r.id,itemUrl(r),
        (r.title||'').replaceAll('\n',' '),r.status,cited?'':textLocation(r)])
      continue
    }
    const matches = cited ? [] : r.tags.filter(t=>searchedTags.has(t))
    rows.push([r.date,cited?'cited':'direct',r.tags.join(' | '),r.kind,r.position,r.id,itemUrl(r),
      r.heading.join(' | '),r.body.join(' | '),matches.join(' | '),cited?'':matchLocation(r)])
  }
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
  for (const y of years) {
    get('year').add(new Option(y,y))
    get('through').add(new Option('To '+y,y))
  }
  for (const id of ['year','through','body','scope','expand']) get(id).onchange = ()=>refresh()
  for (const tab of get('fields').children) tab.onclick=()=>{
    field=tab.dataset.field
    refresh()
  }
  get('order').onchange = ()=>{
    filtered.sort(sorts[get('order').value])
    renderResults(shown)
    remember()
  }
  get('query').oninput = ()=>{
    topic = ''
    field = 'any'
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
  for (const [id,date,kind,position,heading,body] of data.items) {
    const tags=[...new Set([...heading,...body])]
    const item = {id,date,kind,position,tags,heading,body,year:+date.slice(0,4),meeting:id.split('#')[0],
      search:normalize([date,id].join(' ')),refs:new Map()}
    catalog.set(id,item)
    for (const t of tags) topics.get(t).push(item)
  }
  connect(catalog,data.links)
  all = Array.from(catalog.values())
  configure()
}
function connect(map,links) {
  for(const [a,b,n] of links) {
    const source = map.get(a), target = map.get(b)
    if (!source.refs.has(b)) source.refs.set(b,{})
    if (!target.refs.has(a)) target.refs.set(a,{})
    source.refs.get(b).out = n
    target.refs.get(a).incoming = n
    source.citing = true
    target.cited = true
  }
}
start().catch(e=>{
  get('status').hidden=false
  get('status').textContent='The index could not open. Use a current browser with gzip support.'
  console.error(e)
})
