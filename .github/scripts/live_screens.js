// Screenshots of the LIVE site in a fresh browser (no saved copy), so anyone can see exactly what visitors get.
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const B = 'https://herevo.onrender.com';
  for (const [name, w, h, hash, lang] of [['phone-home-en', 390, 844, '#home', 'en'], ['phone-home-bn', 390, 844, '#home', 'bn'], ['desktop-home', 1440, 900, '#home', 'en'], ['desktop-command', 1440, 900, '#command', 'en']]) {
    const ctx = await b.newContext({viewport: {width: w, height: h}});
    const p = await ctx.newPage();
    await p.goto(`${B}/?lang=${lang}${hash}`, {waitUntil: 'networkidle', timeout: 120000});
    await p.waitForTimeout(2500);
    await p.screenshot({path: `shots/${name}.png`, fullPage: true});
    console.log(name, 'title:', await p.title(), '| heading:', (await p.locator('h1').first().textContent().catch(() => '')).trim());
    await ctx.close();
  }
  await b.close();
})();
