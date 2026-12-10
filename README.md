# Lista de la compra (Mercadona)

App web para apuntar la compra desde el móvil, con los 4.425 productos de Mercadona
(nombre, foto, formato y precio orientativo), varias listas y sincronización entre dispositivos.

## Estructura

- `index.html`: la app entera (HTML + CSS + JS, sin dependencias).
- `catalog.json`: catálogo de productos y fecha de la última actualización.
- `scripts/update_catalog.py`: actualiza catálogo, precios y fotos.
- `img/s0.webp … s44.webp`: fotos de los productos agrupadas en hojas de 100.
- `api/lists.js`: función de Vercel que guarda las listas en Upstash Redis.
- `manifest.webmanifest`, `icon-*.png`: para instalarla en la pantalla de inicio.

## Desplegar en Vercel

1. Sube esta carpeta a un repositorio de GitHub (o usa la CLI, paso 6).
2. En vercel.com: **Add New… → Project → Import** ese repositorio. Framework: **Other**.
   No hace falta build ni ningún comando: pulsa **Deploy**.
3. En el proyecto: **Storage → Create Database → Upstash (Redis)**, plan gratuito, y
   conéctala al proyecto. Esto añade solas las variables `KV_REST_API_URL` y `KV_REST_API_TOKEN`.
   Si en Storage no aparece Upstash: entra en https://vercel.com/marketplace/upstash e instala
   «Upstash for Redis» desde ahí, **o** créala fuera de Vercel (siguiente punto).
   **Alternativa manual:** cuenta gratis en https://console.upstash.com → *Create Database*
   (Redis, región Europa) → en la base de datos, apartado **REST API**, copia la URL y el token.
   En Vercel: **Settings → Environment Variables** y añade
   `UPSTASH_REDIS_REST_URL` = la URL (empieza por https://) y `UPSTASH_REDIS_REST_TOKEN` = el token.
4. **Deployments → ⋯ → Redeploy** para que la función lea esas variables.
5. Abre la URL en el móvil. En Safari: Compartir → *Añadir a pantalla de inicio*;
   en Chrome: ⋮ → *Instalar aplicación*.

6. (Alternativa sin GitHub) Con Node instalado, dentro de esta carpeta:
   `npx vercel` (primer despliegue) y `npx vercel --prod` (producción). Luego los pasos 3 y 4.

## Mismas listas en todos tus dispositivos con un PIN (recomendado)

En Vercel → tu proyecto → Settings → Environments → Production → Environment Variables,
añade `APP_PIN` con una clave que solo sepa tu casa (mejor una palabra o 6+ caracteres),
y haz Redeploy. Cada móvil u ordenador pedirá ese PIN la primera vez y después todos verán
y editarán las mismas listas. Tras 20 intentos fallidos se bloquea 15 minutos.

## Sincronizar dispositivos sin PIN (con enlace)

La primera vez se crea un código de casa y la dirección queda como `…/?casa=CODIGO`.
Menú **⋯ → Usar en otro móvil u ordenador → Copiar enlace** y ábrelo en el otro dispositivo
(o pega allí el enlace en «Usar esas listas»). Quien tenga el enlace ve y edita las mismas listas,
así que compártelo solo con tu casa. Los cambios llegan a los demás en unos 4 segundos.

## Actualizar el catálogo y los precios

```
pip install pillow
python3 scripts/update_catalog.py
```

Descarga productos, precios y fotos de varios almacenes de tienda.mercadona.es
(por defecto `mad1,bcn1,vlc1,svq1,alc1`; se cambia con la variable `MERCADONA_WH`),
los junta y reescribe
`catalog.json` e `img/`. **No toca las listas de los usuarios** (están en Upstash y se
guardan por id de producto). Los productos que Mercadona deja de vender se conservan
marcados como «Ya no está a la venta», con su nombre y foto, y no salen en la búsqueda
ni cuentan en el total. Si la descarga sale incompleta (menos de 1.000 productos) el
script se detiene sin cambiar nada. Después, sube los cambios y Vercel despliega solo.
Cada producto conserva su posición en las hojas de fotos (los nuevos van al final) y
`catalog.json` lleva `imgv`, una huella de las fotos: si cambian, los navegadores
descargan las hojas nuevas aunque tuvieran las antiguas guardadas.

## Cómo se guardan los cambios de varios dispositivos

Cada producto de una lista lleva la hora de su último cambio (`u`) y lo que se quita se
recuerda 30 días (`del`). Al guardar, el servidor une la lista recibida con la guardada
producto a producto, así que si dos personas apuntan cosas a la vez no se pierde nada.
Las listas guardadas antes de este cambio se leen y se actualizan sin problema.

