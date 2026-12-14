// Films HerEvo scenes on the live site at phone size, for the demo video. Run by .github/workflows/film.yml.
const { chromium } = require('playwright');
const fs = require('fs');
const B = 'https://herevo.onrender.com';
const marks = {};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const ONLY = (process.env.SCENES || '').split(',').filter(Boolean);
async function scene(name, fn){
  if (ONLY.length && !ONLY.includes(name)) return;
  const b = await chromium.launch();
  const ctx = await b.newContext({viewport:{width:390, height:844}, deviceScaleFactor:2, isMobile:true, hasTouch:true,
    colorScheme:'dark', locale:'bn-BD', recordVideo:{dir:'raw', size:{width:780, height:1688}}});
  await ctx.addInitScript(() => { try{ localStorage.setItem('herevo.lang', '"bn"'); localStorage.setItem('herevo.voice', 'false'); }catch(e){} });
  const p = await ctx.newPage(); const t0 = Date.now();
  const m = {mark: (k) => { (marks[name] = marks[name] || {})[k] = (Date.now() - t0) / 1000; }};
  try{
    await p.goto(B + '/#home', {waitUntil:'load', timeout:120000}); await wait(1500);
    await fn(p, m);
  }catch(e){ console.log('SCENE', name, 'ERROR', e.message.split('\n')[0]); }
  await p.screenshot({path:`raw/${name}_end.png`}).catch(() => {});
  const vid = p.video(); await ctx.close(); await b.close();
  fs.renameSync(await vid.path(), `raw/${name}.webm`);
  console.log('SCENE', name, JSON.stringify(marks[name] || {}));
}
const go = async (p, hash) => { await p.evaluate((h) => { location.hash = h; }, hash); await wait(1500); };
const scrollBy = async (p, dy, steps = 30) => { for (let i = 0; i < steps; i++){ await p.mouse.wheel(0, dy / steps); await wait(40); } };
const field = (p) => p.locator('#view textarea:visible, #view input[type="text"]:visible, #view input:not([type]):visible').first();
(async () => {
  fs.mkdirSync('raw', {recursive:true});
  await scene('s1', async (p, m) => { m.mark('start'); await wait(3000); await scrollBy(p, 700); await wait(3000); m.mark('end'); });
  await scene('s2', async (p, m) => {
    await go(p, '#chat'); m.mark('start');
    const f = field(p); await f.click(); await f.type('আমার স্বামী মারা গেছেন। দুই ছেলে আর এক মেয়ে আছে। দেবর বলছে মেয়েরা জমি পায় না।', {delay:45});
    await p.keyboard.press('Enter'); m.mark('waitFrom');
    await p.locator('text=এই উত্তর কেন?').last().waitFor({timeout:90000}); m.mark('waitTo'); await wait(2500);
    await scrollBy(p, 500); await wait(1500);
    const why = p.locator('text=এই উত্তর কেন?').last(); if (await why.isVisible().catch(() => false)) { await why.click(); await wait(1000); await scrollBy(p, 400); }
    await wait(3000); m.mark('end');
  });
  await scene('s3', async (p, m) => {
    await go(p, '#khata'); m.mark('start');
    const f = p.locator('#view input').first(); await f.click(); await f.type('আজ সমিতিতে ১০০ টাকা জমা দিলাম', {delay:70});
    await p.click('#view button:text-is("জিজ্ঞাসা")');
    const seal = p.locator('button:has-text("হ্যাঁ, সিল করুন")'); await seal.waitFor({timeout:60000}); await wait(3000);
    await seal.click(); await wait(4500); m.mark('end');
  });
  await scene('s4', async (p, m) => {
    await go(p, '#lens'); m.mark('start'); await wait(800);
    await p.click('#view button:has-text("হেবা দলিলের খসড়া")'); await wait(2500); m.mark('waitFrom');
    await p.locator('text=সই করবেন না').first().waitFor({timeout:90000}); m.mark('waitTo'); await wait(3000);
    await scrollBy(p, 450); await wait(3500); m.mark('end');
  });
  await scene('s5', async (p, m) => {
    await go(p, '#rehearse'); m.mark('start'); await wait(1500);
    await p.click('#view button:has-text("দেবর জমির ভাগ দিচ্ছে না"), #view a:has-text("দেবর জমির ভাগ দিচ্ছে না")'); await wait(4000);
    m.mark('opening');
    const f = field(p); await f.click(); await f.type('আমার স্বামীর জমিতে আইন অনুযায়ী আমার অংশ আছে। আমি লিগ্যাল এইডে যাব।', {delay:45});
    await p.keyboard.press('Enter'); await wait(1200); m.mark('waitFrom');
    await p.waitForFunction(() => [...document.querySelectorAll('.bub.them')].filter((b) => b.innerText.trim().length > 30).length >= 2, null, {timeout:90000}); m.mark('waitTo'); await wait(2000); await scrollBy(p, 600); await wait(4000); m.mark('end');
  });
  await scene('s6', async (p, m) => {
    await go(p, '#sense'); await wait(4000); m.mark('start');
    const f = p.locator('#view textarea').first(); await f.click(); await f.type('স্বামী আজ রাতে আবার মারবে বলেছে, আমি খুব ভয় পাচ্ছি', {delay:80});
    await wait(3500); await scrollBy(p, 650); await wait(4000); m.mark('end');
  });
  await scene('s7', async (p, m) => { await go(p, '#safety'); m.mark('start'); await wait(4000); await scrollBy(p, 400); await wait(3000); m.mark('end'); });
  fs.writeFileSync(`raw/marks${ONLY.length ? '-' + ONLY.join('-') : ''}.json`, JSON.stringify(marks, null, 1));
})();
