const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const url=process.env.TEST_URL||'http://127.0.0.1:4318';
(async()=>{
  const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  try{
    const context=await browser.newContext({viewport:{width:1600,height:1000}}),page=await context.newPage(),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(url);
    await page.evaluate(()=>{const img=document.createElement('img');img.id='test-broken-photo';img.alt='사진 검사';img.src='/missing-photo-test.png';document.body.append(img);});
    await page.locator('.media-error').waitFor();
    assert.match(await page.locator('.media-error').textContent(),/사진을 불러오지 못/);
    await page.locator('.media-error button').click();await page.locator('.media-error').waitFor();
    await page.evaluate(()=>document.querySelector('#test-broken-photo').src=ALOHA_DATA.photos.lighting);
    await page.waitForFunction(()=>!document.querySelector('.media-error'));
    await page.evaluate(()=>document.querySelector('#test-broken-photo').remove());
    await page.locator('#time-settings').click();
    await page.locator('[name="baseSite"]').selectOption('brea');
    await page.locator('[data-zone="brea"]').fill('America/New_York');
    await page.locator('#time-settings-form .primary').click();
    assert.match(await page.locator('#site-reference-name').textContent(),/브레아/);
    assert.match(await page.locator('#site-time-zone').textContent(),/동부/);
    await page.reload();
    assert.match(await page.locator('#site-reference-zone').textContent(),/America\/New_York/);
    const second=await context.newPage();await second.goto(url);
    await page.locator('#time-settings').click();await page.locator('[name="baseSite"]').selectOption('london-covent');
    await page.locator('#time-settings-form .primary').click();
    await second.waitForFunction(()=>document.querySelector('#site-reference-name').textContent.includes('런던'));
    for(const file of ['00-site-overview.html','01-hq-review.html','02-field-submission.html','03-weekly-report.html']){
      await page.goto(url+'/'+file);
      assert.equal(await page.locator('#time-settings').count(),1,file);
      assert.match(await page.locator('#project-live-time').textContent(),/기준 런던/);
      await page.locator('#time-settings').click();await page.locator('[data-zone="brea"]').fill('Wrong/City');
      await page.locator('#time-settings-form .primary').click();
      assert.match(await page.locator('#time-settings-form .form-error').textContent(),/시간대/);
      await page.locator('#cancel-time-settings').click();
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,file);
    }
    await page.setViewportSize({width:390,height:844});
    for(const file of ['index.html','00-site-overview.html','01-hq-review.html','02-field-submission.html','03-weekly-report.html']){
      await page.goto(url+'/'+file);await page.locator('#time-settings').click();
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,file+' mobile');
      await page.locator('#cancel-time-settings').click();
    }
    await page.goto(url);await page.setViewportSize({width:1600,height:1000});
    await page.screenshot({path:path.join(__dirname,'../qa/time-settings-home.png'),fullPage:true});
    await page.locator('#time-settings').click();
    await page.screenshot({path:path.join(__dirname,'../qa/time-settings-dialog.png'),fullPage:true});
    assert.deepEqual(errors,[]);
    console.log('PASS: all 5 screens, reference switch, custom time zones, reload, cross-tab sync, invalid values, mobile layout');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
