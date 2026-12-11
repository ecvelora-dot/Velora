from playwright.sync_api import sync_playwright
import time
R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
with sync_playwright() as p:
    b=p.chromium.launch()
    for name,kw in [('pc',{'viewport':{'width':1366,'height':860}}),('cel',{'viewport':{'width':360,'height':780},'device_scale_factor':2,'is_mobile':True,'has_touch':True})]:
        ctx=b.new_context(**kw); pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
        pg.add_init_script("window.__notes=[];window.Notification=function(t,o){window.__notes.push(t)};window.Notification.permission='granted';window.Notification.requestPermission=()=>Promise.resolve('granted');")
        pg.goto('http://localhost:8787/'); pg.wait_for_timeout(800)
        pg.evaluate("fetch('/api/auth/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email:'admin@velora.test',password:'ClaveDePrueba-123'})})"); pg.wait_for_timeout(800)
        pg.goto('about:blank'); pg.goto('http://localhost:8787/#panel'); pg.wait_for_selector('#v-panel h1'); pg.wait_for_timeout(1200)
        txt=pg.inner_text('#v-panel')
        ok('urgente' in txt and 'en atención' in txt,'%s: Hoy muestra el resumen de alertas'%name)
        ok('Sin confirmar hace 3 h' in txt,'%s: V-0001 urgente: sin confirmar hace 3 h'%name)
        import re; ok(re.search(r'Sin confirmar hace 4\d min',txt) is not None,'%s: V-0002 en atención: 45 min'%name)
        n=pg.inner_text('#bellN'); ok(n=='4','%s: campana con 4 alertas (%s)'%(name,n))
        ok('hot' in (pg.get_attribute('#bell','class') or ''),'%s: campana en rojo por urgente'%name)
        ok(pg.title().startswith('(4)'),'%s: título de la pestaña con contador (%s)'%(name,pg.title()))
        pg.screenshot(path='/tmp/al_%s_hoy.png'%name)
        pg.click('#bell'); pg.wait_for_selector('#alertModal.on'); pg.wait_for_timeout(300)
        mt=pg.inner_text('#alBody')
        ok('Sin entregar hace 5 días' in mt and 'Entregado sin cobrar hace 4 días' in mt,'%s: centro de alertas incluye confirmado atrasado y cobro pendiente'%name)
        pg.screenshot(path='/tmp/al_%s_modal.png'%name)
        if name=='pc':
            # confirmar desde la alerta
            pg.click('#alBody [data-ost="V-0001"]'); pg.wait_for_timeout(2500)
            ok(pg.inner_text('#bellN')=='3','pc: al confirmar V-0001 baja a 3 alertas')
            pg.click('#alClose')
            # cliente compra mientras el panel está abierto
            c2=b.new_context(); cp=c2.new_page(); cp.goto('http://localhost:8787/')
            cp.evaluate("fetch('/api/auth/register',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({name:'Lucía',email:'lu%d@x.com',password:'claveLucia1'})})"%int(time.time())); cp.wait_for_timeout(800)
            pid=cp.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.find(p=>p.stock>2).id)")
            r=cp.evaluate("id=>fetch('/api/orders',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({name:'Lucía',delivery:'retiro',items:[{id:id,qty:1}]})}).then(r=>r.json())",pid)
            nid=r['order']['id']; t0=time.time()
            pg.wait_for_function("document.body.innerText.indexOf('%s')>-1"%nid,timeout=40000)
            ok(True,'pc: el pedido nuevo %s aparece solo en el panel en %.0f s, sin recargar'%(nid,time.time()-t0))
            pg.wait_for_timeout(500)
            ok(any(nid in x for x in pg.evaluate('window.__notes')) or 'Nuevo pedido' in pg.inner_text('#toast'),'pc: aviso "Nuevo pedido %s"'%nid)
            ok(pg.inner_text('#bellN')=='4','pc: la campana sube a 4')
            # ir al pedido desde la alerta
            pg.click('#bell'); pg.wait_for_timeout(300); pg.click('#alBody [data-goord="V-0003"]'); pg.wait_for_timeout(600)
            ok(pg.is_visible('#ord-V-0003'),'pc: "Ver" lleva a la tarjeta del pedido en Pedidos')
            pg.screenshot(path='/tmp/al_pc_pedidos.png')
        ok(not errs,'%s: sin errores JS %s'%(name,errs))
        ctx.close()
    b.close()
print('\nRESULTADO: %d OK, %d fallas'%(R['ok'],R['f']))
