const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),cp=require('node:child_process');
const source=path.resolve(__dirname,'..');
function fixture(t){
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'aloha-build-contract-'));
  const copy=(from,to)=>{
    fs.mkdirSync(to,{recursive:true});
    for(const entry of fs.readdirSync(from,{withFileTypes:true})){
      if(entry.isSymbolicLink()||entry.name==='assets')continue;
      const input=path.join(from,entry.name),output=path.join(to,entry.name);
      if(entry.isDirectory())copy(input,output);
      else if(/\.(js|css)$/.test(entry.name))fs.copyFileSync(input,output);
    }
  };
  fs.copyFileSync(path.join(source,'build.cjs'),path.join(dir,'build.cjs'));
  copy(path.join(source,'src'),path.join(dir,'src'));
  t.after(()=>{
    assert.equal(path.dirname(fs.realpathSync(dir)),fs.realpathSync(os.tmpdir()));
    assert.ok(path.basename(dir).startsWith('aloha-build-contract-'));
    fs.rmSync(dir,{recursive:true});
  });
  return {dir,build:()=>cp.spawnSync(process.execPath,['build.cjs'],{cwd:dir,encoding:'utf8'})};
}
test('published code builds without private templates, media or the operating baseline',t=>{
  const f=fixture(t),first=f.build();assert.equal(first.status,0,first.stderr);
  const page=fs.readFileSync(path.join(f.dir,'dist/pages/aws-native.js'),'utf8');
  assert.equal(page.split('/* Site punch inspections.').length-1,1);
  assert.match(page,/visionCompareGroups/);
  const second=f.build();assert.equal(second.status,0,second.stderr);
  assert.equal(fs.readFileSync(path.join(f.dir,'dist/pages/aws-native.js'),'utf8'),page);
});
test('a rebuild refuses to overwrite an edited generated file',t=>{
  const f=fixture(t),first=f.build();assert.equal(first.status,0,first.stderr);
  const page=path.join(f.dir,'dist/pages/aws-native.js');fs.appendFileSync(page,'\n// local edit\n');
  const result=f.build();assert.notEqual(result.status,0);assert.match(result.stderr,/refusing to overwrite/);
  assert.ok(fs.readFileSync(page,'utf8').endsWith('// local edit\n'));
});
