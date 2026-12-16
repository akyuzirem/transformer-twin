// Sayfadaki (index.html) yağlı trafo ısıl hesabını tarayıcısız çalıştırır ve sonucunu
// tests/fixtures/js_reference.json dosyasına yazar. Python modeli bu dosyayla karşılaştırılır.
//
//   node scripts/js-reference.mjs
//
// Sayfanın kodu değişmeden alınır: yük profilleri, ortam, yaşlanma ve simulate() olduğu gibi
// çalıştırılır. Yalnızca ortamın günlük salınımı (5 K) bir değişkene bağlanır, böylece sabit ortamda
// da karşılaştırma yapılabilir. Beklenen parçalar bulunamazsa betik durur.
import { readFileSync, writeFileSync } from 'node:fs'

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8')
const cut = (from, to) => {
  const a = html.indexOf(from), b = html.indexOf(to, a)
  if (a < 0 || b < 0) throw new Error(`Sayfada bulunamadı: ${from} … ${to}`)
  return html.slice(a, b)
}
const defaults = html.match(/^const thermalDefaults=.*$/m)?.[0]
if (!defaults) throw new Error('Sayfada thermalDefaults bulunamadı')
const SWING = 'S.amb+5*Math.cos'
let body = cut('// ---------- load profiles ----------', 'function simDry(')
if (!body.includes(SWING)) throw new Error('Ortam salınımı beklenen biçimde değil')
body = body.replace(SWING, 'S.amb+S.swing*Math.cos')

const make = new Function('S', `const dry=()=>false;const refH=()=>S.paper==='kraft'?98:110;const limH=()=>120
${defaults}
${body}
return {simulate, thermalDefaults}`)

// Ecodesign Kademe 2 tablosu 3150 kVA'ya kadar; üstü sayfadaki ölçekleme kuralıyla.
const loss = (kva) => {
  const table = { 1000: [693, 7600], 2500: [1575, 18500] }
  if (table[kva]) return table[kva]
  const f = (kva / 3150) ** 0.75
  return [Math.round((1980 * f) / 10) * 10, Math.round((23000 * f) / 100) * 100]
}
const CASES = [
  { kva: 1000, prof: 'home', peak: 105, amb: 25, swing: 0, paper: 'kraft' },
  { kva: 1000, prof: 'home', peak: 105, amb: 25, swing: 5, paper: 'kraft' },
  { kva: 1000, prof: 'ind', peak: 130, amb: 30, swing: 0, paper: 'tu' },
  { kva: 2500, prof: 'ev', peak: 120, amb: 20, swing: 0, paper: 'kraft' },
  { kva: 6300, prof: 'home', peak: 110, amb: 25, swing: 0, paper: 'kraft' },
  { kva: 6300, prof: 'pv', peak: 140, amb: 35, swing: 5, paper: 'tu' },
]
const round = (v) => Math.round(v * 1e6) / 1e6
const STEP = 5
const every = (xs) => xs.filter((_, i) => i % STEP === 0).map(round)
const out = CASES.map((c) => {
  const [p0, pk] = loss(c.kva)
  const S = { kind: 'oil', fan: false, ...c, p0, pk, pf: 0.9 }
  const m = make(S)
  const th = m.thermalDefaults(c.kva)
  S.dor = th.dor
  S.dhr = th.dhr
  const r = m.simulate(c.peak)
  return {
    ...c, p0, pk, dor: S.dor, dhr: S.dhr,
    max_h: round(r.maxH), max_o: round(r.maxO), loss_of_life_h: round(r.L),
    // Üçüncü günün her 5. dakikası: üst yağ ve sıcak nokta (°C), ortam (°C)
    o: every(r.o), h: every(r.h), a: every(r.a),
  }
})
writeFileSync(new URL('../tests/fixtures/js_reference.json', import.meta.url), JSON.stringify({
  source: 'index.html simulate()', minutes_per_point: STEP, cases: out,
}))
console.log(out.map((c) => `${c.kva} kVA ${c.prof} ${c.peak}% swing ${c.swing}: θh max ${c.max_h.toFixed(2)} °C, L ${c.loss_of_life_h.toFixed(3)} h`).join('\n'))
