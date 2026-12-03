const fs=require('node:fs'),path=require('node:path');
const root=__dirname;fs.mkdirSync(path.join(root,'dist'),{recursive:true});fs.cpSync(path.join(root,'src'),path.join(root,'dist'),{recursive:true});
console.log('Built current UI source into dist');
