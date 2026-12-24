const calendar = new Intl.DateTimeFormat('en-GB',{day:'2-digit',month:'short',year:'numeric',timeZone:'UTC'})
const longCalendar = new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'})
const shortDate = item=>calendar.format(new Date(item.date))
const longDate = item=>longCalendar.format(new Date(item.date))
const bodyName = item=>item.kind==='committee'?'Committee':'Cabinet'
const itemName = item=>'Item '+item.position
const itemUrl = item=>'https://kabinettsprotokolle.bundesarchiv.de/protokoll/'+item.id
const chronological = (a,b)=>a.date.localeCompare(b.date) || a.meeting.localeCompare(b.meeting) || a.position-b.position
const directionName = rel=>rel.out && rel.incoming?'mutual':rel.out?'outgoing':'incoming'
const names = {outgoing:'Cites',incoming:'Cited by',mutual:'Mutual'}

function cite(row) {
  get('details').textContent = 'Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, '+
    bodyName(row)+', '+longDate(row)+', item '+row.position+'. '+itemUrl(row)+
    ' (Stand des Datenexports: 23.12.2026).\nReference index by 13fragments.'
  get('copy-status').textContent = ''
  get('citation').showModal()
}
get('copy-citation').onclick = async ()=>{
  const details = get('details')
  try {
    await navigator.clipboard.writeText(details.textContent)
    get('copy-status').textContent = 'Copied'
  } catch {
    const range = document.createRange()
    range.selectNodeContents(details)
    const selection = window.getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
    get('copy-status').textContent = 'Copy the selected text.'
  }
}

function result(row,added) {
  const b = button('result',()=>navigate(row,true))
  b.dataset.key = row.id
  b.setAttribute('aria-current',String(current===row))
  const line = node('span','item-line')
  const date = node('time','',shortDate(row))
  date.dateTime = row.date
  line.append(date)
  if (added) line.append(node('span','added-label','Cited'))
  else if (searchedTags.size || term) line.append(node('span','match-source',matchLocation(row)))
  const info = node('span','item-info',bodyName(row)+' · '+itemName(row))
  const other = searchedTags.size>1 && !added
    ? row.tags.filter(t=>searchedTags.has(t))
    : row.tags.filter(t=>!searchedTags.has(t))
  if (other.length) info.append(node('span','other',' · '+other.join(', ')))
  const title = node('span','item-name')
  title.append(line)
  if(textMode)showTitle(title,row)
  else title.append(info)
  const number = node('span','link-total',count(row.refs.size))
  number.prepend(icon('linked'))
  number.setAttribute('aria-label',label(row.refs.size,'linked item'))
  b.append(title,number,icon('arrow'))
  return b
}

function connections(row) {
  const section = node('section','references')
  const title = node('h3','','Linked discussions')
  title.append(node('span','',count(row.refs.size)))
  const heading = node('div','ref-heading')
  heading.append(title)
  section.append(heading)
  if (!row.refs.size) {
    section.append(node('p','muted',row.year>1976?
      'No linked discussions. Editorial references are scarce after 1976.':
      'No references to or from another indexed discussion.'))
    return section
  }
  const links = Array.from(row.refs.keys(),id=>catalog.get(id)).sort(chronological)
  const entries = new Map()
  const totals = {outgoing:0,incoming:0,mutual:0}
  const list = node('div','connections')
  for (const item of links) {
    const entry = button('connection',()=>navigate(item))
    const relation = row.refs.get(item.id)
    const type = directionName(relation)
    totals[type]++
    const direction = node('span','direction '+type,names[type])
    direction.prepend(icon(type==='mutual'?'both':relation.out?'arrow':'back'))
    const first = item.tags.slice(0,3).join(' · ')
    const rest = item.tags.length>3 ? ' +'+(item.tags.length-3) : ''
    const text = node('span','ref-title',textMode?item.title||bodyName(item):first+rest || bodyName(item))
    const itemText = ' · '+itemName(item)
    text.append(node('span','',itemText))
    entry.append(node('time','',shortDate(item)),text,direction)
    list.append(entry)
    entries.set(item.id,entry)
  }
  if (links.length>1) {
    const legend = node('div','legend')
    for (const [type,n] of Object.entries(totals)) {
      if (n) legend.append(node('span',type,names[type]+' '+n))
    }
    heading.append(legend)
    section.append(drawArcs(row,links,entries))
  }
  section.append(list)
  return section
}

function read(row) {
  current = row
  for (const b of get('results').querySelectorAll('.result')) {
    b.setAttribute('aria-current',String(b.dataset.key===row?.id))
  }
  const pane = get('record')
  pane.replaceChildren()
  get('reading').scrollTop = 0
  if (!row) {
    pane.append(node('p','empty','Choose another topic or reset the filters to see agenda items.'))
    return
  }
  if (!filtered.includes(row)) {
    const note = node('div','outside','Linked item outside the results')
    if(filtered.length)note.append(button('',()=>navigate(filtered[0],true),'First result'))
    pane.append(note)
  }
  const head = node('div','record-head')
  const identity = node('div','identity')
  identity.append(node('div','meta',bodyName(row)+' meeting  /  Agenda item '+row.position))
  identity.append(node('h2','',longDate(row)))
  const actions = node('div','actions')
  const original = node('a','primary','Bundesarchiv')
  original.append(icon('out'))
  original.id = 'original'
  original.href = itemUrl(row)
  original.target = '_blank'
  original.rel = 'noopener'
  original.title = 'Read the original minutes at the Bundesarchiv'
  const citeButton = button('cite',()=>cite(row),'Cite')
  citeButton.prepend(icon('copy'))
  actions.append(citeButton,original)
  head.append(identity,actions)
  pane.append(head)
  if(textMode){
    pane.append(transcript(row),connections(row))
    return
  }
  const open=button('read-text',()=>switchSearch(true,row),'Read full text')
  open.id='read-text'
  open.append(icon('arrow'))
  pane.append(open)
  if (!row.tags.length) pane.append(node('p','muted tags','No topic assigned'))
  const primary = row.tags.filter(t=>searchedTags.has(t))
  const secondary = node('details','more-tags')
  const collapse = row.tags.length>6 && primary.length>0 && primary.length<row.tags.length
  if (collapse) secondary.append(node('summary','',count(row.tags.length-primary.length)+' other topics'))
  for (const [key,label] of [['heading','Heading'],['body','Body'],['both','Both']]) {
    const names = row.tags.filter(t=>locationOf(row,t)===key)
    if (!names.length) continue
    const line = node('div','tags')
    const more = node('div','tags')
    line.append(node('span','source-label',label))
    more.append(node('span','source-label',label))
    for (const t of names) {
      const tag = button('',()=>chooseTopic(t),t)
      tag.lang = 'de'
      if (searchedTags.has(t)) tag.classList.add('match-tag')
      if (collapse && !searchedTags.has(t)) more.append(tag)
      else line.append(tag)
    }
    if (line.childElementCount>1) pane.append(line)
    if (more.childElementCount>1) secondary.append(more)
  }
  if (collapse) pane.append(secondary)
  pane.append(connections(row))
}
