// Guarda las listas de cada "casa" en Upstash Redis (integración gratuita de Vercel).
// GET  /api/lists?c=CODIGO          -> { lists: { id: {name, created, items} } }
// PUT  /api/lists?c=CODIGO {id,list} -> guarda una lista (list = null la borra)
// Acepta los nombres que pone la integración de Vercel (KV_REST_API_*), los de Upstash
// (UPSTASH_REDIS_REST_*), esos mismos con cualquier prefijo, y como último recurso
// la URL redis(s)://default:TOKEN@host que también da Upstash.
const env = process.env;
const clean = (v) => (v || '').trim().replace(/^['"]|['"]$/g, '').trim();
const find = (suffixes) => {
  for (const s of suffixes) if (clean(env[s])) return clean(env[s]);
  const k = Object.keys(env).find((k) => clean(env[k]) && suffixes.some((s) => k.endsWith('_' + s)));
  return k ? clean(env[k]) : '';
};
let URL_ = find(['KV_REST_API_URL', 'UPSTASH_REDIS_REST_URL', 'REDIS_REST_URL']);
let TOKEN = find(['KV_REST_API_TOKEN', 'UPSTASH_REDIS_REST_TOKEN', 'REDIS_REST_TOKEN']);
if (!URL_ || !TOKEN) {
  const r = find(['REDIS_URL', 'KV_URL']);
  const m = r.match(/^rediss?:\/\/[^:]*:([^@]+)@([^:/]+)/);
  if (m) { URL_ = URL_ || 'https://' + m[2]; TOKEN = TOKEN || decodeURIComponent(m[1]); }
}
if (URL_ && !/^https?:\/\//.test(URL_)) URL_ = 'https://' + URL_.replace(/^rediss?:\/\//, '').replace(/:\d+$/, '');
URL_ = URL_.replace(/\/+$/, '');

async function redis(cmd) {
  const r = await fetch(URL_, {
    method: 'POST',
    headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(cmd),
  });
  const text = await r.text();
  let j;
  try { j = JSON.parse(text); } catch { throw new Error(`Upstash respondió ${r.status}: ${text.slice(0, 120)}`); }
  if (j.error) throw new Error(`Upstash: ${j.error}`);
  return j.result;
}

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (!URL_ || !TOKEN) {
    return res.status(500).json({ error: 'Falta conectar la base de datos Upstash Redis en Vercel (Storage).' });
  }
  // Modo PIN (opcional): si en Vercel existe la variable APP_PIN, todos los dispositivos
  // que escriban ese PIN comparten las mismas listas, sin enlaces ni códigos.
  const PIN = clean(env.APP_PIN);
  let key;
  try {
    if (PIN) {
      const ip = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim() || 'x';
      const failKey = `lc:fail:${ip}`;
      if (Number(await redis(['GET', failKey])) >= 20) {
        return res.status(429).json({ error: 'Demasiados intentos con PIN incorrecto. Espera 15 minutos.' });
      }
      let given = '';
      try { given = decodeURIComponent(String(req.headers['x-pin'] || '')); } catch {}
      if (given !== PIN) {
        if (given) { await redis(['INCR', failKey]); await redis(['EXPIRE', failKey, 900]); }
        return res.status(401).json({ error: given ? 'PIN incorrecto' : 'Hace falta el PIN', pin: true });
      }
      key = 'lc:casa';
    } else {
      const code = String(req.query.c || '');
      if (!/^[a-z0-9]{8,40}$/.test(code)) return res.status(400).json({ error: 'Código no válido' });
      key = `lc:${code}`;
    }

    if (req.method === 'GET') {
      const flat = (await redis(['HGETALL', key])) || [];
      const lists = {};
      for (let i = 0; i < flat.length; i += 2) {
        try { lists[flat[i]] = JSON.parse(flat[i + 1]); } catch {}
      }
      return res.status(200).json({ lists, pin: !!PIN });
    }

    if (req.method === 'PUT' || req.method === 'POST') {
      const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : req.body || {};
      const id = String(body.id || '');
      if (!/^[a-z0-9]{4,20}$/.test(id)) return res.status(400).json({ error: 'Lista no válida' });
      if (body.list) {
        const l = body.list;
        const value = JSON.stringify({
          name: String(l.name || 'Lista').slice(0, 60),
          created: Number(l.created) || Date.now(),
          items: l.items && typeof l.items === 'object' ? l.items : {},
        });
        if (value.length > 300000) return res.status(413).json({ error: 'Lista demasiado grande' });
        await redis(['HSET', key, id, value]);
      } else {
        await redis(['HDEL', key, id]);
      }
      await redis(['EXPIRE', key, 60 * 60 * 24 * 400]); // se borra tras ~13 meses sin usar
      return res.status(200).json({ ok: true });
    }

    res.setHeader('Allow', 'GET, PUT');
    return res.status(405).json({ error: 'Método no permitido' });
  } catch (e) {
    let host = '';
    try { host = new URL(URL_).host; } catch {}
    return res.status(502).json({ error: `No se pudo usar la base de datos (${host || 'URL no válida'}): ${e.message}` });
  }
}
