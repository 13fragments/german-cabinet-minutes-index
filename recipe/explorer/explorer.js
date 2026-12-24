'use strict'
const get = id => document.getElementById(id)
const element = (tag, text, cls) => {
  const node = document.createElement(tag)
  if (text !== null) node.textContent = text
  if (cls) node.className = cls
  return node
}
const button = (text, action, cls) => {
  const node = element('button', text, cls)
  node.addEventListener('click', action)
  return node
}
const count = n => n.toLocaleString('en-US')
const fmt = new Intl.DateTimeFormat('en-GB',{day:'2-digit',month:'short',year:'numeric',timeZone:'UTC'})
const readable = d => fmt.format(new Date(d))
const normalize = s => s.toLocaleLowerCase('de').replaceAll('ß','ss')
const yearRange = Array.from({length:47},(_,i) => String(1949+i))
const edition = 'https://kabinettsprotokolle.bundesarchiv.de/'
const narrow = () => matchMedia('(max-width:760px)').matches
const selectedYears = new Set([1949,1955,1960,1965,1970,1975,1980,1985,1990,1995])
function idFromHash() {
  try {
    return decodeURIComponent(location.hash.slice(1))
  } catch {
    return ''
  }
}
const displayTitle = r => r.title || (r.redacted ? 'Heading withheld' : 'Untitled item')
const titleOfBody = r => r.kind === 'committee' ? 'Committee' : 'Cabinet'
const catalog = new Map()
const extra = new Set()
let ordered = [], filtered = [], current, reverse = false, offset = 0
let indexMode = false

function openIndex(data) {
  get('guide').hidden = false
  get('scope-label').textContent = 'Links'
  get('scope').replaceChildren(new Option('All items','title'),new Option('Linked','linked'),
    new Option('Cites others','citing'),new Option('Cited by others','cited'))
  const input = get('query')
  input.placeholder = 'Search topics, dates or IDs'
  input.setAttribute('aria-label',input.placeholder)
  const list = element('datalist',null)
  list.id = 'topics'
  for (const tag of data.topics) list.append(new Option(tag,tag))
  input.after(list)
  input.setAttribute('list',list.id)
  document.querySelector('.examples button:last-child').textContent = 'Renten'
  get('limitations').textContent = 'The index contains source links and '+data.topics.length+
    ' policy tags. Rules match words and stems in available headings. A tag can miss a topic or give a false match. A blank tag list means no rule matched or the heading was unavailable. No archival prose is included.'
  for (const [id,date,kind,position,topics] of data.items) {
    const uid = id.split('#')[0]
    const title = topics.join(' · ')
    const fallback = 'Agenda item '+position
    catalog.set(id, {id,uid,date,kind,position,topics,title:title || fallback,
      meeting:(kind==='committee'?'Committee':'Cabinet')+' · '+readable(date),
      refs:new Map(),search:{title:normalize([title,date,id].join(' '))}})
  }
  const counts = new Map(data.topics.map(t=>[t,0]))
  let tagged = 0
  for (const row of catalog.values()) {
    if(row.topics.length) tagged++
    for (const tag of row.topics) counts.set(tag,counts.get(tag)+1)
  }
  get('tag-coverage').textContent = count(tagged)+' of '+count(catalog.size)+
    ' items have a tag. An item can have several. Select one to search all years.'
  for (const [name,n] of counts) {
    const b = button(name,()=>{
      get('directory').close()
      search(name)
    })
    b.append(element('span',count(n)))
    get('tag-list').append(b)
  }
  document.querySelector('.examples').append(button('All '+counts.size+' tags',()=>{
    get('directory').showModal()
  },'directory'))
}

async function start() {
  const raw = atob(get('archive').textContent.trim())
  const bytes = Uint8Array.from(raw, c => c.charCodeAt(0))
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  const data = await new Response(stream).json()
  get('archive').remove()
  indexMode = !Array.isArray(data)
  get('mode').textContent = indexMode ? 'Reference index' : 'Private preview'
  if(indexMode) openIndex(data)
  else openMinutes(data)
  const links = indexMode ? data.links : data[2]
  connect(links)
  configure(links.length)
}

function openMinutes([meetings,items]) {
  for (const [id,title,text,position,hidden,redacted,notes] of items) {
    const uid = id.split('#')[0]
    const [date,meeting,kind,cabinet,shelf,committee,people] = meetings[uid]
    const names = people.map(([name])=>name).join(' ')
    catalog.set(id, {id,uid,title,text,position,hidden,redacted,notes,date,meeting,kind,
      cabinet,shelf,committee,people,refs:new Map(),
      search:{title:normalize(title), text:normalize(text),people:normalize(names),
        notes:normalize(notes.map(n=>n[1]).join(' '))}})
  }
}

function connect(links) {
  for(const [a,b,n,notes] of links) {
    const source = catalog.get(a), target = catalog.get(b)
    if (!source.refs.has(b)) source.refs.set(b,{})
    if (!target.refs.has(a)) target.refs.set(a,{})
    Object.assign(source.refs.get(b),{out:n,notes})
    target.refs.get(a).incoming = n
    source.citing = true
    target.cited = true
  }
}

function configure(linkCount) {
  ordered = Array.from(catalog.values()).sort((a,b) => a.date.localeCompare(b.date) ||
    a.uid.localeCompare(b.uid) || a.position-b.position)
  get('coverage').textContent = count(new Set(ordered.map(r=>r.uid)).size)+' meetings · '+count(ordered.length)+
    ' agenda items · '+count(linkCount)+' directed references'
  for(const year of yearRange) get('year').add(new Option(year,year))
  for(const name of ['year','body','scope']) get(name).onchange = () => update()
  get('expand').onchange = () => update(current)
  get('export').onclick = download
  get('query').oninput = () => update()
  get('reset').onclick = () => search('')
  get('about').onclick = () => get('info').showModal()
  get('sort').onclick = () => {
    reverse = !reverse
    get('sort').textContent = reverse ? 'Newest first ↑' : 'Oldest first ↓'
    filtered.reverse()
    if (filtered.length) renderResults(offset)
    history.replaceState(viewState(),'')
  }
  document.querySelectorAll('.examples button:not(.directory)').forEach(b=>b.onclick=()=>search(b.textContent))
  get('status').hidden = true
  get('workspace').hidden = false
  restoreView()
  addEventListener('popstate',restoreView)
}

function viewState() {
  return {
    query:get('query').value, scope:get('scope').value, year:get('year').value,
    body:get('body').value, expand:get('expand').checked, reverse, offset,
    scrollTop:get('results').scrollTop
  }
}

function restoreView() {
  const item = catalog.get(idFromHash())
  const state = history.state
  get('query').value = state?.query ?? (item ? '' : 'Schuman')
  get('scope').value = state?.scope ?? 'title'
  get('year').value = state?.year ?? ''
  get('body').value = state?.body ?? ''
  get('expand').checked = state?.expand ?? false
  reverse = state?.reverse ?? false
  get('sort').textContent = reverse ? 'Newest first ↑' : 'Oldest first ↓'
  update(item,state)
}

function search(term) {
  get('expand').checked = false
  get('query').value = term
  get('year').value = ''
  get('body').value = ''
  get('scope').value = 'title'
  update()
}
function download() {
  function field(text) {
    const raw = String(text || '')
    const safe = /^\s*[=+@-]/.test(raw) ? "'"+raw : raw
    return '"'+safe.replaceAll('"','""')+'"'
  }
  const rows = [indexMode ? ['date','match','topics','type','position','item_id','source_url'] :
    ['date','match','heading','meeting','cabinet','shelfmark','source_url']]
  for (const r of filtered) rows.push([r.date,extra.has(r.id)?'cited':'direct',
    ...(indexMode ? [r.topics.join(' | '),r.kind,r.position,r.id] : [r.title,r.meeting,r.cabinet,r.shelf]),
    edition+'protokoll/'+r.id])
  const content = rows.map(row=>row.map(field).join(',')).join('\r\n')
  const a = element('a',null)
  a.href = URL.createObjectURL(new Blob(['\uFEFF',content],{type:'text/csv;charset=utf-8'}))
  a.download = 'cabinet-citations.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
function update(preferred, restored) {
  const query = normalize(get('query').value.trim())
  const scope = get('scope').value, body = get('body').value, year = get('year').value
  const inScope = r => (!body||r.kind===body) &&
    (!indexMode || scope==='title' || (scope==='linked' ? r.refs.size : r[scope]))
  const direct = ordered.filter(r=>inScope(r) && (!query||r.search[indexMode?'title':scope].includes(query)))
  const matched = new Set(direct.map(r=>r.id))
  extra.clear()
  if(query) for(const row of direct) {
    for (const [id,rel] of row.refs) {
      if(rel.out && !matched.has(id) && inScope(catalog.get(id))) extra.add(id)
    }
  }
  const used = key => !year || catalog.get(key).date.startsWith(year)
  get('extra').textContent = '+' + count(Array.from(extra).filter(used).length)
  const hits = get('expand').checked ? ordered.filter(r=>matched.has(r.id)||extra.has(r.id)) : direct
  histogram(hits,year)
  document.querySelectorAll('.examples button').forEach(b=>b.classList.toggle('on',query===normalize(b.textContent)))
  filtered = year ? hits.filter(r=>r.date.startsWith(year)) : hits
  if(reverse) filtered.reverse()
  get('export').disabled = !filtered.length
  get('matches').textContent = count(filtered.length)+' '+(filtered.length===1?'item':'items')
  renderResults(restored?.offset,restored?.scrollTop)
  if (!filtered.length) {
    current = null
    get('reading').replaceChildren(element('p','Try another term or clear the filters.','empty'))
    get('results').append(element('p','No matching agenda items.','empty'))
    history.replaceState(viewState(),'','#')
    return
  }
  const first = ((restored || filtered.includes(preferred)) && preferred) ||
    filtered.find(r=>matched.has(r.id) && r.refs.size && (indexMode||r.text)) || filtered[0]
  read(first,false)
  history.replaceState(viewState(),'','#'+encodeURIComponent(first.id))
}
function histogram(rows, selected) {
  const years = get('years')
  years.replaceChildren()
  const counts = {}, related = {}
  for(const r of rows) {
    const year = r.date.slice(0,4)
    counts[year] = (counts[year] || 0)+1
    if(extra.has(r.id)) related[year] = (related[year] || 0)+1
  }
  const peak = Math.max(1,...Object.values(counts))
  for(const date of yearRange) {
    const n = counts[date] || 0
    const node = button(null,()=>{
      get('year').value = selected===date?'':date
      update()
    })
    node.setAttribute('aria-label',date+' · '+count(n)+' items')
    node.setAttribute('aria-pressed',String(selected===date))
    if(!n) node.classList.add('zero')
    if(date===selected) node.classList.add('chosen')
    if(Number(date)%10===5 && date!=='1995') node.classList.add('minor')
    const bar = element('i',null)
    bar.style.height = (n/peak*100)+'%'
    if(related[date]) {
      const top = element('span',null)
      top.style.height = (related[date]/n*100)+'%'
      bar.append(top)
    }
    node.append(bar)
    if(selectedYears.has(Number(date))) node.append(element('small',date))
    years.append(node)
  }
}
function renderResults(limit = 0, scrollTop = 0) {
  get('results').replaceChildren()
  offset = 0
  do { appendResults() } while (offset < limit && offset < filtered.length)
  get('results').scrollTop = scrollTop
}
function appendResults() {
  const list = get('results')
  list.querySelector('.more')?.remove()
  const batch = filtered.slice(offset,offset+70)
  for(const row of batch) {
    const node = button(null,()=>navigate(row),'result')
    node.dataset.key = row.id
    markSelection(node)
    if(extra.has(row.id)) node.classList.add('related')
    const top = element('span',null,'date')
    top.append(element('span',readable(row.date)),element('span',(extra.has(row.id)?'Cited · ':'')+titleOfBody(row)))
    const title = element('strong',displayTitle(row))
    title.lang = 'de'
    const detail = indexMode ? 'Item '+row.position : row.cabinet
    node.append(top,title,element('span',detail+' · '+row.refs.size+' linked','muted'))
    list.append(node)
  }
  offset += batch.length
  if (offset<filtered.length) list.append(button('Show more items',()=>{
    appendResults()
    history.replaceState(viewState(),'')
  },'more'))
}
function navigate(row) {
  if(row !== current) {
    const state = viewState()
    history.replaceState(state,'')
    history.pushState(state,'','#'+encodeURIComponent(row.id))
  }
  read(row,true)
}
function markSelection(node) {
  const selected = node.dataset.key===current?.id
  node.classList.toggle('selected',selected)
  node.setAttribute('aria-current',String(selected))
}
function read(row, scroll) {
  current = row
  document.querySelectorAll('.result').forEach(markSelection)
  const pane = get('reading')
  pane.replaceChildren()
  const meta = element('div',null,'meta')
  meta.append(element('span',readable(row.date)+'   /   '+titleOfBody(row)+'   /   Item '+row.position,'eyebrow'))
  const actions = element('div',null,'actions')
  const original = element('a','Original ↗')
  original.id = 'original'
  original.href = edition+'protokoll/'+row.id
  original.target = '_blank'
  original.rel = 'noopener'
  const details = element('p',null)
  details.id='details'
  details.hidden=true
  const cite = button('Cite',()=>{
    details.hidden = !details.hidden
    cite.textContent = details.hidden?'Cite':'Hide citation'
    details.textContent = 'Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, '+
      row.meeting+', '+(indexMode ? 'item '+row.position : displayTitle(row)+', '+row.shelf)+'. '+original.href+
      ' (Stand des Datenexports: 23.12.2026).\nDerived dataset by 13fragments.'
  })
  actions.append(cite,original)
  meta.append(actions)
  const title = element('h2',displayTitle(row))
  title.lang='de'
  if(indexMode) {
    pane.append(meta,title,element('p',row.topics.length?'Policy tags from the heading':'No policy tag assigned','sub'),details)
    const refs = Array.from(row.refs,([id,relation])=>({date:catalog.get(id).date,...relation}))
    const counts = element('dl',null,'counts')
    for (const [label,total] of [
      ['Earlier items cited',refs.filter(r=>r.out && r.date<row.date).length],
      ['Same day or later',refs.filter(r=>r.out && r.date>=row.date).length],
      ['Items citing this one',refs.filter(r=>r.incoming).length]]) {
      const metric = element('div',null)
      metric.append(element('dt',label),element('dd',count(total)))
      counts.append(metric)
    }
    pane.append(counts,references(row),element('p','Choose Original to read the item at the Bundesarchiv. Tags describe possible topics.','muted'))
    if(scroll && (narrow() || pane.getBoundingClientRect().top < 0)) pane.scrollIntoView({block:'start'})
    return
  }
  pane.append(meta,title,element('p',row.meeting,'sub'),
    element('p',[row.cabinet,row.committee,row.shelf].filter(Boolean).join(' · '),'sub'),details)
  pane.append(references(row))
  const tabs = element('div',null,'tablist')
  const content = element('div',null)
  content.id = 'content'
  const views = ['Minutes','Notes ('+row.notes.length+')','Officials ('+row.people.length+')']
  const tab = i=>{
    content.replaceChildren()
    Array.from(tabs.children).forEach((b,j)=>{
      b.classList.toggle('active',i===j)
      b.setAttribute('aria-pressed',String(i===j))
    })
    if (!i) {
      const p = element('p',row.text || (row.hidden ? 'This passage is withheld from the preview.' : 'No body text for this item.'), row.text?'':'muted')
      p.lang=row.text?'de':'en'
      content.append(p)
    } else if (i===1) {
      if(!row.notes.length) content.append(element('p','No notes attached to this item.','muted'))
      for (const [type,value] of row.notes) {
        content.append(element('span',(type||'note').replaceAll('_',' '),'eyebrow'))
        const note = element('p',value==='[…]'?'Note withheld from this preview.':value,'note')
        note.lang='de'
        content.append(note)
      }
    } else {
      content.append(element('p','Chancellors and ministers listed for the meeting. Attendance does not establish who spoke.','muted'))
      const list = element('ul',null)
      for (const [name,role] of row.people) list.append(element('li',name+' · '+role))
      content.append(list)
    }
  }
  views.forEach((v,i)=>tabs.append(button(v,()=>tab(i))))
  pane.append(tabs,content)
  tab(0)
  if(scroll && (narrow() || pane.getBoundingClientRect().top < 0)) pane.scrollIntoView({block:'start'})
}
function references(row) {
  const box = element('section',null,'references')
  const h = element('h3','Linked discussions')
  h.append(element('span',String(row.refs.size),'count'))
  box.append(h)
  const links = element('div',null)
  links.id = 'connections'
  const connected = Array.from(row.refs.keys()).map(key=>catalog.get(key))
  connected.sort((a,b)=>a.date.localeCompare(b.date))
  if (!connected.length) {
    box.append(element('p',row.date>='1977'?'Few editorial links are available after 1976.':'No links to other included agenda items.','muted'))
  }
  for(const next of connected) {
    const rel = row.refs.get(next.id)
    const b = button(null,()=>navigate(next),'connection')
    const both = rel.out && rel.incoming
    const label = both?'Mutual':rel.out?'Cites':'Cited by'
    b.append(element('b',both?'↔':rel.out?'→':'←'),element('time',readable(next.date)),
      element('span',indexMode && next.topics.length ? displayTitle(next)+' · Item '+next.position : displayTitle(next)),element('span',label))
    links.append(b)
  }
  box.append(links)
  return box
}
start().catch(e=>{
  get('status').hidden=false
  get('status').textContent='Could not open the data. Use a current browser with gzip support.'
  console.error(e)
})
