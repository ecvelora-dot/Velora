from playwright.sync_api import sync_playwright
import time, urllib.parse as Q
R={'ok':0,'fail':0}
def ok(c,m): R['ok' if c else 'fail']+=1; print(('OK    ' if c else 'FALLA ')+m)
B='http://localhost:8787/'
def admin_login(pg):
    pg.click('#toAdmin'); pg.fill('#aform [name=email]','admin@velora.test'); pg.fill('#aform [name=password]','ClaveDePrueba-123'); pg.click('#aGo'); pg.wait_for_timeout(2500)
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(viewport={'width':1366,'height':900}); pg=ctx.new_page()
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    print('== Cliente ==')
    # estado de carga del catálogo (respuesta lenta)
    pg.route('**/api/catalog',lambda r:(time.sleep(1.5),r.continue_()))
    pg.goto(B,wait_until='commit')
    try: pg.wait_for_function("document.querySelector('#grid')&&document.querySelector('#grid').innerText.indexOf('Cargando el catálogo')>-1",timeout=1500); seen=True
    except Exception: seen=False
    ok(seen,'mientras carga dice "Cargando el catálogo…" (no "sin productos")')
    pg.wait_for_timeout(1500); pg.unroute('**/api/catalog')
    ok(pg.locator('#grid [data-add]').count()>20,'catálogo cargado (%d botones de compra)'%pg.locator('#grid [data-add]').count())
    pg.locator('[data-add="am4"]').first.click(); pg.locator('[data-add="ci0"]').first.click(); pg.wait_for_timeout(200)
    pg.reload(); pg.wait_for_timeout(1800)
    ok(pg.inner_text('#cartCount')=='2','el carrito se conserva al recargar la página')
    pg.click('#openCart'); pg.fill('#fName','Lu'); pg.check('#fGift'); pg.fill('#fGiftMsg','Feliz día')
    n=len(ctx.pages); pg.click('#sendWA'); pg.wait_for_timeout(600)
    ok(pg.locator('#authModal.on').count()==0 and len(ctx.pages)==n and pg.locator('#ePhone:visible').count()==1,'sin número: lo pide en el carrito, NO pide cuenta ni abre WhatsApp')
    pg.fill('#fPhone','0991112233')
    ok(pg.locator('#drawer.on').count()==1 and pg.is_checked('#fGift'),'el carrito conserva todo mientras completa el número')
    urls=[]; ctx.on('request',lambda r: urls.append(r.url) if 'api.whatsapp.com/send' in r.url else None)
    with ctx.expect_page() as wa: pg.click('#sendWA')
    wa.value.wait_for_timeout(1500); msg=Q.unquote(urls[-1]) if urls else ''; wa.value.close()
    ok('V-' in msg and 'Es para regalo' in msg and 'Feliz día' in msg,'WhatsApp con número de pedido, regalo y tarjeta')
    pg.click('#doneBtn'); pg.wait_for_timeout(300)
    ok(pg.inner_text('#cartCount')=='0','carrito vacío después de enviar')
    pg.reload(); pg.wait_for_timeout(1800); ok(pg.inner_text('#cartCount')=='0','y sigue vacío al recargar (no se reenvía)')
    ok(pg.locator('#hdrMe:visible').count()==0 and pg.locator('#hdrAcc:visible').count()==0,'el cliente no ve cuenta ni "Salir" en la cabecera')
    pg.locator('[data-add="ga1"]').first.click(); pg.click('#openCart'); pg.wait_for_timeout(300)
    ok(pg.input_value('#fName')=='Lu' and pg.input_value('#fPhone')=='0991112233','siguiente compra: nombre y número ya llenos')
    pg.click('#closeCart')
    # cliente por URL al panel
    pg.goto(B+'#panel'); pg.wait_for_timeout(1500); ok(pg.locator('#admin.hidden').count()==1,'escribir #panel en la dirección no abre el panel')

    print('== Admin ==')
    pg.goto(B); pg.wait_for_timeout(1500); pg.evaluate("localStorage.clear()")
    admin_login(pg)
    ok(pg.locator('#admin:not(.hidden)').count()==1 and 'Todo guardado' in pg.inner_text('#syncState'),'admin entra al panel con indicador "Todo guardado"')
    pg.click('.side .nav[data-view="pedidos"]'); pg.wait_for_timeout(500)
    card=pg.locator('.order',has_text='Lu').first
    ok('Para regalo' in card.inner_text() and '+593 99 111 2233' in card.inner_text(),'el pedido del cliente aparece con regalo y su número')
    card.locator('[data-to="confirmado"]').click(); pg.wait_for_timeout(1500)
    ok('Todo guardado' in pg.inner_text('#syncState'),'confirmar guarda y el indicador vuelve a "Todo guardado"')
    # inventario: publicar en masa 25 productos (lotes)
    pg.click('.side .nav[data-view="inventario"]'); pg.wait_for_timeout(500)
    pg.locator('[data-selall]').check(); pg.wait_for_timeout(200); pg.click('[data-bulk="off"]'); pg.wait_for_timeout(4000)
    st=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.length)")
    ok(st==0,'ocultar TODOS los productos a la vez se guarda completo por lotes (publicados en tienda: %d)'%st)
    pg.locator('[data-selall]').check(); pg.wait_for_timeout(200); pg.click('[data-bulk="on"]'); pg.wait_for_timeout(4000)
    st=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.length)")
    ok(st>=29,'volver a publicar todos funciona (%d)'%st)
    # editar precio y stock en la tabla
    pi=pg.locator('[data-pv="am4"]'); pi.fill('12.5'); pi.press('Tab'); pg.wait_for_timeout(1500)
    sv=pg.locator('[data-sv="am4"]'); sv.fill('40'); sv.press('Tab'); pg.wait_for_timeout(1500)
    pr=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.find(p=>p.id==='am4'))")
    ok(pr['price']==12.5 and pr['stock']==40,'precio y stock editados en la tabla llegan a la tienda (%s, %s)'%(pr['price'],pr['stock']))
    # cambiar foto desde Editar
    import base64,struct,zlib
    def png(w,h):
        raw=b''.join(b'\x00'+b'\xc8\x96\x50'*w for _ in range(h)); c=lambda t,d:struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
        return b'\x89PNG\r\n\x1a\n'+c(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+c(b'IDAT',zlib.compress(raw))+c(b'IEND',b'')
    open('/tmp/foto.png','wb').write(png(900,1100))
    pg.click('[data-edit="ga5"]'); pg.wait_for_timeout(400)
    pg.set_input_files('#file','/tmp/foto.png'); pg.wait_for_timeout(1200)
    pg.click('#mSave'); pg.wait_for_timeout(2500)
    img=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.find(p=>p.id==='ga5').img)")
    ok(img.startswith('/api/img/ga5'),'cambiar la foto desde Editar se guarda y se sirve aparte: '+img[:28])
    # crear producto nuevo
    pg.click('[data-new="1"]:visible'); pg.wait_for_timeout(400)
    f=pg.locator('#pform'); f.locator('[name=name]').fill('Aretes de prueba'); f.locator('[name=price]').fill('7'); f.locator('[name=stock]').fill('5')
    pg.set_input_files('#file','/tmp/foto.png'); pg.wait_for_timeout(1000)
    if f.locator('[name=pub]').count(): f.locator('[name=pub]').check()
    pg.click('#mSave'); pg.wait_for_timeout(2500)
    ok(pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>!!j.products.find(p=>p.name==='Aretes de prueba'))"),'crear producto nuevo con foto lo publica en la tienda')
    # sin conexión: indicador de error y reintento
    ctx.set_offline(True); sv=pg.locator('[data-sv="am4"]'); sv.fill('41'); sv.press('Tab'); pg.wait_for_timeout(1500)
    ok('Sin guardar' in pg.inner_text('#syncState'),'sin internet: el indicador avisa "Sin guardar"')
    ctx.set_offline(False); sv=pg.locator('[data-sv="am4"]'); sv.fill('42'); sv.press('Tab'); pg.wait_for_timeout(2000)
    pr=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.find(p=>p.id==='am4').stock)")
    ok(pr==42 and 'Todo guardado' in pg.inner_text('#syncState'),'al volver internet se guarda el último valor (%s)'%pr)
    # analítica, clientes, reset
    pg.click('.side .nav[data-view="analitica"]'); pg.wait_for_timeout(1500)
    ok(pg.locator('#v-analitica .chart').count()==1,'Analítica carga')
    pg.click('.side .nav[data-view="clientes"]'); pg.wait_for_timeout(1500)
    pg.fill('#cuQ','0991112233'); pg.wait_for_timeout(200); pg.locator('.cu-h').first.click(); pg.wait_for_timeout(1200)
    lk=pg.locator('#v-clientes a[href*="wa.me/593991112233"]')
    ok(lk.count()==1 and pg.locator('#v-clientes [data-rst]').count()==0,'cliente por número: botón "Escribir por WhatsApp" (sin contraseña que restablecer)')
    # mi tienda: whatsapp inválido
    pg.click('.side .nav[data-view="ajustes"]'); pg.wait_for_timeout(400)
    ok(pg.locator('#pwAdmin').count()==1,'Mi tienda tiene "Cambiar contraseña" para el admin')
    # sesión del admin vencida
    ctx.clear_cookies(); pg.click('.side .nav[data-view="inventario"]'); pg.wait_for_timeout(300)
    sv=pg.locator('[data-sv="am4"]'); sv.fill('43'); sv.press('Tab'); pg.wait_for_timeout(1800)
    ok(pg.locator('#admin.hidden').count()==1 and 'venció' in pg.inner_text('#toast'),'sesión del admin vencida: avisa y vuelve a la tienda')
    print('errores JS:',errs)
    # celular
    m=b.new_page(viewport={'width':390,'height':844}); m.goto(B); m.wait_for_timeout(1500); m.screenshot(path='/tmp/m_home.png')
    m.locator('[data-add="am1"]').first.click(); m.click('#openCart'); m.wait_for_timeout(500); m.screenshot(path='/tmp/m_cart.png')
    b.close()
print('\nRESULTADO UI: %d OK, %d FALLAS'%(R['ok'],R['fail']))
