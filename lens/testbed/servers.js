// Mini "bank twin": TLS endpoints with different key-exchange configurations.
// Usage: node servers.js '<json array of {name,port,groups,tls,ciphers,key,cert}>'
const tls = require('tls'), fs = require('fs');
const cfg = JSON.parse(process.argv[2]);
let up = 0;
for (const s of cfg) {
  const opts = {
    key: fs.readFileSync(s.key), cert: fs.readFileSync(s.cert),
    ecdhCurve: s.groups, minVersion: 'TLSv1.2',
    maxVersion: s.tls === '1.2' ? 'TLSv1.2' : 'TLSv1.3',
  };
  if (s.ciphers) opts.ciphers = s.ciphers;
  tls.createServer(opts, sock => { sock.on('error', () => {}); sock.end('HTTP/1.1 200 OK\r\n\r\nok'); })
     .on('tlsClientError', () => {})
     .listen(s.port, '127.0.0.1', () => { if (++up === cfg.length) console.log('ready'); });
}
