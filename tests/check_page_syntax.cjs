// The other checks read pieces of the phone page, so a slip elsewhere could stop the whole page unseen.
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict')
const html=fs.readFileSync(__dirname+'/../senders/room/index.html','utf8')
let n=0
for(const [,attributes,code] of html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)){
 if(/src=|json/.test(attributes))continue
 new vm.Script(code,{filename:'index.html script '+ ++n,importModuleDynamically:()=>{}})
}
assert(n>0)
console.log('Phone page: '+n+' script parses')
