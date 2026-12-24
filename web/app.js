const $=s=>document.querySelector(s),pad=n=>String(n).padStart(2,'0')
const escapeText=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const paths={left:'M15 4l-8 8 8 8',right:'M9 4l8 8-8 8',reset:'M21 4v6h-6 M21 10a9 9 0 1 0 0 5',hint:'M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9z M10 20h4 M11 23h2'}
const icon=k=>'<svg viewBox="0 0 24 24"><path d="'+paths[k]+'"/></svg>'
const btn=(t,f,c='',extra='')=>'<button class="'+c+'" onclick="'+f+'" '+extra+'>'+t+'</button>'
const nav=['今日训练','90 天计划','学习复盘','面试项目'],tabs=['编程练习','英语口语','训练打卡','本地教练']
let data={},page=0,tab=0,n=0,d,r,rec,busy=false,clips={},timer,remaining,end
function done(i){return data[i]?.last && data[i].last!=='部分' && data[i].spoken}
function next(){let i=days.findIndex((_,i)=>!done(i));return i<0?89:i}
function go(p,i=n,t=0){
 if(busy)return alert('请先结束录音。')
 if(waiting)return notify('请等本地教练完成或取消请求。')
 page=p;n=i;tab=t;d=days[i];r=data[i]??={};clearInterval(timer);timer=null;remaining=duration()*60
 render();window.scrollTo(0,0)
}
function buttons(arr,index,action){return arr.map((x,i)=>btn(x,action(i),i===index?'active':'')).join('')}
function render(){
 $('nav').innerHTML=buttons(nav,page,i=>i?'go('+i+')':'go(0,next())')
 let arrows=[-1,1].map(k=>btn(icon(k<0?'left':'right'),'go(0,'+(n+k)+')','','aria-label="'+(k<0?'前一天':'后一天')+'" '+(!days[n+k]?'disabled':''))).join('')
 $('main').innerHTML='<div class="top row"><h1>'+(page?nav[page]:'Day '+pad(n+1)+'　'+d.title)+'</h1><div class="row">'+(page?'':arrows)+'</div></div>'+[training,plan,review,project][page]()
 if(!page)tick(); if(!page&&tab===3)checkModels()
}
function training(){
 return '<div class="grid"><section class="main"><div class="tabs">'+buttons(tabs,tab,i=>'go(0,n,'+i+')')+'</div>'+[coding,english,logbook,coachPanel][tab]()+'</section><aside><section><h2>'+['独立计时','口语计时','打卡计时','复查计时'][tab]+'</h2><div id="clock"></div><div class="row actions">'+btn('开始计时','toggle()','primary','id="start"')+btn(icon('reset'),'resetClock()','','aria-label="重置计时"')+'</div></section><section><div class="row"><h2>训练进度</h2>'+days.filter((_,i)=>done(i)).length+' / 90 天</div><progress max="90" value="'+days.filter((_,i)=>done(i)).length+'"></progress><div class="box">'+['编程','口语','打卡'].map((x,i)=>'<div class="row"><b>'+x+'</b>'+d.minutes[i]+' 分钟</div>').join('')+'</div></section></aside></div>'
}
function tick(){
 if(timer)remaining=Math.max(0,Math.ceil((end-Date.now())/1000))
 if(!remaining){clearInterval(timer);timer=null}
 $('#clock').textContent=pad(Math.floor(remaining/60))+':'+pad(remaining%60)
 $('#start').textContent=timer?'暂停计时':!remaining?'已到时':remaining===duration()*60?'开始计时':'继续计时'
}
function resetClock(){clearInterval(timer);timer=null;remaining=duration()*60;tick()}
function toggle(){if(timer){tick();clearInterval(timer);timer=null}else if(remaining){end=Date.now()+remaining*1000;timer=setInterval(tick,250)}tick()}
function tests(){return n?[d.test]:['全离线　输出 0','两台在线　输出 2','全在线　输出 4']}
function checks(items,obj='r',prefix='test'){return '<div class="box">'+items.map((x,i)=>'<label><input type="checkbox" '+((obj==='r'?r:data)[prefix+i]?'checked':'')+' onchange="'+obj+'.'+prefix+i+'=this.checked;save()">'+x+'</label>').join('')+'</div>'}
const prompts=['如果依次看到在线、离线、在线、离线，处理完每一台时，计数分别是多少？','哪些字段组合能区分空槽位和已登记但离线？','读取下一个字段前，缓冲区至少还要有多少字节？','容量用尽和没有元素时，读写位置可能相同吗？','画出每个线程读写的变量。哪一步必须同时受锁保护？','如果第一次只收到一个字节，下一次从哪里接着读？','在进程切换处停一下，父子进程各持有哪些描述符？','如果 A 的数据迟迟不到，程序在哪一步能回去处理 B？','把当前时间放在截止点前、正好相等和之后，结果分别是什么？','哪两个操作之间可能发生订阅取消？','假设每一步都可能失败，当时已经拿到的资源归谁释放？','对象离开作用域时，谁还拥有这份资源？','最小的可运行版本需要哪两个进程交换什么信息？','先写出一条能区分正常和异常的观察结果。']
let groups=[]
function hint(){
 if(!r.hints&&!confirm('建议先独立尝试 '+Math.min(d.minutes[0],[20,30,40][Math.floor(n/30)])+' 分钟，闭卷题按题目要求。查看后本次记为使用提示，继续吗？'))return
 r.hints=Math.min(3,(r.hints||0)+1);save();render()
}
function coding(){
 let tips=[n===1?'长度为零时，能读取第一个元素吗？':n===2?'同一台设备两次上线，第二次之前和之后的状态有变化吗？':n===3?'试着画出每一步的输入和输出。':prompts[groups.indexOf(d.group)],'把第一个失败场景缩到最少步骤。在哪一步，实际值第一次偏离预期？','只改一个条件，再跑一遍原测试。结果能排除哪个猜想？']
 return (data[n-1]?.redo?'<p class="note">上次留给自己的任务　'+escapeText(data[n-1].redo)+'</p>':'')+'<h2>任务要求</h2><p>'+d.task+'</p><h2>验收标准</h2>'+checks(tests())+(n?'':'<p class="muted">记下首次独立编译用时。</p>')+(r.hints?'<p class="note">'+escapeText(tips[r.hints-1])+'</p>':'')+'<div class="row actions">'+btn(icon('hint')+(r.hints?'下一条提示':'获取提示'),'hint()','',r.hints>=3?'disabled':'')+btn('带代码提问','go(0,n,3)')+btn('英语练习 →','go(0,n,1)','primary')+'</div>'
}
const follow=['What did you try first?','Why did you choose this approach?','What could go wrong?','How did you verify it?','What would you do differently?']
function english(){
 return '<div class="vEntry row wrap"><div><b>生词实战</b><br>用今天的词，练一段英文对话</div>'+btn('进入生词实战','vocabulary.open()','primary')+'</div><h2>'+d.q+'</h2><p>'+d.cue+'</p><p>'+['先看最多 5 个关键词，从 30 秒逐步练到 2 分钟。','只看图讲 2–3 分钟，再答一个追问。','脱稿讲 3–5 分钟，再答两个追问。'][Math.floor(n/30)]+'</p><div class="row wrap">'+btn('开始录音','record()','primary','id="mic"')+btn('英文追问','ask()')+'</div><p id="ask"></p>'+(clips[n]||[]).map((c,i)=>'<audio controls src="'+c.url+'"></audio><a download="Day'+(n+1)+'-'+(i+1)+'.'+c.ext+'" href="'+c.url+'">下载第 '+(i+1)+' 遍 · '+c.sec+' 秒</a>').join('')+'<p class="muted">录音仅在本页保留，刷新前请下载。也可以用手机录音，打卡时填写首遍时长。</p>'+field('speech','回听后记下两处最影响理解的表达，再重说一次。')+btn('训练打卡 →','go(0,n,2)','primary')
}
let q=0
function ask(){let questions=n===89?['Why this design?','What remains untested?']:follow;$('#ask').textContent=questions[q++%questions.length]}
async function record(){
 if(rec?.state==='recording'){rec.stop();return}
 if(busy)return
 busy=true;let stream
 try{
 stream=await navigator.mediaDevices.getUserMedia({audio:true})
 rec=new MediaRecorder(stream);let chunks=[],start=Date.now()
 rec.ondataavailable=e=>chunks.push(e.data)
 rec.onstop=()=>{
 stream.getTracks().forEach(t=>t.stop());busy=false
 let sec=Math.max(1,Math.round((Date.now()-start)/1000)),type=rec.mimeType
 ;(clips[n]??=[]).push({sec,url:URL.createObjectURL(new Blob(chunks,{type})),ext:type.includes('mp4')?'m4a':type.includes('ogg')?'ogg':'webm'})
 if(!r.seconds){r.seconds=sec;save()}render()
 }
 rec.start();$('#mic').textContent='停止录音'
 }catch{busy=false;stream?.getTracks().forEach(t=>t.stop());alert('麦克风不可用，请允许录音或使用外部录音。')}
}
function field(k,label,obj='r'){return '<label for="'+k+'">'+label+'</label><textarea id="'+k+'" oninput="'+obj+'.'+k+'=this.value;save()">'+escapeText((obj==='r'?r:data)[k])+'</textarea>'}
function select(k,options){return '<select id="'+k+'"><option value="">请选择</option>'+options.map(x=>'<option '+(r[k]===x?'selected':'')+'>'+x+'</option>').join('')+'</select>'}
function logbook(){return '<h2>记录这次练习</h2>'+(r.history||[]).map((h,i)=>'<div class="muted">第 '+(i+1)+' 次　'+escapeText(h.grade)+'　'+escapeText(h.spoken)+' '+Number(h.seconds)+' 秒　'+escapeText(h.notes)+'</div>').join('')+(r.first?'<p>首次编程　'+r.first+'　最近一次　'+r.last+'</p>':'')+'<label class="wrap">编程'+select('last',['独立','提示','参考','部分'])+'口语'+select('spoken',['照读','看词','脱稿','追问'])+'</label><label>首遍口语（秒）<input id="seconds" type="number" min="0" value="'+Number(r.seconds||0)+'"></label><p class="muted">查文档和使用调试器算独立。验收未过选部分，补做时保留首次结果。</p>'+field('fail','首次编译用时、未通过的测试和重做结果')+field('redo','下次重做项')+btn('保存打卡','submitLog()','primary')}
function submitLog(){
 let a=$('#last').value,b=$('#spoken').value,s=Number($('#seconds').value)
 if(!a||!Number.isInteger(s)||s<0||b&&!s)return alert('请选择编程等级。练过口语请填写正整数秒数。')
 if(a!=='部分'&&tests().some((_,i)=>!r['test'+i]))return alert('请先在编程页勾选已通过的验收项，未完成可以记为部分。')
 if(a==='独立'&&(r.hints||r.guided))return alert('本次看过提示，请按实际情况记录。保存后可重新独立练习。')
 r.history??=[];r.history.push({grade:a,spoken:b,seconds:s,notes:r.fail,redo:r.redo,at:new Date().toISOString()});r.first??=a;r.last=a;r.spoken=b;r.seconds=s;r.hints=0;r.guided=false;save();go(2)
}
function list(indices){return '<div class="list">'+indices.map(i=>btn('Day '+pad(i+1)+'　'+days[i].title+'<span>'+(done(i)?data[i].last+' · '+data[i].seconds+' 秒':data[i]?.first?'待补':'未打卡')+'</span>','go(0,'+i+')')).join('')+'</div>'}
function plan(){return '<section><p>只使用个人模拟程序和虚构数据。加班日可先做 10 分钟边界测试和 5 分钟口述，记为部分。</p>'+groups.map(g=>'<details '+(d.group===g?'open':'')+'><summary>'+g+'</summary>'+list(days.map((x,i)=>x.group===g?i:-1).filter(i=>i>=0))+'</details>').join('')+'</section>'}
function review(){
 let ids=days.map((_,i)=>i).filter(i=>data[i]?.first)
 return '<section>'+retryList(ids)+'<h2>我的训练记录</h2><p>已完成 '+ids.filter(done).length+' 天　首次独立 '+ids.filter(i=>data[i].first==='独立').length+' 天　待补 '+ids.filter(i=>!done(i)).length+' 天</p>'+btn('继续训练 →','go(0,next())','primary')+list(ids.reverse())+'<h2>阶段复盘</h2>'+[30,60,90].map((i,j)=>'<details><summary>Day '+i+'　'+['六个边界测试与两分钟说明','双设备隔离与超时判断','独立检测与五分钟演示'][j]+'</summary><p>'+days[i-1].test+'</p>'+field('month'+i,'哪些能独立完成？下一阶段先补什么？','data')+'</details>').join('')+'<h2>本地备份</h2><p>记录存放在 data/north.sqlite3。完整 JSON 含个人代码和对话，不含录音。可导入 V1 备份。</p><div class="row wrap">'+btn('备份 JSON','backup()')+btn('导入备份','document.getElementById(\'file\').click()')+'<input hidden id="file" type="file" accept=".json" onchange="restore(this.files[0])"></div></section>'
}
function backup(){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({north:2,data},null,2)],{type:'application/json'}));a.download='North-V2-backup.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)}
async function restore(f){
 if(!f)return
 try{
 let x=JSON.parse(await f.text())
 if(![1,2].includes(x.north)||!x.data||x.data.constructor!==Object)throw Error()
 for(let i=0;i<90;i++){
 let a=x.data[i];if(a===undefined)continue
 if(a?.constructor!==Object||(a.coach!==undefined&&(!Array.isArray(a.coach)||a.coach.some(c=>c?.constructor!==Object)))||(a.history!==undefined&&(!Array.isArray(a.history)||a.history.some(h=>h?.constructor!==Object)))||[a.first,a.last].some(v=>v!==undefined&&!['独立','提示','参考','部分'].includes(v))||!Number.isInteger(a.seconds??0)||!Number.isInteger(a.hints??0))throw Error()
 }
 if(waiting||busy)return alert("请先结束录音或教练请求。");if(confirm('用备份覆盖本机训练记录？启用进度同步后，覆盖和删除也会同步至其他设备。')){data=x.data;save();go(2,next())}
 }catch{alert('无法读取，请选择 North 导出的 JSON 备份。')}
}
function project(){return '<section><h2>Multi-Process Device Controller</h2><p>'+escapeText(localProfile.project||'练习通信与 Linux 系统软件研发。')+'只用虚构设备、个人代码和自定义协议。</p><h2>前 90 天 · 模拟器</h2>'+checks(['设备表、帧解析和线程安全队列','主进程通过 Unix Socket 把请求交给对应子进程','用记录证明 A 静默时 B 仍能响应，过期请求被拦截'],'data','stage')+'<h2>第 4–5 个月 · 现代 C++ 实现</h2>'+checks(['从空目录设计接口、资源所有权和故障隔离方案','完成 gRPC 接口、epoll 事件循环、背压与超时重试','用 Python 注入模拟故障，用 GoogleTest 做回归验证'],'data','build')+'<h2>第 6 个月 · 英文展示</h2>'+checks(['整理英文 README、架构图、Docker、CI 和性能报告','模拟技术面试，解释个人贡献、设计取舍与未验证项',escapeText(localProfile.jobs||'核对目标岗位要求与团队设计评审流程')],'data','show')+field('career','岗位要求、项目证据与下一步','data')+'</section>'}
