import { access } from 'node:fs/promises';
for (const file of ['daemon/server.mjs','designer-ui/server.mjs','designer-ui/index.html','pipeline.json','start-haven.bat']) await access(file);
console.log('Haven Woods build OK: required runtime files present');
