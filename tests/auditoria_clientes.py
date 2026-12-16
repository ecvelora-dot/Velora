# Auditoría: registro de clientes por número, sin cruces de datos entre clientes, pedidos y panel
import json, threading, time, urllib.request
B='http://localhost:8787'; R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def req(path,body=None,ck=None,ip='10.0.0.1',method=None):
    data=None if body is None else json.dumps(body).encode()
    r=urllib.request.Request(B+path,data=data,method=method or ('POST' if body is not None else 'GET'))
    if body is not None: r.add_header('content-type','application/json')
    r.add_header('cf-connecting-ip',ip)
    if ck and ck.get('c'): r.add_header('cookie',ck['c'])
    try:
        with urllib.request.urlopen(r) as f:
            sc=f.headers.get('set-cookie')
            if ck is not None and sc: ck['c']=sc.split(';')[0]
            return f.status,json.loads(f.read() or b'{}')
    except urllib.error.HTTPError as e: return e.code,json.loads(e.read() or b'{}')
_ip=[0]
def order(name,phone,items,**kw):
    _ip[0]+=1; b=dict(name=name,phone=phone,delivery='retiro',items=[{'id':i,'qty':q} for i,q in items]); b.update(kw)
    return req('/api/orders',b,None,'20.0.%d.%d'%(_ip[0]//200,_ip[0]%200))
_cat=sorted(req('/api/catalog')[1]['products'],key=lambda p:-p['stock'])
P1,P2,P3=_cat[0]['id'],_cat[1]['id'],_cat[2]['id']
# más stock para que la prueba no se quede sin unidades
A={}; req('/api/auth/login',{'email':'admin@velora.test','password':'ClaveDePrueba-123'},A,'1.1.1.1')
_st=req('/api/admin/state',ck=A)[1]
req('/api/admin/sync',{'products':[dict(p,stock=500,_base=p['stock']) for p in _st['products'] if p['id'] in (P1,P2,P3)]},A)
def custs(): return {c['email']:c for c in req('/api/admin/customers',ck=A)[1]['customers']}
def state(): return req('/api/admin/state',ck=A)[1]

print('== 1. Un número = un cliente ==')
for ph in ['099 413 2360','0994132360','+593994132360','+593 99 413 2360','593994132360','+593 0994132360','(099) 413-2360']:
    c,r=order('Alejandro Lopez',ph,[(P1,1)]); ok(c==200,'pedido con "%s" se registra'%ph)
cu=custs(); k='tel:593994132360'
ok(k in cu and cu[k]['orders']==7,'las 7 formas de escribir el número quedan en UN solo cliente con 7 pedidos')
ok(len([e for e in cu if e.startswith('tel:5939941')])==1,'no se crean clientes duplicados por el formato')
c,r=order('Maria Paz','0987654321',[(P1,1)]); cu=custs()
ok('tel:593987654321' in cu and cu['tel:593987654321']['orders']==1 and cu[k]['orders']==7,'otro número es otro cliente y no toca al anterior')

print('\n== 2. Nombres: el pedido guarda el suyo, el cliente queda con el último ==')
c,r=order('Alejandro López Viteri','0994132360',[(P1,1)]); oid=r['order']['id']
cu=custs(); st=state()
ok(cu[k]['name']=='Alejandro López Viteri','el cliente se actualiza al último nombre escrito')
ok([o for o in st['orders'] if o['id']==oid][0]['name']=='Alejandro López Viteri' and any(o['name']=='Alejandro Lopez' and o.get('email')==k for o in st['orders']),'cada pedido conserva el nombre con que se hizo (historial intacto)')

print('\n== 3. Pedidos fallidos no crean ni alteran clientes ==')
before=custs()
c,r=order('Fantasma','0911111111',[('am7',1)]); ok(c==409,'producto agotado: pedido rechazado')
c,r=order('Nombre Cambiado','0994132360',[('am7',1)]); ok(c==409,'pedido rechazado de un cliente existente')
after=custs(); ok('tel:593911111111' not in after,'un pedido rechazado NO crea cliente')
ok(after[k]['name']=='Alejandro López Viteri' and after[k]['orders']==before[k]['orders'],'un pedido rechazado NO cambia el nombre ni los pedidos del cliente')
c,r=order('X','',[(P1,1)]); ok(c==400,'sin número: rechazado')
c,r=order('X','12345',[(P1,1)]); ok(c==400,'número demasiado corto: rechazado')
c,r=order('X','tel:593994132360',[(P1,1)]); ok(c==200 and custs()[k]['orders']==after[k]['orders']+1,'escribir "tel:…" no inventa otro cliente: se normaliza al mismo número')

print('\n== 4. Pedidos simultáneos del mismo número nuevo ==')
res=[]
th=[threading.Thread(target=lambda i=i: res.append(order('Simul %d'%i,'0977000111',[(P2,1)])[0])) for i in range(8)]
[t.start() for t in th];[t.join() for t in th]
cu=custs(); ok(res.count(200)>=1 and len([e for e in cu if e=='tel:593977000111'])==1 and cu['tel:593977000111']['orders']==res.count(200),'8 pedidos a la vez del mismo número: 1 cliente con %d pedidos'%res.count(200))

print('\n== 5. Panel = base de datos (sin cruces) ==')
st=state(); cu=custs()
for e,c in cu.items():
    if not e.startswith('tel:'): continue
    mine=[o for o in st['orders'] if o.get('email')==e and o['status']!='cancelado']
    det=req('/api/admin/customers/%d'%c['id'],ck=A)[1]['orders']
    if not (len(mine)==c['orders']==len([o for o in det if o['status']!='cancelado'])): ok(False,'conteo distinto para '+e); break
else: ok(True,'para cada cliente: pedidos del listado = pedidos en la base = historial del cliente')
ids=[o['id'] for o in req('/api/admin/customers/%d'%cu[k]['id'],ck=A)[1]['orders']]
ids2=[o['id'] for o in req('/api/admin/customers/%d'%cu['tel:593987654321']['id'],ck=A)[1]['orders']]
ok(not set(ids)&set(ids2),'el historial de un cliente nunca muestra pedidos de otro')
ok(len(set(o['id'] for o in st['orders']))==len(st['orders']),'todos los números de pedido son únicos')

print('\n== 6. Cancelaciones y cobros por cliente ==')
o=[x for x in st['orders'] if x['id']==oid][0]
c,r=req('/api/admin/sync',{'orders':[{'id':oid,'status':'cancelado','_base':o['status']}]},A)
cu2=custs(); ok(cu2[k]['orders']==cu[k]['orders']-1,'un pedido cancelado deja de contar como compra del cliente')
o2=[x for x in st['orders'] if x.get('email')=='tel:593987654321'][0]
req('/api/admin/sync',{'orders':[{'id':o2['id'],'status':'confirmado','_base':o2['status']}]},A)
cu3=custs(); ok(abs(cu3['tel:593987654321']['spent']-o2['total'])<0.005,'el gasto del cliente suma solo ventas confirmadas o entregadas ($%.2f)'%cu3['tel:593987654321']['spent'])

print('\n== 7. Seguridad de cuentas ==')
c,r=req('/api/auth/login',{'email':'tel:593994132360','password':'cualquiera1'},{},'30.0.0.1'); ok(c in (400,401),'nadie puede entrar "como" un cliente por número')
c,r=req('/api/admin/customers/%d/reset'%cu[k]['id'],{},A); ok(c==400,'a un cliente por número no se le puede poner contraseña')
c,r=req('/api/auth/register',{'name':'x','email':'y@y.com','password':'claveLarga1'},{},'30.0.0.2'); ok(c==410,'no se pueden crear cuentas de cliente')
c,r=req('/api/orders',{'name':'Admin','phone':'0990000000','delivery':'retiro','items':[{'id':P1,'qty':1}]},A); ok(c==403,'el administrador con sesión abierta no puede hacer pedidos (no ensucia clientes)')
ok(all(c['email'].startswith('tel:') or '@' in c['email'] for c in custs().values()),'todos los clientes son por número (o cuentas antiguas con correo)')
ok('admin@velora.test' not in custs(),'el administrador nunca aparece como cliente')

print('\n== 8. Excel ==')
ex=req('/api/admin/export',ck=A)[1]; okc=[c for c in ex['customers'] if c['email']==k]
ok(len(okc)==1 and okc[0]['orders']==custs()[k]['orders'],'el Excel trae al cliente una sola vez con los mismos pedidos que el panel')
print('\nRESULTADO AUDITORÍA: %d OK, %d FALLAS'%(R['ok'],R['f']))

print('\n== 9. El panel se entera solo de los clientes nuevos ==')
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1366,'height':860}); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto(B+'/'); pg.wait_for_timeout(600); pg.click('#toAdmin'); pg.fill('#aform [name=email]','admin@velora.test'); pg.fill('#aform [name=password]','ClaveDePrueba-123'); pg.click('#aGo'); pg.wait_for_timeout(2500)
    pg.click('.side .nav[data-view="clientes"]'); pg.wait_for_timeout(1500)
    n0=pg.locator('#cuList .cu').count()
    c,r=order('Cliente Nueva En Vivo','0966554433',[(P1,1)])
    pg.wait_for_timeout(36000)
    t=pg.inner_text('#cuList'); ok('Cliente Nueva En Vivo' in t and '+593 96 655 4433' in t and pg.locator('#cuList .cu').count()==n0+1,'con la vista Clientes abierta, el cliente nuevo aparece solo (sin recargar)')
    pg.click('.side .nav[data-view="pedidos"]'); pg.wait_for_timeout(600)
    ok('Cliente Nueva En Vivo' in pg.inner_text('#v-pedidos') and '+593 96 655 4433' in pg.inner_text('#v-pedidos'),'y su pedido aparece en Pedidos con nombre y número')
    ok(not errs,'sin errores de JavaScript en el panel')
    b.close()
print('\nRESULTADO FINAL AUDITORÍA: %d OK, %d FALLAS'%(R['ok'],R['f']))
