// Run node tests/check_youtube_links.cjs. Which links the video page accepts.
const assert=require('node:assert/strict'),path=require('node:path')
import(path.join(__dirname,'../senders/room/youtube.js')).then(({parseLink,clock})=>{
 const id='aB3_-xYz901',yes=(t,at=0)=>assert.deepEqual(parseLink(t),{id,at},t),no=t=>assert.equal(parseLink(t),null,t)
 yes('https://www.youtube.com/watch?v='+id);yes('youtube.com/watch?v='+id+'&list=PLx&index=2');yes('http://m.youtube.com/watch?app=desktop&v='+id)
 yes('https://youtu.be/'+id+'?si=abc');yes('https://youtu.be/'+id+'?t=90',90);yes('https://www.youtube.com/watch?v='+id+'&t=1h2m3s',3723)
 yes('https://www.youtube.com/shorts/'+id);yes('https://www.youtube.com/live/'+id+'?feature=share');yes('  https://youtu.be/'+id+'/  ');yes('https://youtu.be/'+id+'?t=<b>')
 for(const t of['','hello','https://youtube.com/','https://www.youtube.com/watch','https://www.youtube.com/watch?v=short','https://www.youtube.com/watch?v='+id+'x',
  'https://www.youtube.com/watch?v='+id+'&v='+id,'https://youtube.com.evil.example/watch?v='+id,'https://evil.example/watch?v='+id,'https://evil.example/youtu.be/'+id,
  'https://youtu.be@evil.example/'+id,'https://me:pw@youtu.be/'+id,'https://youtu.be:8443/'+id,'javascript:alert(1)//youtu.be/'+id,'ftp://youtu.be/'+id,
  'https://youtu.be/'+id+'/more','https://www.youtube.com/shorts/%3Cscript%3E1','https://www.youtube.com/channel/'+id,'https://youtu.be/'+id+' x','https://www.youtube.com/watch?v='+'x'.repeat(600)])no(t)
 assert.deepEqual([0,59.9,60,3725,-5,NaN].map(clock),['0:00','0:59','1:00','1:02:05','0:00','0:00'])
 console.log('Watch, youtu.be, shorts and live links accepted, 20 others refused')
}).catch(e=>{console.error(e);process.exit(1)})
