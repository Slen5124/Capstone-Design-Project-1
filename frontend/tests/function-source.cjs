const vm=require('node:vm');
module.exports=function functionSource(source,marker){const start=source.indexOf(marker);if(start<0)throw Error('Missing '+marker);for(let end=start;end<source.length;end++){if(source[end]!=='}')continue;const part=source.slice(start,end+1).trim();try{new vm.Script('('+part+')');return part;}catch{}}throw Error('Unclosed '+marker);};
