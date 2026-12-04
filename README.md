# Lista de la compra (Mercadona)

App web para apuntar la compra desde el móvil, con los 4.425 productos de Mercadona
(nombre, foto, formato y precio orientativo), varias listas y sincronización entre dispositivos.

## Estructura

- `index.html`: la app entera (HTML + CSS + JS, sin dependencias).
- `catalog.json`: catálogo de productos (descargado de tienda.mercadona.es el 04/12/2026).
- `img/s0.webp … s44.webp`: fotos de los productos agrupadas en hojas de 100.
- `api/lists.js`: función de Vercel que guarda las listas en Upstash Redis.
- `manifest.webmanifest`, `icon-*.png`: para instalarla en la pantalla de inicio.

## Desplegar en Vercel

1. Sube esta carpeta a un repositorio de GitHub (o usa la CLI, paso 6).
2. En vercel.com: **Add New… → Project → Import** ese repositorio. Framework: **Other**.
   No hace falta build ni ningún comando: pulsa **Deploy**.
3. En el proyecto: **Storage → Create Database → Upstash (Redis)**, plan gratuito, y
   conéctala al proyecto. Esto añade solas las variables `KV_REST_API_URL` y `KV_REST_API_TOKEN`.
4. **Deployments → ⋯ → Redeploy** para que la función lea esas variables.
5. Abre la URL en el móvil. En Safari: Compartir → *Añadir a pantalla de inicio*;
   en Chrome: ⋮ → *Instalar aplicación*.

6. (Alternativa sin GitHub) Con Node instalado, dentro de esta carpeta:
   `npx vercel` (primer despliegue) y `npx vercel --prod` (producción). Luego los pasos 3 y 4.

## Sincronizar dispositivos

La primera vez se crea un código de casa y la dirección queda como `…/?casa=CODIGO`.
Menú **⋯ → Usar en otro móvil u ordenador → Copiar enlace** y ábrelo en el otro dispositivo
(o pega allí el enlace en «Usar esas listas»). Quien tenga el enlace ve y edita las mismas listas,
así que compártelo solo con tu casa. Los cambios llegan a los demás en unos 4 segundos.

## Actualizar el catálogo

Los precios cambian; para refrescar `catalog.json` y las fotos hay que volver a descargar
la API pública de tienda.mercadona.es y regenerar las hojas de `img/`.
