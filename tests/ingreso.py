# Ingreso único (correo + contraseña; la cuenta se crea sola) y filtros solo con categorías que tienen productos
import json, time, urllib.request
from playwright.sync_api import sync_playwright
B='http://localhost:8787'; R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def post(path,body,ip):
    rq=urllib.request.Request(B+path,data=json.dumps(body).encode(),headers={'content-type':'application/json','cf-connecting-ip':ip},method='POST')
    try: r=urllib.request.urlopen(rq); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b'{}')
t=int(time.time()); em='maria.lopez%d@gmail.com'%t
# API
c,r=post('/api/auth/login',{'email':em,'password':'corta'},'9.9.9.1'); ok(c==400 and '8' in r.get('error',''),'correo nuevo con contraseña corta: pide 8 caracteres · '+r.get('error',''))
c,r=post('/api/auth/login',{'email':em,'password':'MiClave2026'},'9.9.9.1'); ok(c==200 and r.get('created') and r['user']['role']=='cliente' and r['user']['name']=='Maria Lopez','correo nuevo: crea cuenta de cliente · nombre '+str(r.get('user',{}).get('name')))
c,r=post('/api/auth/login',{'email':em,'password':'MiClave2026'},'9.9.9.1'); ok(c==200 and not r.get('created'),'mismo correo y contraseña: entra (no duplica)')
c,r=post('/api/auth/login',{'email':em,'password':'otraClave99'},'9.9.9.1'); ok(c==401,'mismo correo con contraseña distinta: no entra ni crea otra cuenta')
c,r=post('/api/auth/login',{'email':'admin@velora.test','password':'malaClave123'},'9.9.9.2'); ok(c==401 and not r.get('created'),'correo del administrador con clave mala: no crea cuenta de cliente')
c,r=post('/api/auth/login',{'email':'admin@velora.test','password':'ClaveDePrueba-123'},'9.9.9.2'); ok(c==200 and r['user']['role']=='admin','administrador entra igual que antes')
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(viewport={'width':390,'height':844},is_mobile=True); pg=ctx.new_page()
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto(B+'/'); pg.wait_for_timeout(1500)
    pg.locator('[data-add]').first.click(); pg.wait_for_timeout(200)
    pg.click('#openCart'); pg.fill('#fName','Ana Torres'); pg.click('#sendWA'); pg.wait_for_timeout(600)
    ok(pg.locator('#authModal.on').count()==1,'al enviar pedido sin cuenta abre el ingreso')
    txt=pg.inner_text('#authModal')
    ok('Crear cuenta' not in txt and pg.locator('#aSwap').count()==0 and pg.locator('#aform [name=name]').count()==0,'ya no existe "Crear cuenta" ni el campo Nombre')
    ok('Primera vez' in txt and pg.inner_text('#aGo')=='Continuar','explica que la cuenta se crea sola · botón "Continuar"')
    pg.fill('#aform [name=email]','malcorreo'); pg.click('#aGo'); pg.wait_for_timeout(300)
    ok(pg.locator('#aErr:visible').count()==1,'correo mal escrito: avisa sin llamar al servidor')
    em2='ana%d@x.com'%t; pg.fill('#aform [name=email]',em2); pg.fill('#aform [name=password]','claveAna123'); pg.click('#aGo'); pg.wait_for_timeout(2000)
    ok(pg.locator('#drawer.on').count()==1 and pg.input_value('#fName')=='Ana Torres','cuenta creada: vuelve al carrito y conserva el nombre escrito')
    ok('cuenta quedó creada' in pg.inner_text('#toast'),'aviso: '+pg.inner_text('#toast'))
    # salir y volver a entrar con lo mismo
    pg.evaluate("fetch('/api/auth/logout',{method:'POST',headers:{'content-type':'application/json'},body:'{}'}).then(r=>r.status)"); pg.goto('about:blank'); pg.goto(B+'/'); pg.wait_for_timeout(1200)
    pg.click('#toAdmin'); pg.fill('#aform [name=email]',em2); pg.fill('#aform [name=password]','claveAna123'); pg.click('#aGo'); pg.wait_for_timeout(1500)
    ok(pg.locator('#hdrMe:visible').count()==1 and 'Hola' in pg.inner_text('#toast'),'vuelve a entrar con el mismo correo y contraseña')
    # filtros: ocultar todo de una categoría y comprobar que su filtro desaparece
    ap=b.new_page(); ap.goto(B+'/'); ap.evaluate("fetch('/api/auth/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email:'admin@velora.test',password:'ClaveDePrueba-123'})})"); ap.wait_for_timeout(600)
    ap.goto('about:blank'); ap.goto(B+'/#inventario'); ap.wait_for_timeout(2000)
    ids=ap.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.filter(p=>p.cat==='gafas').map(p=>p.id))")
    st=ap.evaluate("fetch('/api/admin/state').then(r=>r.json())")
    prods=[dict(p,pub=False) if p['id'] in ids else p for p in st['products'] if p['id'] in ids]
    r=ap.evaluate("b=>fetch('/api/admin/sync',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json())",{'products':prods,'deleted':[],'orders':[],'moves':[]})
    v=b.new_page(); v.goto(B+'/'); v.wait_for_timeout(1500)
    pills=v.locator('#pills .pill').all_inner_texts()
    ok('Gafas' not in pills and 'Anillos mujer' in pills,'categoría sin productos publicados no sale en los filtros · '+', '.join(pills))
    # tienda vacía: sin filtros ni buscador y mensaje claro
    allp=[dict(p,pub=False) for p in st['products']]
    for i in range(0,len(allp),10):
        ap.evaluate("b=>fetch('/api/admin/sync',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json())",{'products':allp[i:i+10],'deleted':[],'orders':[],'moves':[]})
    v.reload(); v.wait_for_timeout(1500)
    ok(v.locator('#pills:visible').count()==0 and v.locator('.searchbox:visible').count()==0,'tienda vacía: sin filtros ni buscador')
    ok('Pronto tendremos' in v.inner_text('#grid'),'tienda vacía: mensaje "Pronto tendremos nuevos productos"')
    ok(v.locator('#heroXmas:visible').count()==0,'botón "Novedades de Navidad" oculto si Navidad no tiene productos')
    b.close()
ok(not errs,'sin errores de JavaScript '+str(errs[:2]))
print('RESULTADO INGRESO: %d OK, %d FALLAS'%(R['ok'],R['f']))
