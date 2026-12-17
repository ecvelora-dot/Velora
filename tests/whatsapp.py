from playwright.sync_api import sync_playwright
import urllib.parse as Q, re, time, json, urllib.request
B='http://localhost:8787'
_r=urllib.request.urlopen(urllib.request.Request(B+'/api/auth/login',data=json.dumps({'email':'admin@velora.test','password':'ClaveDePrueba-123'}).encode(),headers={'content-type':'application/json','cf-connecting-ip':'8.8.1.1'}))
ADM=_r.headers.get('set-cookie').split(';')[0]
R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
CASES=[ {'am4':1}, {'ah0':1,'pr0':1,'pr1':1}, {'ll6x':0} ]
CASES=[ {'ah0':1,'pr0':1,'pr1':1}, {'ci1':3,'ga2':2}, {'ll0':7,'pr4':3,'am11':2,'ju2':1}, {'pr7':2} ]
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(viewport={'width':1366,'height':860}); pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    wa=[]; ctx.on('request',lambda r: wa.append(r.url) if 'api.whatsapp.com/send' in r.url else None)
    # admin pone un precio "difícil" para probar redondeo
    pg.goto('http://localhost:8787/'); pg.wait_for_selector('#grid [data-add]')
    pg.click('#toAdmin'); pg.wait_for_selector('#authModal.on'); pg.fill('#aform [name=email]','admin@velora.test'); pg.fill('#aform [name=password]','ClaveDePrueba-123'); pg.click('#aGo'); pg.wait_for_timeout(2500)
    pg.evaluate("fetch('/api/admin/state').then(r=>r.json()).then(j=>{var p=j.products.find(x=>x.id==='pr7');p.price=3.333;p._base=p.stock;return fetch('/api/admin/sync',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({products:[p]})})})"); pg.wait_for_timeout(800)
    pg.click('#outBtn'); pg.wait_for_timeout(800)
    pg.goto('about:blank'); pg.goto(B+'/'); pg.wait_for_timeout(1500)
    cat={x['id']:x for x in pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products)")}
    ok(cat['pr7']['price']==3.33,'precio 3.333 escrito en el panel se guarda como 3.33')
    for n,case in enumerate(CASES):
        for pid,q in case.items(): pg.locator('[data-add="%s"]'%pid).first.click(); pg.wait_for_timeout(80)
        pg.click('#openCart'); pg.wait_for_timeout(300)
        for pid,q in case.items():
            for _ in range(q-1): pg.locator('#drawer [data-inc="%s"]'%pid).click(); pg.wait_for_timeout(60)
        pg.fill('#fName','Alejandro'); pg.fill('#fPhone','0995556677')
        if n==0: pg.check('input[name=del][value=envio]'); pg.wait_for_timeout(150); pg.fill('#fAddr','guayaquil'); pg.fill('#fNote','Prueba de ecommerce')
        if n==1: pg.check('#fGift'); pg.fill('#fGiftMsg','Feliz cumpleaños, mamá')
        with ctx.expect_page() as w: pg.click('#sendWA')
        w.value.wait_for_timeout(900); w.value.close()
        msg=Q.unquote(wa[-1].split('text=')[1])
        u=wa[-1]; ok(u.startswith('https://api.whatsapp.com/send?phone=593991793896&text='),'abre api.whatsapp.com (emojis intactos también en computadora)')
        ok('✨ ¡Hola Velora! Quiero hacer mi pedido 🛍️' in msg and '🧾 Pedido V-' in msg and '💰 Total:' in msg and '👤 Nombre:' in msg and '\ufffd' not in msg,'emojis completos, sin caracteres dañados (�)')
        exp_total=round(sum(cat[k]['price']*q for k,q in case.items()),2)
        lines=re.findall(r'(\d+) × \$([\d.]+) = \$([\d.]+)',msg)
        tot=float(re.search(r'Total: \$([\d.]+)',msg).group(1))
        lines_ok=all(abs(int(a)*float(b)-float(c))<0.005 for a,b,c in lines) and len(lines)==len(case)
        qty_ok=sorted(int(a) for a,_,_ in lines)==sorted(case.values())
        sum_ok=abs(sum(float(c) for _,_,c in lines)-tot)<0.005
        ok(lines_ok and qty_ok and sum_ok and abs(tot-exp_total)<0.005,'pedido %d: cantidades %s, cada línea = cantidad × precio, total $%.2f = suma de líneas = esperado $%.2f'%(n+1,sorted(case.values()),tot,exp_total))
        # el total del mensaje coincide con lo guardado en la base
        oid=re.search(r'V-\d{4}',msg).group(0); my=[o for o in json.loads(urllib.request.urlopen(urllib.request.Request(B+'/api/admin/state',headers={'cookie':ADM})).read())['orders'] if o['id']==oid][0]
        ok(abs(my['total']-tot)<0.005 and my['id'] in msg,'pedido %s: el total del WhatsApp coincide con la base ($%.2f)'%(my['id'],my['total']))
        if n in (0,1): open('/tmp/wa_msg%d.txt'%(n+1),'w').write(msg)
        pg.click('#doneBtn'); pg.wait_for_timeout(300)
    print('errores JS:',errs); b.close()
print('RESULTADO: %d OK, %d FALLAS'%(R['ok'],R['f']))
