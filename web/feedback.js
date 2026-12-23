// The editor stays open over the training page, even while the coach is busy.
const feedback = (() => {
  const modal = $('#issues'), input = $('#description'), rows = $('#issueRows')
  const chosen = new Set()
  let items = [], current, context, timer, saving = Promise.resolve(), locked = false
  const pending = () => (current.id || input.value.trim()) && current.description !== input.value
  const ref = item => ({id:item.id, rev:item.rev})

  function status(message, error=false){
    $('#issueStatus').textContent=message
    $('#issueStatus').className=error?'error':''
  }

  function count(){
    const newDraft = !current.id && !!input.value.trim()
    $('#issueCount').textContent='已选 '+(chosen.size+Number(newDraft))+' 条'
    $('#issueExport').disabled=locked || (!chosen.size && !newDraft)
    $('#chooseAll').textContent=items.length && chosen.size===items.length?'取消全选':'全选'
    $('#chooseAll').disabled=locked || !items.length
  }

  function draw(){
    rows.replaceChildren()
    if(!items.length)rows.textContent='输入第一条描述后，会显示在这里。'
    for(const item of items){
      const row=document.createElement('div')
      row.className='issueRow'+(current.id===item.id?' editing':'')
      const box=document.createElement('input')
      box.type='checkbox'
      box.checked=chosen.has(item.id)
      box.setAttribute('aria-label','选择问题 '+item.id)
      box.onchange=()=>{box.checked?chosen.add(item.id):chosen.delete(item.id);count()}
      const edit=document.createElement('button')
      edit.className='issueText'
      edit.textContent=item.description
      edit.title='编辑问题 '+item.id
      edit.onclick=()=>transition(async()=>select(item))
      const info=document.createElement('details')
      const heading=document.createElement('summary')
      heading.textContent='#'+item.id+' · '+item.created.slice(0,16).replace('T',' ')+
        (item.exported?' · 已导出':' · 待导出')+' · 查看环境'
      const diagnostic=document.createElement('div')
      diagnostic.textContent=item.diagnostic
      info.append(heading,diagnostic)
      const remove=document.createElement('button')
      remove.textContent='删除'
      remove.onclick=()=>transition(async()=>{
        if(!confirm('删除问题 '+item.id+'？已导出的文件会保留。'))return
        await api('issue/delete',ref(item))
        items=items.filter(x=>x.id!==item.id)
        chosen.delete(item.id)
        if(current.id===item.id)select()
        else draw()
      })
      row.append(box,edit,remove,info)
      rows.append(row)
    }
    count()
  }

  function select(item){
    current=item||{id:0,rev:0,description:''}
    context=null
    input.value=current.description
    $('#draftTitle').textContent=item?'编辑问题 #'+item.id:'新问题'
    status(item?'已保存到本机':'输入后自动保存，可连续记录多个问题。')
    draw()
  }

  function flush(){
    clearTimeout(timer)
    saving=saving.catch(()=>{}).then(async()=>{
      if(!pending()){
        status(current.id?'已保存到本机':'输入后自动保存，可连续记录多个问题。')
        return
      }
      if(!input.value.trim())throw Error('描述不能为空。要移除这条记录，请点删除。')
      const fresh=!current.id
      const result=await api('issue/save',{...ref(current),description:input.value,context})
      Object.assign(current,result)
      if(fresh)items.unshift(current)
      chosen.add(current.id)
      $('#draftTitle').textContent='编辑问题 #'+current.id
      if(!pending())status('已保存到本机')
      draw()
    })
    return saving
  }

  // Switching, closing and exporting always wait for the final keystroke to reach SQLite.
  async function transition(action){
    if(locked)return
    if(current.id && !input.value.trim())input.value=current.description
    locked=true
    input.readOnly=true
    rows.inert=true
    count()
    try{
      await flush()
      await action()
    }catch(e){
      status('操作未完成 · '+e.message,true)
      if(pending() && action===closeDialog && confirm('本次修改未保存，确定放弃修改并关闭？'))modal.close()
    }
    finally{
      locked=false
      input.readOnly=false
      rows.inert=false
      count()
    }
  }

  input.oninput=()=>{
    if(!current.id && !context && input.value.trim()){
      context={page:page?nav[page]:tabs[tab],day:n+1,model:selected(),connection,request:requestState}
    }
    if(current.id)chosen.add(current.id)
    status('正在保存…')
    count()
    clearTimeout(timer)
    timer=setTimeout(()=>flush().catch(e=>status('未保存 · '+e.message,true)),250)
  }
  $('#openIssues').onclick=async()=>{
    const button=$('#openIssues')
    button.disabled=true
    try{
      items=(await api('issues')).items
      chosen.clear()
      for(const item of items)if(!item.exported)chosen.add(item.id)
      select()
      modal.showModal()
      input.focus()
    }catch(e){alert('无法读取问题记录：'+e.message)}
    finally{button.disabled=false}
  }
  $('#newIssue').onclick=()=>transition(async()=>{select();input.focus()})
  const closeDialog=async()=>modal.close()
  $('#closeIssues').onclick=()=>transition(closeDialog)
  modal.oncancel=e=>{e.preventDefault();$('#closeIssues').click()}
  $('#chooseAll').onclick=()=>{
    if(chosen.size===items.length)chosen.clear()
    else items.forEach(item=>chosen.add(item.id))
    draw()
  }
  $('#issueExport').onclick=async()=>{
    if(locked)return
    const diagnostics=$('#diagnostics').checked
    // Start the clipboard operation in the click handler (required by Safari).
    const exporting=flush().then(async()=>{
      const batch=items.filter(item=>chosen.has(item.id))
      const report=await api('issue/export',{items:batch.map(ref),diagnostics})
      for(const item of batch)item.exported=1
      chosen.clear()
      draw()
      return report
    })
    locked=true
    rows.inert=input.readOnly=true
    count()
    try{
      await showExport(exporting,'问题报告已保存',diagnostics?'含所选问题及环境信息。':'仅含问题描述、编号与时间。')
      status('已导出到本机，原记录仍保留。')
    }catch(e){status('导出失败 · '+e.message,true)}
    finally{locked=false;rows.inert=input.readOnly=false;count()}
  }
  window.addEventListener('beforeunload',e=>{
    if(modal.open && (pending()||locked)){e.preventDefault();e.returnValue=''}
  })
})()
