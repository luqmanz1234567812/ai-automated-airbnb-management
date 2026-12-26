const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('https://fsbo.com/search/list/bakersfield-ca', {waitUntil:'networkidle', timeout: 60000});
  const links = [...new Set(await p.$$eval('a', as => as.map(a=>a.href).filter(h=>/fsbo\.com\/search\/\d/.test(h))))];
  console.log(links.length);
  for (const l of links) {
    try { await p.goto(l, {waitUntil:'networkidle', timeout:45000});
      const t = (await p.innerText('body')).replace(/\s+/g,' ');
      const price = (t.match(/(?:AZ|CA) \d{5} \$([\d,]+)/)||[])[1];
      const ests = [...t.matchAll(/Estimate \$([\d,]+)|Zestimate \$([\d,]+)/g)].map(m=>m[1]||m[2]);
      const type = (t.match(/(Single Family|Townhouse|Condo|Mobile|Manufactured|Multi Family|Land)/)||[])[1];
      console.log([l.split('/search/')[1], price, ests.join('/'), type].join(' | '));
    } catch(e) { console.log(l, 'ERR'); }
  }
  await b.close();
})();
