const API_BASE = '' // same origin

let ideasCache = []
let currentFilter = 'All'
let editingId = null

async function api(path, opts={}){
  const res = await fetch(API_BASE + path, opts)
  if (!res.ok){
    const t = await res.text()
    throw new Error(`${res.status} ${res.statusText}: ${t}`)
  }
  const ct = res.headers.get('content-type') || ''
  // handle no-content
  if (res.status === 204) return null
  if (ct.includes('application/json')) return res.json()
  // try to parse text body as JSON if possible
  const txt = await res.text()
  if (!txt) return null
  try{ return JSON.parse(txt) }catch(e){ return txt }
}

// small UI helpers: element creation
function el(tag, attrs={}, ...children){
  const e = document.createElement(tag)
  Object.entries(attrs).forEach(([k,v]) => { if (k === 'onclick') e.addEventListener('click', v); else if (k === 'class') e.className = v; else e.setAttribute(k,v) })
  children.flat().forEach(c => { e.append(typeof c === 'string' ? document.createTextNode(c) : c) })
  return e
}

// Spinner and toast utilities
function showSpinner(){
  const s = document.getElementById('spinner')
  if (s) { s.style.display = 'flex'; s.setAttribute('aria-hidden','false') }
}
function hideSpinner(){
  const s = document.getElementById('spinner')
  if (s) { s.style.display = 'none'; s.setAttribute('aria-hidden','true') }
}
function showToast(msg, timeout=3500){
  const wrap = document.getElementById('toasts')
  if (!wrap) return
  const t = document.createElement('div')
  t.className = 'toast'
  t.textContent = msg
  wrap.appendChild(t)
  setTimeout(()=>{ t.style.opacity = '0'; setTimeout(()=>t.remove(),300) }, timeout)
}

// debounce helper
function debounce(fn, wait=300){
  let t
  return (...args)=>{ clearTimeout(t); t = setTimeout(()=>fn(...args), wait) }
}

// Update the priority <select> options based on total number of ideas.
// We create options 1..(total + 1) so a new idea can be placed at the end.
function updatePriorityOptions(total, selectId='priority', selectedValue=null){
  const sel = document.getElementById(selectId)
  if (!sel) return
  // Clear existing options
  sel.innerHTML = ''
  const max = Math.max(1, (Number(total) || 0) + 1)
  for (let i = 1; i <= max; i++){
    const opt = document.createElement('option')
    opt.value = String(i)
    opt.textContent = String(i)
    if (selectedValue !== null){
      if (String(i) === String(selectedValue)) opt.selected = true
    } else if (i === max) {
      opt.selected = true // default to end
    }
    sel.appendChild(opt)
  }
}

function renderCard(item){
  const tags = (item.tags || []).map(t=> el('span',{class:'chip'}, t))
  const card = el('div',{class:'card', 'data-id': item.id},
    el('div',{style:'display:flex;justify-content:space-between;align-items:center'},
       el('div',{},
         el('strong',{}, item.title || '(no title)'),
         el('div',{class:'meta', style:'font-size:0.8rem;margin-left:8px;display:inline-block'}, `prio:${item.priority || 3}`)
       ),
       el('div',{},
         el('button',{onclick:()=>openEditModal(item), class:'btn secondary', title:'Edit idea'},'Edit')
       )
    ),
    el('div',{class:'meta'}, item.description || ''),
    el('div',{}, tags),
    el('div',{class:'actions'},
       el('button',{onclick:()=>move(item.id,'Backlog'), class:'btn'},'Backlog'),
       el('button',{onclick:()=>move(item.id,'In Progress'), class:'btn'},'In Progress'),
       el('button',{onclick:()=>move(item.id,'Done'), class:'btn'},'Done'),
       el('button',{onclick:()=>remove(item.id), class:'btn secondary'},'Delete')
    )
  )
  return card
}

function renderBoard(data){
  const stagesToShow = ['Backlog','In Progress','Done']
  stagesToShow.forEach(s=>{
    const container = document.getElementById('col-'+s)
    if (container) container.innerHTML = ''
  })

  const filtered = data.filter(i=> currentFilter === 'All' || (i.stage || 'Backlog') === currentFilter)
  const counts = { 'Backlog':0, 'In Progress':0, 'Done':0 }

  filtered.forEach(i=>{
    const stage = i.stage || 'Backlog'
    counts[stage] = (counts[stage] || 0) + 1
    const container = document.getElementById('col-'+ stage)
    if (container) container.appendChild(renderCard(i))
  })

  stagesToShow.forEach(k=>{
    const ce = document.getElementById('count-'+k)
    if (ce) ce.textContent = counts[k] ? `(${counts[k]})` : ''
    const list = document.getElementById('col-'+k)
    if (list && list.children.length === 0) list.innerHTML = '<div class="empty">No ideas</div>'
  })

  // Update dynamic priority select based on number of ideas (allow placing new idea at end)
  updatePriorityOptions(data.length, 'priority')
}

async function load(){
  showSpinner()
  try{
    const raw = await api('/ideas')
    let ideas = raw
    // normalize API response to an array
    if (!ideas) {
      ideas = []
    } else if (!Array.isArray(ideas)) {
      if (typeof ideas === 'string'){
        try{ ideas = JSON.parse(ideas) }catch(e){ console.warn('Could not parse /ideas text response as JSON:', ideas); ideas = [] }
      } else {
        if (Array.isArray(ideas.items)) ideas = ideas.items
        else if (Array.isArray(ideas.data)) ideas = ideas.data
        else { console.warn('Unexpected /ideas response shape', ideas); ideas = [] }
      }
    }

    ideasCache = ideas
    renderBoard(ideasCache)
    loadStats()
  }catch(e){
    console.error(e)
    const elStats = document.getElementById('stats')
    if (elStats) elStats.innerHTML = '<div style="color:#b91c1c">Error loading ideas: '+(e.message||e)+'</div>'
    showToast('Error loading ideas: '+(e.message||e))
  }finally{
    hideSpinner()
  }
}

async function create(e){
  e.preventDefault()
  const title = document.getElementById('title').value.trim()
  const description = document.getElementById('description').value.trim()
  const tags = document.getElementById('tags').value.split(',').map(s=>s.trim()).filter(Boolean)
  const stage = document.getElementById('stage').value
  const priority = parseInt(document.getElementById('priority').value || '1')
  if (!title) return showToast('Title required')
  try{
    showSpinner()
    await api('/ideas', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({title, description, tags, stage, priority})})
    document.getElementById('createForm').reset()
    await load()
    showToast('Idea created')
  }catch(err){
    showToast('Create failed: '+err.message)
  }finally{ hideSpinner() }
}

function openEditModal(item){
  editingId = item.id
  document.getElementById('edit-title').value = item.title || ''
  document.getElementById('edit-description').value = item.description || ''
  document.getElementById('edit-tags').value = (item.tags || []).join(', ')
  document.getElementById('edit-stage').value = item.stage || 'Backlog'
  updatePriorityOptions(ideasCache.length, 'edit-priority', item.priority || 3)
  const modal = document.getElementById('editModal')
  if (modal) modal.style.display = 'flex'
}

function closeEditModal(){
  const modal = document.getElementById('editModal')
  if (modal) modal.style.display = 'none'
  editingId = null
}

async function saveEdit(){
  if (!editingId) return
  const title = document.getElementById('edit-title').value.trim()
  const description = document.getElementById('edit-description').value.trim()
  const tags = document.getElementById('edit-tags').value.split(',').map(s=>s.trim()).filter(Boolean)
  const stage = document.getElementById('edit-stage').value
  const priority = parseInt(document.getElementById('edit-priority').value || '1', 10)

  const orig = ideasCache.find(i=> i.id === editingId) || {}
  const payload = {}
  if (title !== orig.title) payload.title = title
  if (description !== (orig.description||'')) payload.description = description
  if (stage !== (orig.stage || 'Backlog')) payload.stage = stage
  if (priority !== orig.priority) payload.priority = priority
  if (tags.join(',') !== (orig.tags||[]).join(',')) payload.tags = tags

  if (Object.keys(payload).length === 0){
    showToast('No changes')
    closeEditModal()
    return
  }

  try{
    showSpinner()
    await api(`/ideas/${editingId}`, {method:'PATCH', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)})
    await load()
    showToast('Idea updated')
  }catch(e){
    showToast('Update failed: '+e.message)
  }finally{
    hideSpinner()
    closeEditModal()
  }
}

async function move(id, stage){
  try{
    showSpinner()
    await api(`/ideas/${id}`, {method:'PATCH', headers:{'Content-Type':'application/json'}, body: JSON.stringify({stage})})
    await load()
    showToast('Moved')
  }catch(e){ showToast('Move failed: '+e.message) }finally{ hideSpinner() }
}

async function remove(id){
  if (!confirm('Delete this idea?')) return
  try{
    showSpinner()
    await api(`/ideas/${id}`, {method:'DELETE'})
    await load()
    showToast('Deleted')
  }catch(e){ showToast('Delete failed: '+e.message) }finally{ hideSpinner() }
}

async function search(){
  const q = document.getElementById('q').value.trim()
  if (!q) return load()
  showSpinner()
  try{
    const res = await api(`/search/?q=${encodeURIComponent(q)}&limit=20`)
    const hits = Array.isArray(res) ? res : []
    ideasCache = hits
    renderBoard(ideasCache)
    showToast(`${hits.length} results`)
  }catch(e){ showToast('Search failed: '+e.message) }finally{ hideSpinner() }
}

async function loadStats(){
  try{
    const stages = await api('/stats/stages')
    const tags = await api('/stats/top-tags?limit=5')
    const elStats = document.getElementById('stats')
    elStats.innerHTML = ''
    if (Array.isArray(stages) && stages.length){
      const list = el('ul',{})
      stages.forEach(s=> list.appendChild(el('li',{}, `${s.stage}: ${s.count}`)))
      elStats.appendChild(el('div',{}, 'Ideas by stage:'))
      elStats.appendChild(list)
    }
    if (Array.isArray(tags) && tags.length){
      const listTags = el('ul',{})
      tags.forEach(t=> listTags.appendChild(el('li',{}, `${t.tag} (${t.count})`)))
      elStats.appendChild(el('div',{}, 'Top tags:'))
      elStats.appendChild(listTags)
    }
  }catch(e){ console.warn('stats failed',e) }
}

// debounce the search while typing
const debouncedSearch = debounce(()=>search(), 400)

window.addEventListener('load', ()=>{
  document.getElementById('createForm').addEventListener('submit', create)
  document.getElementById('btnRefresh').addEventListener('click', load)
  document.getElementById('btnSearch').addEventListener('click', search)
  // enter to search from input
  const qEl = document.getElementById('q')
  qEl.addEventListener('keyup', (ev)=>{
    if (ev.key === 'Enter') return search()
    debouncedSearch()
  })

  // filter pills
  document.querySelectorAll('.pill').forEach(btn=>{
    btn.addEventListener('click', ()=>{
      document.querySelectorAll('.pill').forEach(b=> b.classList.remove('active'))
      btn.classList.add('active')
      currentFilter = btn.dataset.filter || 'All'
      renderBoard(ideasCache)
    })
  })

  // modal controls
  document.getElementById('btnCancelEdit').addEventListener('click', (e)=>{ e.preventDefault(); closeEditModal() })
  document.getElementById('btnSaveEdit').addEventListener('click', (e)=>{ e.preventDefault(); saveEdit() })
  const modal = document.getElementById('editModal')
  if (modal){
    modal.addEventListener('click', (e)=>{ if (e.target === modal) closeEditModal() })
  }

  load()
})
