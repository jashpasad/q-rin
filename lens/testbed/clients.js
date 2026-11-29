// Client population: "modern" clients offer hybrid ML-KEM, "legacy" clients do not.
// Usage: node clients.js '<json array of {port, sni, modern, legacy}>'
const tls = require('tls');
const PROFILES = {
  modern: 'X25519MLKEM768:X25519:P-256',
  legacy: 'X25519:P-256',
};
const jobs = JSON.parse(process.argv[2]);
function connect(port, sni, profile) {
  return new Promise(res => {
    const c = tls.connect({ port, host: '127.0.0.1', servername: sni, rejectUnauthorized: false,
                            ecdhCurve: PROFILES[profile] }, () => { c.write('GET / HTTP/1.1\r\n\r\n'); });
    c.on('data', () => c.end());
    c.on('close', () => res());
    c.on('error', () => res());
  });
}
(async () => {
  for (const j of jobs) {
    for (let i = 0; i < j.modern; i++) await connect(j.port, j.sni, 'modern');
    for (let i = 0; i < j.legacy; i++) await connect(j.port, j.sni, 'legacy');
  }
  console.log('done');
})();
