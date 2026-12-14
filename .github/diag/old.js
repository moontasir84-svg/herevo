const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); console.log('browser', b.version());
  const ctx = await b.newContext({viewport:{width:360,height:740}, isMobile:true, hasTouch:true, deviceScaleFactor:2,
    userAgent:'Mozilla/5.0 (Linux; Android 14; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/113.0.5672.136 Mobile Safari/537.36 HerEvoApp/1'});
  await ctx.addInitScript(()=>{ window.HerEvoNative={isApp:()=>true,hasVoice:()=>false,speak:()=>false,stop:()=>{}}; });
  const p = await ctx.newPage();
  p.on('pageerror', e=>console.log('PAGEERROR', e.message, (e.stack||'').split('\n').slice(0,3).join(' | ')));
  p.on('console', m=>{ if(m.type()==='error'||m.type()==='warning') console.log('CONSOLE', m.type(), m.text().slice(0,300)); });
  await p.goto('https://herevo.onrender.com/#home', {waitUntil:'load', timeout:120000}); await p.waitForTimeout(8000);
  console.log('TEXT', (await p.evaluate(()=>document.body.innerText)).slice(0,200).replace(/\n/g,' | '));
  await p.screenshot({path:'old.png'}); await b.close();
})();
