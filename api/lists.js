// Guarda las listas de cada "casa" en Upstash Redis (integración gratuita de Vercel).
// GET  /api/lists?c=CODIGO          -> { lists: { id: {name, created, items} } }
// PUT  /api/lists?c=CODIGO {id,list} -> guarda una lista (list = null la borra)
const URL_ = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL;
const TOKEN = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN;

async function redis(cmd) {
  const r = await fetch(URL_, {
    method: 'POST',
    headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(cmd),
  });
  const j = await r.json();
  if (j.error) throw new Error(j.error);
  return j.result;
}

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (!URL_ || !TOKEN) {
    return res.status(500).json({ error: 'Falta conectar la base de datos Upstash Redis en Vercel (Storage).' });
  }
  const code = String(req.query.c || '');
  if (!/^[a-z0-9]{8,40}$/.test(code)) return res.status(400).json({ error: 'Código no válido' });
  const key = `lc:${code}`;

  try {
    if (req.method === 'GET') {
      const flat = (await redis(['HGETALL', key])) || [];
      const lists = {};
      for (let i = 0; i < flat.length; i += 2) {
        try { lists[flat[i]] = JSON.parse(flat[i + 1]); } catch {}
      }
      return res.status(200).json({ lists });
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
    return res.status(502).json({ error: 'No se pudo conectar con la base de datos' });
  }
}
