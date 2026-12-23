let localProfile={}
let connection='未检测', requestState='未请求'
let inFlight=false, days=[], rev=0, saving=Promise.resolve(), dirty=false, waiting=null, saveTimer, url
const duration=()=>d.minutes[tab]??d.minutes[0]
const notify=(msg,error=false)=>{
  $('#status').textContent=msg
  $('#status').className=error?'error':''
}
async function api(path,params={},signal){
  const res=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(params),signal})
  const obj=await res.json()
  if(!res.ok)throw Error(obj.error||'请确认 North 服务仍在运行')
  return obj
}
function save(){
  dirty=true
  notify('正在保存…')
  clearTimeout(saveTimer)
  saveTimer=setTimeout(()=>flush().catch(()=>{}),160)
}
function flush(){
  clearTimeout(saveTimer)
  saving=saving.catch(()=>{}).then(async()=>{
    if(!dirty)return
    dirty=false
    inFlight=true
    try{
      rev=(await api('save',{data,rev})).rev
      if(!dirty)notify('已保存到本机')
      progressSync.schedule()
    }catch(e){
      dirty=true
      notify('未保存 · '+e.message,true)
      throw e
    }finally{inFlight=false}
  })
  return saving
}
window.addEventListener('beforeunload',e=>{
  if(dirty||inFlight||busy||waiting){
    e.preventDefault()
    e.returnValue=''
  }
})
async function init(){
  try{
    const state=await api('state')
    localProfile=state.profile||{}
    $('#version').textContent='V'+state.version
    $('#checkUpdates').disabled=false
    rev=state.rev
    data=state.data
    days=await (await fetch('/days.json')).json()
    groups=[...new Set(days.map(x=>x.group))]
    go(0,next())
    notify('已载入本地进度')
    $('#export').disabled=false
    $('#openIssues').disabled=false
    progressSync.start(state.syncPath)
  }catch(e){$('main').textContent='无法加载，请通过启动脚本打开 North。'+e.message}
}
function retryList(ids){
  const items=ids.filter(i=>!done(i)||['提示','参考'].includes(data[i].last))
  return items.length?'<h2>优先重做</h2><p>先合上旧答案，独立复现下面的练习。通过并记为独立后移出。</p>'+list(items):''
}
function coachPanel(){
  const history=(r.coach||[]).slice().reverse().map(c=>
    '<details><summary>'+escapeText(c.type)+' · '+escapeText(c.at)+'</summary><p class="note">'+escapeText(c.question)+'\n'+escapeText(c.text)+'</p></details>').join('')
  return '<h2>'+escapeText(d.title)+'</h2><p>'+escapeText(d.test)+'</p>'+
    '<label for="source">自己的 C / C++ 练习代码</label>'+
    '<textarea id="source" spellcheck="false" maxlength="5500" placeholder="只粘贴模拟练习，不要填写公司源码或日志。" oninput="r.code=this.value;save()">'+escapeText(r.code)+'</textarea>'+
    field('question','你试过什么？预期和实际结果有什么区别？')+
    '<div class="row wrap"><select aria-label="本地模型" id="model" onchange="data.model=this.value;save();checkModels()">'+
    ['7b','14b'].map(x=>'<option '+(data.model===x?'selected':'')+' value="'+x+'">Qwen2.5 Coder · '+x.toUpperCase()+'</option>').join('')+
    '</select>'+btn('重新检测','checkModels()')+'</div><p id="modelState" role="status">正在检查本地 Ollama…</p>'+
    '<div class="row wrap">'+btn('给一个提示','consult(false)','primary','id="hintAI" disabled')+
    btn('评审代码','consult(true)','','id="reviewAI" disabled')+
    '<button id="cancel" hidden onclick="waiting?.abort()">取消</button></div>'+
    '<div id="coachReply" role="status" class="note"></div>'+
    '<p class="muted">先独立尝试。收到提示后本轮不能记为独立。通过验收后再评审，反馈需要你自行编译验证。</p>'+
    (history?'<h2>当天的反馈</h2>'+history:'')
}
const selected=()=> 'qwen2.5-coder:'+(data.model==='14b'?'14b':'7b')
let generation=0
async function checkModels(){
  let node=$('#modelState'),id=++generation
  if(!node||waiting)return
  connection='未检测'
  $('#cancel').style.display='none'
  $('#hintAI').disabled=$('#reviewAI').disabled=true
  try{
    const {models}=await api('models')
    if(id!==generation||!node.isConnected)return
    connection=models.includes(selected())?'已连接，模型可用':'已连接，未安装所选模型'
    if(!models.includes(selected()))throw Error('模型未安装。终端运行 ollama pull '+selected())
    node.textContent='本地模型可用 · 回答后释放模型内存'
    node.className=''
    $('#hintAI').disabled=$('#reviewAI').disabled=false
  }catch(e){
    if(id===generation){if(connection==='未检测')connection='检测失败';node.textContent=e.message+' 也可以回编程页用预设提示。';node.className='error'}
  }
}
async function consult(review){
  if(waiting)return
  const output=$('#coachReply')
  if(review&&tests().some((_,i)=>!r['test'+i])){
    output.textContent='先在编程页完成自测并勾选验收项，卡住时可先要一个提示。'
    return
  }
  const code=r.code||'',question=r.question||''
  if(!code.trim()&&(review||!question.trim())){
    output.textContent=review?'请粘贴练习代码。':'请先写下自己的尝试或贴出练习代码。'
    return
  }
  const model=selected(),controller=new AbortController()
  requestState='等待响应'
  waiting=controller
  $('#model').disabled=$('#hintAI').disabled=$('#reviewAI').disabled=true
  $('#cancel').hidden=false
  $('#cancel').style.display='flex'
  output.textContent='正在本机分析，首次加载可能较慢…'
  const prior=(r.coach||[]).slice(-1)[0]?.text||data[n-1]?.redo||''
  try{
    const result=await api('coach',{day:n,code,question,model,prior,mode:review?'review':'hint'},controller.signal)
    requestState='成功'
    r.coach??=[]
    r.coach.push({type:review?'代码评审':'思路提示',model,question,at:new Date().toLocaleString(),text:result.text})
    if(!review)r.guided=true
    save()
    waiting=null
    render()
    $('#coachReply').textContent=result.text
    $('#coachReply').scrollIntoView({block:'nearest'})
  }catch(e){
    requestState=controller.signal.aborted?'已取消':
      e.message.startsWith('Ollama 响应超时')?'超时':
      e.message.startsWith('未能连接')?'连接失败':
      e.message.startsWith('上一条请求')?'模型忙':'请求失败'
    output.textContent=controller.signal.aborted?'已取消等待。模型可能仍在完成这次计算。':e.message
  }finally{
    waiting=null
    $('#model').disabled=false
    checkModels()
  }
}
async function copyReport(){
  try{
    await navigator.clipboard.writeText($('#report').value)
    $('#clipStatus').textContent='已复制。回到本会话粘贴即可，发送前请检查内容。'
  }catch{
    $('#report').select()
    $('#clipStatus').textContent='浏览器未允许自动复制。请按 Ctrl+C（Mac 用 ⌘C），或拖入保存的文件。'
  }
}
async function syncSession(){
  $('#export').disabled=true
  try{
    await showExport(flush().then(()=>api('export',{rev})), '会话摘要已保存', '含复盘笔记，不含代码、录音或模型原文。')
  }catch(e){alert('导出失败：'+e.message)}
  finally{$('#export').disabled=false}
}
async function showExport(exporting, title, note){
    // Safari requires the clipboard write to begin within the user gesture.
    let copied=false
    if(window.ClipboardItem&&navigator.clipboard?.write){
      try{
        const blob=exporting.then(x=>new Blob([x.text],{type:'text/plain'}))
        blob.catch(()=>{})
        copied=navigator.clipboard.write([new ClipboardItem({'text/plain':blob})]).then(()=>true,()=>false)
      }catch{}
    }
    const result=await exporting
    $('#receipt h2').textContent=title
    $('#clipStatus').textContent='正在复制…'
    $('#locationText').textContent=result.file+' · '+note
    $('#report').value=result.text
    if(url)URL.revokeObjectURL(url)
    url=URL.createObjectURL(new Blob([result.text],{type:'text/markdown'}))
    $('#download').href=url
    $('#download').download=result.file.split('/').pop()
    $('#receipt').showModal()
    if(await copied)$('#clipStatus').textContent='已复制。回到本会话粘贴即可，发送前请检查内容。'
    else await copyReport()
}
init()
