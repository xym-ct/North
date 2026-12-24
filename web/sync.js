const progressSync=(()=>{
  const open=$('#syncOpen'),panel=$('#syncPanel'),folder=$('#syncFolder')
  const enable=$('#syncEnable'),off=$('#syncOff'),now=$('#syncNow')
  let path='',running=false,delay,notice=''
  function status(label,message){
    open.textContent='进度同步'+(label?' · '+label:'')
    $('#syncStatus').textContent=message
  }
  function controls(){
    folder.disabled=running||!!path
    off.hidden=now.hidden=!path
    enable.hidden=!!path
    enable.disabled=now.disabled=off.disabled=running
  }
  function editing(){
    return busy||waiting||timer||dirty||inFlight||(!page&&tab===2)||
      document.activeElement.matches('main textarea,main select,main input:not([type=checkbox])')||
      $('#updates').open||$('#vocabulary').open
  }
  function schedule(){
    clearTimeout(delay)
    if(path)delay=setTimeout(exchange,500)
  }
  async function exchange(){
    if(!path||running)return
    running=true
    controls()
    try{
      const info=await api('sync/exchange')
      if(!info.path)return start('')
      const summary='已写入同步目录，读到 '+info.peers+' 份其他设备文件。'+
        (info.skipped?'已跳过 '+info.skipped+' 份异常文件。':'')
      // Serialize only the local transaction with save. Folder I/O never blocks typing.
      saving=saving.catch(()=>{}).then(async()=>{
        if(info.changed&&editing()){
          status('等待合并',summary+'结束编辑、计时或离开打卡页后自动合并。')
          return
        }
        const main=$('main')
        if(info.changed)main.inert=true
        try{
          const result=info.changed?await api('sync/apply',{rev}):{}
          if(result.data){
            rev=result.rev
            data=result.data
            r=data[n]??={}
            render()
            notice=result.conflicts?'有并行编辑的笔记，两份均已保留，请整理。':''
            notify('已合并其他设备的进度'+(notice?' · '+notice:''))
            schedule()
          }
          status(info.skipped?'文件异常':notice?'待整理':info.peers?'已连接':'等待设备',
                 summary+notice+' 最近检查 '+new Date().toLocaleTimeString())
        }finally{main.inert=false}
      })
      await saving
    }catch(e){status('待重试',e.message)}
    finally{running=false;controls()}
  }
  function start(value){
    path=folder.value=value
    open.disabled=false
    controls()
    status(path?'检查中':'',path?'正在检查同步目录…':'未启用。启用前会在本机自动备份数据库。')
    schedule()
  }
  async function configure(value){
    running=true
    controls()
    try{
      await flush()
      start((await api('sync/config',{path:value})).path)
    }catch(e){status('设置失败',e.message)}
    finally{running=false;controls()}
  }
  open.onclick=()=>panel.showModal()
  $('#syncClose').onclick=()=>panel.close()
  enable.onclick=()=>{
    const value=folder.value.trim().replace(/^"|"$/g,'')
    if(value)configure(value)
    else status('','请先粘贴同步文件夹路径。')
  }
  off.onclick=()=>{
    if(confirm('停用后本机继续保存，已写入的同步文件会保留。确定停用？'))configure('')
  }
  now.onclick=exchange
  setInterval(exchange,10000)
  window.addEventListener('focus',schedule)
  return {start,schedule}
})()
