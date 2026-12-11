from playwright.sync_api import sync_playwright
import time
R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def cliente(pg,tag):
    pg.goto('http://localhost:8787/'); pg.wait_for_selector('#grid [data-add]')
    pg.click('#hdrMe' if pg.is_visible('#hdrMe') else '#hdrAcc'); pg.wait_for_selector('#authModal.on'); pg.click('#aSwap'); pg.wait_for_selector('#aform [name=name]:visible')
    pg.fill('#aform [name=name]','Ana'); pg.fill('#aform [name=email]','ana%s%d@x.com'%(tag,int(time.time()*1000))); pg.fill('#aform [name=password]','claveAna123'); pg.click('#aGo'); pg.wait_for_timeout(1500)
def armar(pg):
    pg.locator('#grid [data-add]').first.click(); pg.wait_for_timeout(150); pg.click('#openCart'); pg.wait_for_timeout(300); pg.fill('#fName','Ana')
with sync_playwright() as p:
    b=p.chromium.launch()
    # 1) Computadora: se abre pestaña nueva con WhatsApp + botón de respaldo
    ctx=b.new_context(viewport={'width':1366,'height':860}); pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    cliente(pg,'pc'); armar(pg)
    with ctx.expect_page() as w: pg.click('#sendWA')
    nw=w.value; nw.wait_for_timeout(1500)
    ok('wa.me' in nw.url or 'whatsapp' in nw.url,'computadora: se abre WhatsApp en pestaña nueva (%s)'%nw.url[:40])
    href=pg.get_attribute('#openWA','href') or ''
    ok(href.startswith('https://wa.me/') and 'text=' in href,'computadora: aparece botón "Abrir WhatsApp" de respaldo con el mensaje')
    ok(not errs,'computadora: sin errores JS %s'%errs)
    ctx.close()
    # 2) Celular (iPhone): sin ventana emergente, va directo a WhatsApp en la misma pestaña
    ctx=b.new_context(**p.devices['iPhone 13']); pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    nav=[]; ctx.on('request',lambda r: nav.append(r.url) if ('wa.me' in r.url and r.is_navigation_request()) else None)
    pops=[]; ctx.on('page',lambda x: pops.append(x))
    cliente(pg,'cel'); armar(pg)
    pg.click('#sendWA'); pg.wait_for_timeout(2500)
    ok(any('wa.me' in u for u in nav),'celular: navega a WhatsApp con el pedido')
    ok(len(pops)==0,'celular: no abre ventana emergente (que el navegador bloquearía)')
    ok(not errs,'celular: sin errores JS %s'%errs)
    ctx.close()
    # 3) Navegador que bloquea ventanas: respaldo visible
    ctx=b.new_context(viewport={'width':1366,'height':860}); pg=ctx.new_page()
    pg.add_init_script("window.open=function(){return null}")
    nav=[]; ctx.on('request',lambda r: nav.append(r.url) if ('wa.me' in r.url and r.is_navigation_request()) else None)
    cliente(pg,'blk'); armar(pg); pg.click('#sendWA'); pg.wait_for_timeout(2500)
    ok(any('wa.me' in u for u in nav),'ventana bloqueada: igual llega a WhatsApp en la misma pestaña')
    ctx.close()
    # 4) Admin: mensaje claro
    ctx=b.new_context(viewport={'width':1366,'height':860}); pg=ctx.new_page()
    pg.goto('http://localhost:8787/'); pg.wait_for_selector('#grid [data-add]')
    pg.click('#hdrAcc'); pg.wait_for_selector('#authModal.on'); pg.fill('#aform [name=email]','admin@velora.test'); pg.fill('#aform [name=password]','ClaveDePrueba-123'); pg.click('#aGo'); pg.wait_for_timeout(2000)
    pg.click('#segShop'); pg.wait_for_timeout(400); armar(pg); pg.click('#sendWA'); pg.wait_for_timeout(500)
    ok('cuenta de administrador' in pg.inner_text('body'),'admin: se le explica que use una cuenta de cliente')
    b.close()
print('\nRESULTADO: %d OK, %d fallas'%(R['ok'],R['f']))
