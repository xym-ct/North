(() => {
  const modal=$('#updates'), status=$('#updateStatus'), notes=$('#updateNotes')
  const install=$('#upgrade'), close=$('#closeUpdates'), check=$('#checkUpdates')
  let release, installing=false
  close.onclick=()=>modal.close()
  modal.oncancel=e=>{if(installing)e.preventDefault()}
  check.onclick=async()=>{
    if(check.disabled)return
    check.disabled=true
    install.hidden=true
    notes.textContent=''
    status.textContent='正在连接 GitHub…'
    modal.showModal()
    try{
      release=await api('updates/check')
      status.textContent='当前版本 '+release.current+(release.available?
        ' · 发现新版本 '+release.latest:' · 已是最新正式版或更高版本')
      if(release.available){
        notes.textContent=(release.notes?release.notes+'\n\n':'')+'升级会先备份数据库，再重启 North。请先保存打卡，下载需要保留的录音，并关闭其他训练窗口。'
        install.hidden=false
      }
    }catch(e){status.textContent=e.message+' 目前可以继续离线使用。'}
    finally{check.disabled=false}
  }
  install.onclick=async()=>{
    if(waiting||busy||installing||inFlight){
      status.textContent='请先结束录音，等待保存和教练请求完成。'
      return
    }
    if(Object.values(clips).some(group=>group.length)&&
       !confirm('页面重启后未下载的录音会丢失。确认已下载所需录音并继续？'))return
    installing=install.disabled=close.disabled=true
    status.textContent='正在下载并校验安装包、备份数据和检查新版。请勿关闭终端。'
    try{
      await flush()
      const result=await api('updates/install',{latest:release.latest,digest:release.digest,rev})
      status.textContent='正在重启…'
      notes.textContent='数据库备份位于 data/backups/'+result.backup
      for(let i=0;i<40;i++){
        await new Promise(resolve=>setTimeout(resolve,750))
        try{
          const version=(await api('updates/version')).version
          if(version===result.target){location.reload();return}
          if(i>6){
            status.textContent='新版未启动，当前运行版本为 '+version+'。原有记录仍保留。'
            return
          }
        }catch{/* The port is unavailable briefly while the server restarts. */}
      }
      status.textContent='暂时无法连接，请检查终端并重新启动 North。'
    }catch(e){status.textContent='升级未完成 · '+e.message}
    finally{installing=install.disabled=close.disabled=false}
  }
})()
