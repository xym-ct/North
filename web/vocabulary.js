// Sessions live under data.vocabulary, outside the folder sync allowlist.
const vocabulary=(()=>{
  const panel=$('#vocabulary'), esc=escapeText
  const topics={Auto:'智能匹配',Travel:'旅行',Technology:'技术讨论',Workplace:'职场交流',
    'Daily life':'日常生活',Interview:'求职面试','Free conversation':'自由对话',Random:'随机情境'}
  const levels={guided:'引导 · 释义与搭配',independent:'独立 · 只看词表',challenge:'挑战 · 隐藏词表'}
  const engines={auto:'本地 AI · 自动选择','qwen3:8b':'Qwen3 8B','qwen2.5-coder:7b':'Qwen Coder 7B',
    'qwen2.5-coder:14b':'Qwen Coder 14B',offline:'预设练习 · 无需模型'}
  const grades={natural:'自然',revise:'需调整',used:'已用 · 未评分',missed:'未使用'}
  const intervals=[1,2,3,7,15,30]
  let state, view, selected, lastError=''
  function date(offset=0){
    const d=new Date()
    d.setDate(d.getDate()+offset)
    return [d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-')
  }
  function open(){
    if(busy||waiting)return notify('请先结束录音或教练请求。')
    state=data.vocabulary??={input:'',topic:'Auto',level:'independent',engine:'auto',book:{},reports:[]}
    view=state.round?'chat':state.finished?'report':'setup'
    lastError=''
    draw()
    panel.showModal()
  }
  const button=(id,label,primary=false)=>'<button id="'+id+'"'+(primary?' class="primary"':'')+'>'+label+'</button>'
  const choices=(key,label,values)=>'<label>'+label+'<select id="v'+key+'">'+Object.entries(values).map(([k,v])=>
    '<option value="'+k+'" '+(state[key]===k?'selected':'')+'>'+v+'</option>').join('')+'</select></label>'
  const due=()=>Object.keys(state.book).filter(w=>state.book[w].due<=date()).sort((a,b)=>state.book[a].due.localeCompare(state.book[b].due))
  function setup(){
    const ready=due()
    return '<p>输入 1～30 个英文单词或短语。每组最多 6 个，先对话，后纠错。</p>'+
      '<label for="vWords">今天想练什么？</label><textarea id="vWords" maxlength="1500" placeholder="例如 baggage, capacity, departure date">'+esc(state.input)+'</textarea>'+
      '<div class="vOptions">'+choices('topic','情境',topics)+choices('level','难度',levels)+choices('engine','教练',engines)+'</div>'+
      '<p class="muted">用逗号或换行分隔。AI 使用本机 Ollama，优先选择 Qwen3 8B。没有模型时可选预设练习，按固定问题练习并核对用词。</p>'+
      '<div class="row wrap">'+button('vSample','填入示例')+(ready.length?button('vDue','复习到期词 · '+ready.length):'')+
      button('vStart','生成情境 →',true)+'</div>'+library()
  }
  function library(){
    const words=Object.keys(state.book).sort((a,b)=>state.book[a].due.localeCompare(state.book[b].due))
    if(!words.length)return ''
    return '<details><summary>我的词库 · '+words.length+' 个词</summary>'+words.map(w=>{
      const info=state.book[w]
      return '<div class="vItem"><b>'+esc(w)+'</b> · 练习 '+esc(info.count)+' 次 · 自然 '+esc(info.natural)+
        ' 次 · 挑战中自然使用 '+esc(info.recalled)+' 次<br>初练 '+esc(info.first)+' · 下次 '+esc(info.due)+'</div>'
    }).join('')+'</details><details><summary>最近的报告 · '+state.reports.length+'</summary>'+
    state.reports.map((r,i)=>button('vOld'+i,esc(r.date)+' · '+esc(r.words.join(', ')))).join('')+'</details>'
  }
  function transcript(turns){
    return turns.map(t=>'<div class="vQuestion">'+esc(t.question)+'</div><div class="vAnswer">'+esc(t.answer)+'</div>').join('')
  }
  function chat(){
    const r=state.round
    const chips=r.level==='challenge'?'挑战模式 · 已隐藏目标词':r.words.map((word,i)=>
      '<span>'+esc(word)+(r.hints[i]?' · '+esc(r.hints[i]):'')+'</span>').join('')
    return '<div class="muted">'+esc(engines[r.engine])+' · 第 '+(r.dialogue.length+1)+' / 8 轮 · 其余 '+state.remaining.length+' 个词</div>'+
      '<div class="vTags">'+chips+'</div><div class="vScene">'+esc(r.scene)+'</div>'+
      '<div id="vThread">'+transcript(r.dialogue)+'<div class="vQuestion" id="vQuestion">'+esc(r.question)+'</div></div>'+
      '<label for="vAnswer">你的回答</label><textarea id="vAnswer" maxlength="800" placeholder="先说一遍，再输入英文。Ctrl / ⌘ + Enter 发送。">'+esc(r.draft)+'</textarea>'+
      '<div class="row wrap">'+button('vReset','放弃本组')+button('vFinish','结束并复盘',r.dialogue.length===7)+
      (r.dialogue.length<7?button('vNext','发送 →',true):'')+'</div>'+
      '<p class="muted">结束时会一并提交输入框中的回答。只分析文字，草稿自动保存在本机。</p>'
  }
  function report(){
    const r=view==='past'?selected:state.reports[0]
    const used=r.rows.filter(x=>x.status!=='missed').length
    const natural=r.rows.filter(x=>x.status==='natural').length
    return '<div class="muted">'+esc(r.date)+' · '+esc(levels[r.level])+'</div>'+
      '<h2>用过 '+used+' / '+r.rows.length+(r.engine==='offline'?' · 预设练习':' · 自然使用 '+natural+' 个')+'</h2>'+
      r.rows.map(x=>'<div class="vItem"><b>'+esc(x.word)+'</b> · '+esc(grades[x.status])+(x.prompted?' · 情境或提问中出现过':'')+
        (x.note?'<br>'+esc(x.note):'')+'</div>').join('')+
      '<p class="muted">按回答中的完整词形统计，不计变形或近义词。用词评价仅供参考。</p>'+
      (r.feedback?'<div class="vScene">'+esc(r.feedback)+'</div>':'')+
      '<details><summary>回看对话</summary>'+esc(r.scene)+transcript(r.dialogue)+'</details>'+
      '<div class="row wrap">'+button('vBack','返回词库')+button('vRetry','隐藏词表重练')+
      (view!=='past'&&state.remaining.length?button('vGroup','下一组 · 剩余 '+state.remaining.length+' 词',true):'')+'</div>'
  }
  function draw(){
    panel.innerHTML='<div class="row"><h2 id="vTitle">'+(view==='chat'?'情境对话':view==='setup'?'生词实战':'练习报告')+'</h2>'+
      button('vClose','关闭')+'</div><div id="vBody">'+(view==='setup'?setup():view==='chat'?chat():report())+
      '</div><div id="vMessage" role="status"></div>'
    $('#vClose').onclick=()=>panel.close()
    if(view==='setup'){
      $('#vWords').oninput=e=>{state.input=e.target.value;save()}
      for(const key of ['topic','level','engine'])$('#v'+key).onchange=e=>{state[key]=e.target.value;save()}
      $('#vSample').onclick=()=>fill('abundance, capital, capable, capacity, edition, date, data, baggage, economy, abuse')
      if($('#vDue'))$('#vDue').onclick=()=>fill(due().slice(0,30).join(', '))
      $('#vStart').onclick=()=>begin(state.input.split(/[,，;；、\n]+/).map(w=>w.trim().toLowerCase()).filter(Boolean))
      state.reports.forEach((r,i)=>$('#vOld'+i).onclick=()=>{selected=r;view='past';draw()})
    }else if(view==='chat'){
      $('#vAnswer').oninput=e=>{state.round.draft=e.target.value;save()}
      $('#vAnswer').onkeydown=e=>{
        if(!e.isComposing&&e.key==='Enter'&&(e.ctrlKey||e.metaKey)){
          e.preventDefault()
          ;($('#vNext')||$('#vFinish')).click()
        }
      }
      if($('#vNext'))$('#vNext').onclick=()=>reply(false)
      $('#vFinish').onclick=()=>reply(true)
      $('#vReset').onclick=()=>{
        if(confirm('放弃本组对话和草稿？已完成的报告会保留。')){
          state.input=state.round.words.concat(state.remaining).join(', ')
          delete state.round
          view='setup';save();draw()
        }
      }
      $('#vThread').scrollTop=$('#vThread').scrollHeight
    }else{
      const current=view==='past'?selected:state.reports[0]
      $('#vBack').onclick=()=>{
        if(view==='report')state.input=state.remaining.join(', ')
        state.finished=false;view='setup';save();draw()
      }
      $('#vRetry').onclick=()=>begin(current.words,'challenge',current.topic,current.engine,true)
      if($('#vGroup'))$('#vGroup').onclick=()=>begin(state.remaining)
    }
    panel.scrollTop=0
    $('#vMessage').textContent=lastError
  }
  function fill(text){
    state.input=$('#vWords').value=text
    $('#vWords').focus()
    save()
  }
  async function begin(list,level=state.level,topic=state.topic,engine=state.engine,retry=false){
    const words=[...new Set(list)]
    await run({mode:'start',words,topic,level,engine},result=>{
      if(!retry||view==='past')state.remaining=words.filter(w=>!result.words.includes(w))
      state.round={...result,level,dialogue:[],draft:''}
      state.finished=false
      view='chat'
    })
  }
  function reply(finish,offline=false){
    const r=state.round, dialogue=r.dialogue.slice()
    if(r.draft.trim())dialogue.push({question:r.question,answer:r.draft.trim()})
    else if(!finish||!dialogue.length){
      $('#vMessage').textContent='请先输入英文回答。'
      return
    }
    const engine=offline?'offline':r.engine
    return run({mode:finish?'review':'next',words:r.words,level:r.level,engine,topic:r.topic,scene:r.scene,dialogue},result=>{
      if(finish){
        const record={...result,words:r.words,engine,topic:r.topic,level:r.level,scene:r.scene,dialogue,date:date()}
        record.rows.forEach(x=>track(x,r.level))
        state.reports.unshift(record)
        state.reports.length=Math.min(30,state.reports.length)
        delete state.round
        state.finished=true
        view='report'
      }else Object.assign(r,{dialogue,draft:'',question:result.question})
    })
  }
  function track(row,level){
    const w=row.word
    if(!Object.hasOwn(state.book,w))state.book[w]={first:date(),count:0,natural:0,recalled:0,step:0}
    const info=state.book[w]
    info.count++
    if(row.status==='natural'){
      info.natural++
      if(level==='challenge'&&!row.prompted)info.recalled++
      if(info.due>date())return
      if(info.due)info.step=Math.min(info.step+1,intervals.length-1)
    }else info.step=0
    info.due=date(intervals[info.step])
  }
  async function run(payload,apply){
    if(waiting)return
    const controller=new AbortController()
    waiting=controller
    lastError=''
    $('#vBody').inert=true
    $('#vClose').disabled=true
    $('#vMessage').innerHTML='正在本机处理… '+button('vCancel','取消等待')
    $('#vCancel').onclick=()=>controller.abort()
    try{
      await flush()
      const result=await api('vocabulary',payload,controller.signal)
      apply(result)
      save()
      draw()
      if(view==='chat'){
        $('#vThread').scrollTop=$('#vThread').scrollHeight
        $('#vAnswer').focus({preventScroll:true})
      }
    }catch(e){
      lastError=controller.signal.aborted?'已取消，后台模型可能仍在计算。':e.message
      $('#vMessage').textContent=lastError
      if(view==='setup'&&state.engine!=='offline'&&!controller.signal.aborted){
        $('#vMessage').insertAdjacentHTML('beforeend',button('vPreset','切换到预设练习'))
        $('#vPreset').onclick=()=>{
          state.engine='offline'
          if(state.level==='guided')state.level='independent'
          lastError='已切换到预设练习，点击生成情境开始。'
          save();draw()
        }
      }
      if(view==='chat'&&state.round.engine!=='offline'&&(state.round.dialogue.length||state.round.draft.trim())){
        $('#vMessage').insertAdjacentHTML('beforeend',button('vLocal','只统计词形并结束'))
        $('#vLocal').onclick=()=>reply(true,true)
      }
      $('#vBody').inert=false
      $('#vClose').disabled=false
    }finally{waiting=null}
  }
  panel.oncancel=e=>{if(waiting)e.preventDefault()}
  return {open}
})()
