// Run on evo. Exercise the hosted reader with a slow, stale or unavailable response.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const base='https://minutes.invalid/'
async function run(){
 const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome'})
 try {
  const page=await browser.newPage()
  let release
  const pause=new Promise(r=>{release=r})
  let stale=true
  await page.route(base+'**',async route=>{
   const name=route.request().url().slice(base.length)
   if(name==='' || name.startsWith('#'))return route.fulfill({contentType:'text/html',body:await fs.readFile('space/index.html')})
   if(!/^minutes-[123]\.bin$/.test(name))return route.abort()
   await pause
   return route.fulfill({body:stale?Buffer.from('stale'):await fs.readFile('space/'+name)})
  })
  await page.goto(base)
  await page.locator('.result').first().waitFor()
  await page.click('#read-text')
  const target=page.url()
  await page.click('#text-mode')
  assert.equal(page.url(),target)
  assert.ok(await page.isDisabled('#query'))
  await page.click('#index-mode')
  assert.ok(await page.isEnabled('#query'))
  await page.waitForSelector('.result')
  await page.click('#text-mode')
  release()
  await page.waitForSelector('#status button')
  assert.equal(await page.locator('.prose').count(),0)
  stale=false
  await page.getByText('Try again',{exact:true}).click()
  await page.waitForSelector('.transcript')
  await page.addInitScript(()=>Object.defineProperty(window,'crypto',{value:{}}))
  await page.reload()
  await page.getByText(/Verifying the minutes requires/).waitFor()
  await page.click('#index-mode')
  assert.ok(await page.isEnabled('#query'))
  console.log('Delayed and corrupt downloads, mode switching, retry, and unavailable digest service passed.')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message.slice(0,320));process.exitCode=1})
