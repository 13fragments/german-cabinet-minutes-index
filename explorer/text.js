// Load the independent text edition only when the reader requests it.
const topicCatalog=catalog
let textCatalog, loading, textMode=false, term='', activeLoad=0
let foldedQuery=''
const textLocation=r=>{
  if(!foldedQuery) return ''
  const h=r.foldedTitle.includes(foldedQuery), b=r.foldedText.includes(foldedQuery)
  return h && b?'both':h?'heading':b?'body':''
}

async function part(file,sha) {
  const block=get(file)
  let bytes
  if (block) {
    const raw=atob(block.textContent)
    bytes=new Uint8Array(raw.length)
    for(let i=0;i<raw.length;i++) bytes[i]=raw.charCodeAt(i)
  } else {
    const response=await fetch('./'+file)
    if(!response.ok) throw Error('Download failed')
    bytes=new Uint8Array(await response.arrayBuffer())
  }
  const hash=await crypto.subtle.digest('SHA-256',bytes)
  if(Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')!==sha) throw Error('File mismatch')
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  return new Response(stream).json()
}
async function loadMinutes(){
  const manifest=JSON.parse(get('volumes').textContent)
  const segments=await Promise.all(manifest.map(([file,sha])=>part(file,sha)))
  const map=new Map()
  for (const {items} of segments) for (const [id,date,kind,position,title,text,status,flags] of items) {
    const index=topicCatalog.get(id)
    const row={id,date,kind,position,title,text,status,flags,
      meeting:id.split('#')[0],year:+date.slice(0,4),refs:new Map(),
      foldedTitle:(title||'').toLowerCase(),foldedText:(text||'').toLowerCase(),
      heading:index?.heading||[],body:index?.body||[],tags:index?.tags||[]}
    map.set(id,row)
  }
  if(map.size!==23220)throw Error('Missing items')
  for(const segment of segments) connect(map,segment.links)
  return map
}
function changeMode(text) {
  textMode=text
  catalog=text?textCatalog:topicCatalog
  all=Array.from(catalog.values())
  document.body.classList.toggle('minutes',text)
  get('index-mode').setAttribute('aria-pressed',String(!text))
  get('text-mode').setAttribute('aria-pressed',String(text))
  const query=get('query')
  query.placeholder=text?'Find words in the German minutes':'Topic, date or item ID'
  query.setAttribute('aria-label',query.placeholder)
  get('dataset-link').href='https://huggingface.co/datasets/13fragments/german-cabinet-minutes'+(text?'':'-index')
  get('fields').setAttribute('aria-label',text?'Where the text matched':'Where the topic matched')
}
function switchSearch(text,row=null) {
  if(get('query').disabled){
    if(!text){history.replaceState(null,'','#');restore()}
    return
  }
  if(text===textMode)return
  remember()
  const params=new URLSearchParams()
  if(row) params.set('id',row.id)
  else if(text) params.set('q',get('query').value||topic||'')
  history.pushState(null,'',text?'#text?'+params:'#')
  restore()
}
async function openEdition() {
  const id=++activeLoad
  const status=get('status')
  status.hidden=false
  status.textContent='Opening the German text, 1949–1995…'
  get('workspace').hidden=true
  get('query').disabled=true
  get('text-mode').setAttribute('aria-pressed','true')
  get('index-mode').setAttribute('aria-pressed','false')
  if(!globalThis.crypto?.subtle){
    status.textContent='Verifying the minutes requires HTTPS, localhost or the offline file. Select Index to return.'
    return
  }
  try {
    loading??=loadMinutes()
    textCatalog=await loading
    if(id===activeLoad)restore()
  } catch {
    loading=null
    if(id!==activeLoad)return
    status.replaceChildren(node('span','','The minutes could not load. Check the connection or use the offline edition.'),
      button('cite',openEdition,'Try again'),button('cite',()=>{history.replaceState(null,'','#');restore()},'Return to the index'))
  }
}
function textAddress(){
  const params=new URLSearchParams()
  for(const [name,value] of [['q',get('query').value],['from',get('year').value],
    ['to',get('through').value],['body',get('body').value],['scope',get('scope').value],
    ['field',field==='any'?'':field],['order',get('order').value],['expand',get('expand').checked?'1':'']]) {
    if(value)params.set(name,value)
  }
  if (current && get('workspace').classList.contains('detail'))params.set('id',current.id)
  return '#text?'+params
}
function textState(p) {
  const option=(id,key,fallback='')=>Array.from(get(id).options).find(o=>o.value===p.get(key))?.value??fallback
  return {query:(p.get('q')||'').slice(0,240),topic:'',field:['body','heading'].includes(p.get('field'))?p.get('field'):'any',
    year:option('year','from'),through:option('through','to'),body:option('body','body'),scope:option('scope','scope'),
    order:option('order','order','oldest'),expand:p.get('expand')==='1',detail:catalog.has(p.get('id'))}
}
function highlight(target,text) {
  target.lang='de'
  if(!term) { target.textContent=text; return }
  let offset=0
  const lower=text.toLowerCase()
  for(let n=0;n<150;n++){
    const at=lower.indexOf(foldedQuery,offset)
    if(at<0)break
    target.append(text.slice(offset,at),node('mark','',text.slice(at,at+term.length)))
    offset=at+term.length
  }
  target.append(text.slice(offset))
}
function fragment(row) {
  const t=row.text
  if(!t)return ''
  const at=term?row.foldedText.indexOf(foldedQuery):-1
  const start=Math.max(0,at-46), end=Math.min(t.length,Math.max(145,at+term.length+74))
  return (start?'…':'')+t.slice(start,end)+(end<t.length?'…':'')
}
function showTitle(title,row) {
  const heading=node('span','item-heading')
  if(row.title)highlight(heading,row.title)
  else heading.textContent=row.status==='source_only'?'Source link only':'Untitled item'
  title.append(heading)
  if(row.text && term && row.foldedText.includes(foldedQuery)){
    const line=node('span','excerpt')
    highlight(line,fragment(row))
    title.append(line)
  }
}
function transcript(row) {
  const box=node('section','transcript')
  const heading=node('h3')
  if(row.title)highlight(heading,row.title)
  else heading.textContent=row.status==='source_only'?'Source link only':'Heading unavailable'
  box.append(heading)
  const details=[]
  if(row.status==='partial')details.push('Some content is omitted. […] marks cuts within the text.')
  if(row.status==='source_only')details.push('Text excluded from this edition. See the Bundesarchiv record.')
  if(row.flags.includes('empty_body'))details.push('The source has no agenda body.')
  if(row.flags.includes('date_conflict'))details.push('The XML date differs from the filename. We use the XML date.')
  if(details.length)box.append(node('p','edition-note',details.join(' ')))
  if(row.text){
    const body=node('div','prose')
    highlight(body,row.text)
    const hit=body.querySelector('mark')
    if(hit)box.append(button('jump',()=>hit.scrollIntoView({block:'center'}),'First match ↓'))
    box.append(body)
  }
  return box
}
get('index-mode').onclick=()=>switchSearch(false)
get('text-mode').onclick=()=>switchSearch(true)
