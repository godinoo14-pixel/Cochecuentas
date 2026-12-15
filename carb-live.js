/* CocheCuentas · plan B de precios de carburantes (15/12/2026).
   Si carb/*.json no está publicado (el servicio del Ministerio no responde a los servidores de GitHub),
   se piden los precios oficiales directamente al Ministerio desde el navegador del visitante
   (energia.serviciosmin.gob.es, que permite CORS) y se calculan los mismos ficheros que .github/carb/build.py.
   Si carb/ existe, no hace nada. */
(function () {
  var API = 'https://energia.serviciosmin.gob.es/ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/';
  var F = [['g95', 'Precio Gasolina 95 E5'], ['gA', 'Precio Gasoleo A'], ['g98', 'Precio Gasolina 98 E5'],
    ['glp', 'Precio Gases licuados del petróleo'], ['gP', 'Precio Gasoleo Premium'], ['gnc', 'Precio Gas Natural Comprimido']];
  var orig = window.fetch.bind(window), full = null, provs = {};
  function num(s) { if (!s || !String(s).trim()) return null; var v = parseFloat(String(s).replace(',', '.')); return isNaN(v) ? null : v; }
  function title(s) { return String(s || '').trim().toLowerCase().replace(/(^|[\s\-\/(])([a-záéíóúüñàèòç])/g, function (m, a, b) { return a + b.toUpperCase(); }); }
  function tit(s) { s = title(s); var m = s.match(/^(.*) \((.*)\)$/); return m ? m[2] + ' ' + m[1] : s; }
  function rot(s) { return String(s || '').trim().toUpperCase().split(/\s+/).map(function (w) { return (w.length <= 2 && /^[A-ZÁÉÍÓÚÑ]+$/.test(w)) ? w : title(w); }).join(' '); }
  function r5(x) { return Math.round(x * 1e5) / 1e5; }
  function r3(x) { return Math.round(x * 1e3) / 1e3; }
  function r4(x) { return Math.round(x * 1e4) / 1e4; }
  function med(a) { a = a.slice().sort(function (x, y) { return x - y; }); var n = a.length, h = n >> 1; return r3(n % 2 ? a[h] : (a[h - 1] + a[h]) / 2); }
  function rowOf(e) {
    if ((e['Tipo Venta'] || 'P') === 'R') return null;
    var lat = num(e['Latitud']), lon = num(e['Longitud (WGS84)']);
    if (lat === null || lon === null || !(lat > 26 && lat < 45 && lon > -19 && lon < 5)) return null;
    var pr = {}, any = false;
    F.forEach(function (f) { var v = num(e[f[1]]); pr[f[0]] = (v && v > 0.3 && v < 5) ? v : null; if (pr[f[0]]) any = true; });
    if (!any) return null;
    return [rot(e['Rótulo']) || 'Sin rótulo', tit(e['Dirección']), tit(e['Municipio']), r5(lat), r5(lon),
      pr.g95, pr.gA, pr.g98, pr.glp, String(e['Horario'] || '').trim(), pr.gP, pr.gnc, e['IDProvincia'], String(e['C.P.'] || '').trim(), tit(e['Provincia'])];
  }
  function build(d) {
    var prov = {}, cell = {}, names = {}, allp = {}, provp = {}, cent = {}, mun = {}, cps = {};
    (d.ListaEESSPrecio || []).forEach(function (e) {
      var row = rowOf(e); if (!row) return;
      var p = row[12], nm = row.pop(); names[p] = nm;
      (prov[p] = prov[p] || []).push(row);
      var c = Math.floor(row[3]) + '_' + Math.floor(row[4]); (cell[c] = cell[c] || []).push(row);
      (cent[p] = cent[p] || []).push([row[3], row[4]]);
      var mk = row[2] + '|' + p; (mun[mk] = mun[mk] || []).push([row[3], row[4]]);
      if (row[13].length === 5) (cps[row[13]] = cps[row[13]] || []).push([row[3], row[4]]);
      [['g95', 5], ['gA', 6], ['g98', 7], ['glp', 8], ['gP', 10], ['gnc', 11]].forEach(function (k) {
        var v = row[k[1]]; if (!v) return;
        (allp[k[0]] = allp[k[0]] || []).push([v, row]);
        provp[p] = provp[p] || {}; (provp[p][k[0]] = provp[p][k[0]] || []).push(v);
      });
    });
    var c2 = function (pts) { var a = 0, b = 0; pts.forEach(function (x) { a += x[0]; b += x[1]; }); return [r4(a / pts.length), r4(b / pts.length)]; };
    var idx = { fecha: d.Fecha, medias: {}, medianas: {}, total: 0, provincias: [], top: {}, celdas: Object.keys(cell).sort(), envivo: true };
    Object.keys(allp).forEach(function (k) {
      var xs = allp[k], s = 0; xs.forEach(function (x) { s += x[0]; });
      idx.medias[k] = r3(s / xs.length); idx.medianas[k] = med(xs.map(function (x) { return x[0]; }));
      idx.top[k] = xs.slice().sort(function (a, b) { return a[0] - b[0]; }).slice(0, 10).map(function (x) { var r = x[1]; return [x[0], r[0], r[2], names[r[12]], r[3], r[4]]; });
    });
    Object.keys(prov).forEach(function (p) { idx.total += prov[p].length; });
    idx.provincias = Object.keys(cent).map(function (p) {
      var cc = c2(cent[p]), m = {}; Object.keys(provp[p] || {}).forEach(function (k) { m[k] = med(provp[p][k]); });
      return [p, names[p], cc[0], cc[1], cent[p].length, m];
    }).sort(function (a, b) { return a[1].localeCompare(b[1]); });
    var lug = { m: Object.keys(mun).map(function (k) { var s = k.split('|'); return [s[0], names[s[1]]].concat(c2(mun[k])); })
      .sort(function (a, b) { return a[0] === b[0] ? a[1].localeCompare(b[1]) : (a[0] < b[0] ? -1 : 1); }), cp: {} };
    Object.keys(cps).sort().forEach(function (cp) { lug.cp[cp] = c2(cps[cp]); });
    return { idx: idx, prov: prov, cell: cell, lug: lug };
  }
  function hoy() { return new Date().toISOString().slice(0, 10); }
  function getFull() {
    if (!full) full = orig(API).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
      var b = build(d);
      try { localStorage.setItem('cc_carb_idx', JSON.stringify({ d: hoy(), j: b.idx })); } catch (e) { }
      return b;
    });
    return full;
  }
  function getProv(p) {
    if (!provs[p]) provs[p] = orig(API + 'FiltroProvincia/' + p).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
      var out = []; (d.ListaEESSPrecio || []).forEach(function (e) { var r = rowOf(e); if (r) { r.pop(); out.push(r); } }); return out;
    });
    return provs[p];
  }
  function resp(obj) { return new Response(JSON.stringify(obj), { status: 200, headers: { 'Content-Type': 'application/json' } }); }
  function live(path) {
    var m;
    if ((m = path.match(/^carb\/p(\d{2})\.json$/))) return getProv(m[1]).then(resp);
    if (path === 'carb/index.json') {
      try { var c = JSON.parse(localStorage.getItem('cc_carb_idx') || 'null'); if (c && c.d === hoy()) return Promise.resolve(resp(c.j)); } catch (e) { }
      // la descarga completa (~12 MB) solo en las páginas de precios; en el resto, si no hay copia del día, se deja como estaba
      if (!/gasolineras-baratas|llenar-deposito/.test(location.pathname)) return null;
      return getFull().then(function (b) { return resp(b.idx); });
    }
    if (path === 'carb/lugares.json') return getFull().then(function (b) { return resp(b.lug); });
    if ((m = path.match(/^carb\/g\/(-?\d+_-?\d+)\.json$/))) return getFull().then(function (b) { return resp(b.cell[m[1]] || []); });
    return null;
  }
  window.fetch = function (input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var path = url.replace(location.origin + '/', '').replace(/^\//, '').split('?')[0];
    if (!/^carb\//.test(path)) return orig(input, init);
    return orig(input, init).then(function (r) {
      if (r.ok && (r.headers.get('content-type') || '').indexOf('json') >= 0) return r;
      return live(path) || r;
    }, function (err) { var l = live(path); if (l) return l; throw err; });
  };
})();
