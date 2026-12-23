import {chromium} from 'playwright'
import c from '@sparticuz/chromium'
import {spawn} from 'node:child_process'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import assert from 'node:assert/strict'

const folder=mkdtempSync(join(tmpdir(),'north-sync-'))
const servers=[]
const browser=await chromium.launch({executablePath:await c.executablePath()})
async function device(){
  const server=spawn('python3',['-B','-m','tests.fixture'],{cwd:new URL('../',import.meta.url),stdio:['ignore','pipe','inherit']})
  servers.push(server)
  const url=await new Promise(resolve=>server.stdout.once('data',v=>resolve(String(v).trim())))
  const p=await browser.newPage()
  p.setDefaultTimeout(16000)
  p.on('pageerror',e=>{throw e})
  await p.goto(url)
  await p.click('#syncOpen')
  assert.ok(await p.locator('#syncOff').isHidden())
  await p.fill('#syncFolder',folder)
  await p.click('#syncEnable')
  await p.waitForFunction(()=>document.querySelector('#syncStatus').textContent.includes('已写入'))
  assert.ok(await p.locator('#syncEnable').isHidden())
  await p.click('#syncClose')
  return p
}
try{
  const a=await device(),b=await device()
  await a.locator('main input').first().check()
  await b.waitForFunction(()=>document.querySelector('main input').checked)
  await b.getByText('面试项目',{exact:true}).click()
  await b.locator('main input').first().check()
  await a.waitForFunction(()=>data.stage0)
  await a.reload()
  await a.waitForSelector('#clock')
  assert.equal(await a.evaluate(()=>data.stage0),true)
  console.log('Two independent North instances exchanged progress automatically.')
}finally{
  await browser.close()
  for(const proc of servers)proc.kill('SIGINT')
  rmSync(folder,{recursive:true,force:true})
}
