from playwright.sync_api import sync_playwright
R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
with sync_playwright() as p:
    b=p.chromium.launch()
    for name,kw in [('pc',{'viewport':{'width':1366,'height':900}}),('cel',{'viewport':{'width':360,'height':780},'device_scale_factor':2,'is_mobile':True,'has_touch':True})]:
        pg=b.new_page(**kw); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
        pg.goto('http://localhost:8787/'); pg.wait_for_timeout(500)
        pg.evaluate("fetch('/api/auth/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email:'admin@velora.test',password:'ClaveDePrueba-123'})})"); pg.wait_for_timeout(500)
        pg.goto('about:blank'); pg.goto('http://localhost:8787/#panel'); pg.wait_for_selector('#v-panel h1'); pg.wait_for_timeout(800)
        co=pg.inner_text('.co-box') if pg.query_selector('.co-box') else ''
        if name=='pc':
            ok('Total por cobrar' in co and '$49.00' in co and '3 ventas' in co,'Cobros pendientes: 3 ventas, total $49.00 (no incluye el por confirmar de $100)')
            ok(pg.locator('.co-row [data-pay]').count()==3,'cada venta tiene su botón Registrar cobro')
        pg.evaluate("document.getElementById('cobros').scrollIntoView()"); pg.wait_for_timeout(300)
        pg.screenshot(path='/tmp/co_%s.png'%name)
        if name=='pc':
            pg.click('.co-row:has-text("V-0001") [data-pay]'); pg.wait_for_timeout(2200)
            co=pg.inner_text('.co-box'); ok('$30.00' in co and 'V-0001' not in co,'al registrar el cobro de V-0001 ($19) el total baja a $30.00 y la venta sale de la lista')
            ok('$19.00' in pg.inner_text('#v-panel'),'Ya cobrado del mes muestra $19.00')
            pg.click('[data-gocobrar]'); pg.wait_for_timeout(500)
            ok(pg.get_attribute('[data-ot=cobrar]','aria-pressed')=='true' and pg.locator('#v-pedidos .order').count()==2,'el indicador Por cobrar abre Pedidos › Por cobrar con las 2 ventas pendientes')
            pg.screenshot(path='/tmp/co_pc_pedidos.png')
        ok(not errs,'%s sin errores JS %s'%(name,errs))
    b.close()
print('RESULTADO: %d OK, %d fallas'%(R['ok'],R['f']))
