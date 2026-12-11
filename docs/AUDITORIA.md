# Auditoría del backend · 11 dic 2026

## Fallas encontradas y corregidas
| # | Falla | Riesgo | Corrección |
|---|---|---|---|
| 1 | El admin guardaba el stock completo de un producto | Si un cliente compraba mientras el admin editaba, la venta se "borraba" y se vendía de más | El stock se envía como **diferencia** (`_base`); el servidor suma/resta sobre el valor real |
| 2 | Número de pedido calculado antes de guardar | Con compras simultáneas, dos pedidos chocaban y uno fallaba | El número se calcula **dentro de la transacción** (columna `nonce`) |
| 3 | Bloqueo de login por correo | Un extraño podía dejar al admin afuera escribiendo 5 claves malas | Bloqueo por **correo + conexión** (5) y por conexión (20) |
| 4 | Sin freno a pedidos | Un bot podía "reservar" todo el stock con pedidos falsos | Máximo **6 pedidos / 15 min** por conexión |
| 5 | Fotos subidas en el panel viajaban dentro del catálogo | Con muchas fotos, la tienda cargaría megas en cada visita | Se sirven aparte en `/api/img/…` con caché de 1 año |
| 6 | Panel limitado a 500 pedidos | Métricas del mes incorrectas al crecer | Carga 120 días + todos los pendientes |
| 7 | Tablas que crecían para siempre | Sesiones, intentos e historial sin límite | **Limpieza diaria automática** (cron 08:00 UTC) |
| 8 | Faltaban índices | Consultas lentas al crecer | Índices en usuario, estado, nonce e intentos |
| 9 | Stock con lógica de "deshacer" manual | Frágil ante errores | La regla `CHECK(stock >= 0)` + transacción de D1 lo garantiza |

## Pruebas superadas
- Permisos: visitante 401, cliente 403 en el panel, registro ignora `role`, nadie se registra con el correo admin.
- Precio manipulado desde el navegador: se ignora, el servidor calcula el total.
- 15 compras simultáneas por 2 unidades: se venden 2, stock nunca negativo.
- 25 compras simultáneas: 25 pedidos con números únicos.
- 100 visitas simultáneas al catálogo: p95 ≈ 0,2 s (local).
- 5.000 pedidos históricos: panel carga en ≈ 40 ms; numeración sigue bien.
- Flujo completo en navegador: carrito → cuenta → pedido → WhatsApp → admin confirma, cobra, cancela (stock vuelve).

## Límites a vigilar (plan gratis de Cloudflare)
- **CPU por petición (10 ms):** el login usa cifrado fuerte y puede acercarse al límite. Si en *Observabilidad* aparecen errores 1102 en `/api/auth/login`, conviene el plan Workers Paid (USD 5/mes).
- **D1 gratis:** 5 M lecturas y 100 k escrituras al día, 5 GB. Equivale a miles de pedidos diarios; sobra para esta tienda.
- **Fotos:** guardadas en la base (máx. ~400 KB cada una). Si el catálogo pasa de ~500 productos con foto propia, migrar a R2.
- **Panel:** si se superan ~3.000 pedidos en 120 días, mover las métricas al servidor.

## Respaldo
D1 guarda historial automático (Time Travel): Base de datos → velora-db → Time Travel. Además:
`npx wrangler d1 export velora-db --remote --output=respaldo.sql`
