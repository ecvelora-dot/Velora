from playwright.sync_api import sync_playwright
import re
R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def kpi(pg,label):
    return pg.evaluate("l=>{const k=[...document.querySelectorAll('#v-panel .kpi')].find(x=>x.querySelector('small').textContent===l);return k?k.innerText:''}",label)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1366,'height':860}); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://localhost:8787/'); pg.wait_for_timeout(600)
    pg.evaluate("fetch('/api/auth/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email:'admin@velora.test',password:'ClaveDePrueba-123'})})"); pg.wait_for_timeout(600)
    pg.goto('about:blank'); pg.goto('http://localhost:8787/#panel'); pg.wait_for_selector('#v-panel h1'); pg.wait_for_timeout(1000)
    # ventas: 19+10+20 = 49 (no cuenta el por confirmar de 100 ni el cancelado de 50)
    ok('$49.00' in kpi(pg,'Vendido este mes'),'Vendido = solo confirmados + entregados ($49), sin el por confirmar ni el cancelado: '+kpi(pg,'Vendido este mes').replace('\n',' '))
    ok('$0.00' in kpi(pg,'Cobrado') and 'Por cobrar: $49.00' in kpi(pg,'Cobrado'),'Cobrado $0 y por cobrar $49 cuadran')
    # entregar V-0003 -> pregunta por el pago
    pg.click('#bell'); pg.wait_for_timeout(300); pg.click('#alClose')
    pg.evaluate("document.querySelector('[data-view=pedidos]').click()"); pg.wait_for_timeout(400)
    pg.click('[data-ot=confirmado]'); pg.wait_for_timeout(300)
    pg.click('#ord-V-0003 [data-ost="V-0003"]'); pg.wait_for_timeout(300)
    ok(pg.is_visible('#payModal.on') and 'V-0003' in pg.inner_text('#payTxt'),'al marcar entregado pregunta "¿Ya te pagaron?"')
    pg.screenshot(path='/tmp/pay_modal.png')
    pg.click('#payActs [data-paid="1"]'); pg.wait_for_timeout(2500)
    pg.evaluate("document.querySelector('[data-view=panel]').click()"); pg.wait_for_timeout(400)
    ok('$20.00' in kpi(pg,'Cobrado') and 'Por cobrar: $29.00' in kpi(pg,'Cobrado'),'tras "Entregado y cobrado": cobrado $20, por cobrar $29')
    # marcar cobrado V-0001 desde la tarjeta
    pg.evaluate("document.querySelector('[data-view=pedidos]').click()"); pg.wait_for_timeout(300); pg.click('[data-ot=entregado]'); pg.wait_for_timeout(300)
    btn=pg.locator('#ord-V-0001 .paychip'); ok(btn.inner_text().strip()=='Marcar como cobrado','botón claro en la tarjeta: "Marcar como cobrado"')
    btn.click(); pg.wait_for_timeout(2500)
    ok('Cobrado' in pg.locator('#ord-V-0001 .paychip').inner_text(),'al tocarlo queda "✓ Cobrado"')
    pg.screenshot(path='/tmp/pay_cards.png')
    pg.evaluate("document.querySelector('[data-view=panel]').click()"); pg.wait_for_timeout(400)
    ok('$39.00' in kpi(pg,'Cobrado') and 'Por cobrar: $10.00' in kpi(pg,'Cobrado'),'cobrado $39 + por cobrar $10 = vendido $49')
    # guardado en la base
    st=pg.evaluate("fetch('/api/admin/state').then(r=>r.json()).then(j=>j.orders.map(o=>o.id+':'+o.status+':'+o.paid).sort().join(' '))")
    ok('V-0001:entregado:true' in st.lower() and 'V-0003:entregado:true' in st.lower() and 'V-0002:entregado:false' in st.lower(),'quedó guardado en la base: '+st)
    # analítica del servidor
    an=pg.evaluate("fetch('/api/admin/analytics').then(r=>r.json())")
    tot=round(sum(d['total'] for d in an['days']),2); paid=round(sum(d['paid'] for d in an['days']),2)
    ok(tot==49 and paid==39,'analítica: ventas $%s, cobrado $%s (mismas cifras que Hoy)'%(tot,paid))
    ok(not errs,'sin errores JS %s'%errs)
    b.close()
print('\nRESULTADO: %d OK, %d fallas'%(R['ok'],R['f']))
