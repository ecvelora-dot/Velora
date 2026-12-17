# Compra sin cuenta: el cliente deja nombre y número en el carrito; el número lo identifica en el panel
import json, time, urllib.request
from playwright.sync_api import sync_playwright
B='http://localhost:8787'; R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def post(path,body,ip='7.7.7.7'):
    rq=urllib.request.Request(B+path,data=json.dumps(body).encode(),headers={'content-type':'application/json','cf-connecting-ip':ip},method='POST')
    try: r=urllib.request.urlopen(rq); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b'{}')
c,r=post('/api/auth/register',{'email':'x%d@x.com'%time.time(),'password':'claveLarga123','name':'X'}); ok(c==410,'ya no se pueden crear cuentas de cliente')
c,r=post('/api/auth/login',{'email':'nuevo%d@x.com'%time.time(),'password':'claveLarga123'}); ok(c==401 and not r.get('created'),'el ingreso ya no crea cuentas')
c,r=post('/api/orders',{'name':'Sin número','delivery':'retiro','items':[{'id':'am1','qty':1}]}); ok(c==400 and 'número' in r.get('error',''),'pedido sin número: lo pide · '+r.get('error',''))
with sync_playwright() as p:
    b=p.chromium.launch()
    ctx=b.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True); pg=ctx.new_page()
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    wa=[]; ctx.on('request',lambda q: wa.append(q.url) if 'api.whatsapp.com/send' in q.url else None)
    pg.goto(B+'/'); pg.wait_for_selector('#grid [data-add]')
    pg.locator('#grid [data-add]').first.click(); pg.wait_for_timeout(200); pg.click('#openCart'); pg.wait_for_timeout(300)
    ok(pg.locator('#fPhone').count()==1 and pg.get_attribute('#fPhone','type')=='tel','el carrito pide "Tu número de WhatsApp" (teclado numérico)')
    pg.fill('#fName','Lucía Andrade'); pg.click('#sendWA'); pg.wait_for_timeout(400)
    ok(pg.locator('#ePhone:visible').count()==1 and pg.locator('#authModal.on').count()==0,'sin número: avisa en el mismo carrito y NO pide cuenta')
    pg.fill('#fPhone','12'); pg.click('#sendWA'); pg.wait_for_timeout(400); ok(pg.locator('#ePhone:visible').count()==1,'número incompleto: avisa')
    pg.fill('#fPhone','099 123 4567'); pg.click('#sendWA'); pg.wait_for_timeout(2500)
    ok(pg.locator('#openWA').count()==1 and any('api.whatsapp.com/send' in u for u in wa),'con nombre y número: registra el pedido y abre WhatsApp sin cuenta')
    oid=pg.inner_text('.done h3')
    # segunda compra con el mismo número escrito distinto: mismo cliente
    pg.goto('about:blank'); pg.goto(B+'/'); pg.wait_for_selector('#grid [data-add]')
    pg.locator('#grid [data-add]').nth(1).click(); pg.wait_for_timeout(200); pg.click('#openCart'); pg.wait_for_timeout(300)
    ok(pg.input_value('#fName')=='Lucía Andrade' and pg.input_value('#fPhone')=='099 123 4567','en la siguiente compra ya aparecen su nombre y número')
    pg.fill('#fPhone','+593 99 123 4567'); pg.click('#sendWA'); pg.wait_for_timeout(2500)
    # otro cliente
    c2=b.new_context(viewport={'width':1366,'height':860}); p2=c2.new_page(); p2.goto(B+'/'); p2.wait_for_selector('#grid [data-add]')
    p2.locator('#grid [data-add]').first.click(); p2.wait_for_timeout(200); p2.click('#openCart'); p2.wait_for_timeout(300)
    p2.fill('#fName','Pedro Mora'); p2.fill('#fPhone','0987654321')
    with c2.expect_page() as w: p2.click('#sendWA')
    w.value.close(); p2.wait_for_timeout(800)
    # panel
    a=b.new_context(viewport={'width':1366,'height':900}); ap=a.new_page(); ap.goto(B+'/'); ap.wait_for_timeout(800)
    ap.click('#toAdmin'); ap.wait_for_timeout(300)
    t=ap.inner_text('#authModal'); ok('Administración' in t and 'Primera vez' not in t and ap.locator('#aForgot').count()==0,'la ventana de ingreso es solo de Administración')
    ap.fill('#aform [name=email]','admin@velora.test'); ap.fill('#aform [name=password]','ClaveDePrueba-123'); ap.click('#aGo'); ap.wait_for_timeout(2500)
    ap.click('.side .nav[data-view="clientes"]'); ap.wait_for_timeout(1500)
    rows=ap.locator('#cuList .cu').all_inner_texts()
    lu=[x for x in rows if 'Lucía Andrade' in x]
    ok(len(lu)==1 and '+593 99 123 4567' in lu[0] and '2 pedidos' in lu[0],'panel: Lucía aparece UNA vez con su número y 2 pedidos · '+(lu[0].replace('\n',' ') if lu else 'no está'))
    ok(any('Pedro Mora' in x and '+593 98 765 4321' in x for x in rows),'panel: Pedro aparece como otro cliente con su número')
    ap.fill('#cuQ','0991234567'); ap.wait_for_timeout(400)
    rs=ap.locator('#cuList .cu').all_inner_texts(); ok(len(rs)==1 and 'Lucía' in rs[0],'buscar por número (escrito 0991234567) encuentra a Lucía')
    ap.click('.side .nav[data-view="pedidos"]'); ap.wait_for_timeout(800)
    ok('+593 99 123 4567' in ap.inner_text('#v-pedidos'),'pedidos: muestra el número del cliente')
    st=ap.evaluate("fetch('/api/admin/state').then(r=>r.json())")
    ok(any(o['name']=='Lucía Andrade' and o.get('email')=='tel:593991234567' for o in st['orders']),'los pedidos quedan ligados al cliente por su número')
    # una sesión antigua de cliente ya no se ve como "ingresado"
    me=pg.evaluate("fetch('/api/me').then(r=>r.json())"); ok(me.get('user') is None,'la tienda nunca muestra sesión de cliente')
    b.close()
ok(not errs,'sin errores de JavaScript '+str(errs[:2]))
print('RESULTADO CHECKOUT: %d OK, %d FALLAS'%(R['ok'],R['f']))
