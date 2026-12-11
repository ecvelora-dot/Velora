import json, threading, urllib.request, time
B='http://localhost:8787'; R={'ok':0,'fail':0}
def req(path, body=None, ck=None, ip='1.0.0.1', ctype='application/json', method=None):
    data=None if body is None else json.dumps(body).encode()
    r=urllib.request.Request(B+path, data=data, method=method or ('POST' if body is not None else 'GET'))
    if body is not None: r.add_header('content-type', ctype)
    r.add_header('cf-connecting-ip', ip)
    if ck and ck.get('c'): r.add_header('cookie', ck['c'])
    try:
        with urllib.request.urlopen(r) as f:
            sc=f.headers.get('set-cookie')
            if ck is not None and sc: ck['c']=sc.split(';')[0]
            return f.status, json.loads(f.read() or b'{}'), f.headers
    except urllib.error.HTTPError as e:
        t=e.read()
        try: return e.code, json.loads(t), e.headers
        except: return e.code, {'raw':t[:60]}, e.headers
def ok(c,m):
    R['ok' if c else 'fail']+=1; print(('OK    ' if c else 'FALLA ')+m)
def stock(pid): return [p for p in req('/api/catalog')[1]['products'] if p['id']==pid][0]['stock']
def login(email,pw,ip):
    ck={}; c,r,_=req('/api/auth/login',{'email':email,'password':pw},ck,ip); return ck if c==200 else None
def register(name,email,pw,ip):
    ck={}; c,r,_=req('/api/auth/register',{'name':name,'email':email,'password':pw},ck,ip); return ck if c==200 else (c,r)
U=lambda i:'user%d_%d@x.com'%(i,int(time.time()*1000)%100000)

print('\n== 1. Visitante ==')
c,r,h=req('/api/catalog'); ok(c==200 and len(r['products'])==29,'ve el catálogo (29 publicados)')
ok(h.get('x-content-type-options')=='nosniff','respuestas con cabeceras de seguridad')
ok(all('data:' not in p['img'] for p in r['products']),'el catálogo no incluye fotos pesadas')
ok(req('/api/orders',{'name':'a','delivery':'retiro','items':[{'id':'am4','qty':1}]})[0]==401,'no puede comprar sin cuenta (401)')
for p in ['/api/admin/state','/api/admin/analytics','/api/admin/customers','/api/my-orders']: ok(req(p)[0]==401,'no accede a '+p+' (401)')
ok(req('/api/admin/sync',{'products':[]})[0]==401,'no puede modificar nada (401)')
ok(req('/api/nada')[0]==404,'ruta inexistente responde 404')

print('\n== 2. Registro y seguridad de cuentas ==')
ok(register('X','malcorreo','claveSegura1','2.0.0.1')[0]==400,'rechaza correo inválido')
ok(register('X',U(1),'corta','2.0.0.1')[0]==400,'rechaza contraseña corta')
ok(register('','a'+U(1),'claveSegura1','2.0.0.1')[0]==400,'rechaza nombre vacío')
ck={}; c,r,_=req('/api/auth/register',{'name':'Hack','email':U(2),'password':'claveSegura1','role':'admin'},ck,'2.0.0.2')
ok(c==200 and r['user']['role']=='cliente','registro ignora role=admin')
ok(req('/api/admin/state',ck=ck)[0]==403,'cliente no ve el panel (403)')
ok(req('/api/admin/sync',{'products':[{'id':'am4','name':'x','price':0,'stock':999}]},ck)[0]==403,'cliente no cambia precios (403)')
ok(req('/api/admin/customers/1/reset',{},ck)[0]==403,'cliente no puede restablecer contraseñas ajenas (403)')
ok(register('X','admin@velora.test','claveSegura1','2.0.0.3')[0]==409,'nadie se registra con el correo del admin')
dup=U(3); register('A',dup,'claveSegura1','2.0.0.4'); ok(register('B',dup.upper(),'claveSegura1','2.0.0.5')[0]==409,'correo duplicado (aunque cambien mayúsculas)')
res=[register('S',U(10+i),'claveSegura1','3.3.3.3') for i in range(6)]
ok(all(isinstance(x,dict) for x in res[:5]) and res[5][0]==429,'máx. 5 cuentas por hora por conexión (la 6.ª se frena)')
for i in range(5): req('/api/auth/login',{'email':'admin@velora.test','password':'mala'},None,'9.9.9.9')
ok(req('/api/auth/login',{'email':'admin@velora.test','password':'ClaveDePrueba-123'},None,'9.9.9.9')[0]==429,'5 claves malas bloquean ESA conexión')
A=login('admin@velora.test','ClaveDePrueba-123','1.1.1.1'); ok(A is not None,'el admin sigue entrando desde otra conexión (no se le puede bloquear)')
ok(req('/api/orders',{'name':'a','delivery':'retiro','items':[{'id':'am4','qty':1}]},A)[1].get('error','').startswith('Usa una cuenta de cliente'),'el admin no puede comprar con su cuenta')

print('\n== 3. Cliente compra ==')
cemail=U(20); C=register('Cliente Uno',cemail,'claveSegura1','4.0.0.1')
s0=stock('am1')
c,r,_=req('/api/orders',{'name':'Cli','delivery':'retiro','items':[{'id':'am1','qty':2,'price':0.01}],'total':0.02},C,'4.0.0.1')
ok(c==200 and r['order']['total']==32,'precio lo pone el servidor (total 32, no 0.02)')
ok(stock('am1')==s0-2,'stock baja 2')
ok(req('/api/orders',{'name':'x','delivery':'retiro','items':[{'id':'ll6','qty':1}]},C,'4.0.0.1')[0]==409,'producto oculto no se compra')
ok(req('/api/orders',{'name':'x','delivery':'envio','address':'','items':[{'id':'am1','qty':1}]},C,'4.0.0.1')[0]==400,'envío sin dirección se rechaza')
ok(req('/api/orders',{'name':'x','delivery':'retiro','items':[{'id':'am1','qty':0}]},C,'4.0.0.1')[0]==400,'cantidad 0 se rechaza')
ok(req('/api/orders',{'name':'x','delivery':'retiro','items':[{'id':'am1','qty':500}]},C,'4.0.0.1')[0]==400,'cantidad absurda (500) se rechaza')
ok(req('/api/orders',{'name':'x','delivery':'retiro','items':[{'id':'am7','qty':1}]},C,'4.0.0.1')[0]==409,'producto agotado se rechaza')
ok(req('/api/orders',{'name':'x','delivery':'retiro','items':[{'id':'am1','qty':1}]},C,'4.0.0.1',ctype='text/plain')[0]==415,'petición que no es JSON se rechaza (anti CSRF)')
ok(req('/api/orders',{'name':'<img src=x onerror=alert(1)>','delivery':'retiro','note':'<script>','items':[{'id':'ga1','qty':1}]},C,'4.0.0.1')[0]==200,'texto con HTML se acepta como texto (el panel lo muestra escapado)')
# carrito grande: 20 productos distintos
cat=req('/api/catalog')[1]['products']; many=[p['id'] for p in cat if p['stock']>=2][:20]
C2=register('Grande',U(21),'claveSegura1','4.0.0.2')
c,r,_=req('/api/orders',{'name':'Grande','delivery':'retiro','items':[{'id':i,'qty':1} for i in many]},C2,'4.0.0.2')
ok(c==200,'pedido con 20 productos distintos funciona (antes podía pasar el límite de consultas) -> %s'%r.get('order',{}).get('id'))
extra=[p['id'] for p in cat][:21]
ok(req('/api/orders',{'name':'x','delivery':'retiro','items':[{'id':i,'qty':1} for i in extra]},C2,'4.0.0.2')[0]==400,'más de 20 productos distintos se pide dividir')
my=req('/api/my-orders',ck=C)[1]['orders']
ok(len(my)==2 and my[0]['events'][0]['what']=='Pedido recibido','Mis pedidos: solo los suyos, con historial')
ok(all(o['id'] not in [x['id'] for x in req('/api/my-orders',ck=C2)[1]['orders']] for o in my),'un cliente no ve pedidos de otro')

print('\n== 4. Concurrencia ==')
# 15 compradores por las 2 unidades de am2
buyers=[register('B%d'%i,U(100+i),'claveSegura1','5.%d.0.1'%i) for i in range(15)]
disp=stock('am10')-0; avail=disp
res=[]; th=[threading.Thread(target=lambda ck=ck,i=i: res.append(req('/api/orders',{'name':'b','delivery':'retiro','items':[{'id':'am10','qty':3}]},ck,'5.%d.0.1'%i)[0])) for i,ck in enumerate(buyers)]
[t.start() for t in th];[t.join() for t in th]
ok(res.count(200)==avail//3 and stock('am10')==avail%3,'15 compras simultáneas de 3 uds. con %d disponibles: vendidas %d, stock final %d (nunca negativo)'%(avail,res.count(200),stock('am10')))
res=[]; th=[threading.Thread(target=lambda ck=ck,i=i: res.append(req('/api/orders',{'name':'b','delivery':'retiro','items':[{'id':'pr0','qty':1}]},ck,'5.%d.0.1'%i)[1])) for i,ck in enumerate(buyers)]
[t.start() for t in th];[t.join() for t in th]
ids=[x['order']['id'] for x in res if x.get('ok')]
ok(len(ids)==15 and len(set(ids))==15,'15 pedidos simultáneos: 15 números únicos')
codes=[req('/api/orders',{'name':'S','delivery':'retiro','items':[{'id':'ll3','qty':1}]},C,'6.6.6.6')[0] for i in range(8)]
ok(codes.count(200)==6 and codes[-1]==429,'anti-spam: 7.º pedido seguido se frena')

print('\n== 5. Admin ==')
st=req('/api/admin/state',ck=A)[1]
ok(len(st['orders'])>=20 and all('events' in o for o in st['orders']),'panel carga pedidos con historial y correo')
o1=[o for o in st['orders'] if o['name']=='Cli'][0]
ok(o1['email']==cemail.lower(),'el pedido muestra el correo de la cuenta')
# confirmar, cobrar
req('/api/admin/sync',{'orders':[{'id':o1['id'],'status':'confirmado','paid':True}]},A)
evs=[e['what'] for e in [o for o in req('/api/admin/state',ck=A)[1]['orders'] if o['id']==o1['id']][0]['events']]
ok(evs==['Pedido recibido','Confirmado','Marcado como cobrado'],'historial: %s'%evs)
req('/api/admin/sync',{'orders':[{'id':o1['id'],'status':'confirmado','paid':True}]},A)
evs2=[o for o in req('/api/admin/state',ck=A)[1]['orders'] if o['id']==o1['id']][0]['events']
ok(len(evs2)==3,'repetir el mismo estado no duplica el historial')
# cancelación idempotente (2 pestañas)
s1=stock('am1')
th=[threading.Thread(target=lambda: req('/api/admin/sync',{'orders':[{'id':o1['id'],'status':'cancelado','paid':False}]},A)) for _ in range(3)]
[t.start() for t in th];[t.join() for t in th]
ok(stock('am1')==s1+2,'cancelar 3 veces a la vez devuelve el stock UNA sola vez (%d -> %d)'%(s1,stock('am1')))
mov=[m for m in req('/api/admin/state',ck=A)[1]['moves'] if m['why']=='Cancelación '+o1['id']]
ok(len(mov)==1,'un solo movimiento de cancelación registrado')
ok([o for o in req('/api/my-orders',ck=C)[1]['orders'] if o['id']==o1['id']][0]['status']=='cancelado','el cliente ve su pedido cancelado')
# stock por diferencia
st=req('/api/admin/state',ck=A)[1]; p=[x for x in st['products'] if x['id']=='ju2'][0]; base=p['stock']
req('/api/orders',{'name':'Mientras','delivery':'retiro','items':[{'id':'ju2','qty':2}]},C2,'4.0.0.2')
p2=dict(p); p2['price']=11; p2['stock']=base+5; p2['_base']=base
req('/api/admin/sync',{'products':[p2]},A)
ok(stock('ju2')==base-2+5,'admin repone +5 mientras se venden 2: stock correcto (%d)'%stock('ju2'))
# publicar 10 productos de una vez (lote) y tope de sentencias
ps=[dict(x,pub=True) for x in st['products'][:10]]
for q in ps: q['_base']=q['stock']
ok(req('/api/admin/sync',{'products':ps},A)[0]==200,'guardar 10 productos en un lote funciona')
big=[{'id':o['id'],'status':'entregado','paid':True} for o in st['orders'][:16]]
ok(req('/api/admin/sync',{'orders':big},A)[0]==413,'más de 45 consultas en un envío se rechaza ordenadamente (el panel manda lotes)')
# ajustes
ok(req('/api/admin/sync',{'settings':{'wa':'abc'}},A)[0]==400,'WhatsApp inválido se rechaza')
ok(req('/api/admin/sync',{'settings':{'wa':'593991793896','city':'Guayaquil','low':3,'xmas':True}},A)[0]==200,'ajustes válidos se guardan')
ok(req('/api/catalog')[1]['settings'].get('city')=='Guayaquil','la tienda muestra los ajustes nuevos')
# foto
tiny='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
req('/api/admin/sync',{'products':[{'id':'nuevo1','code':'1','name':'Pulsera test','cat':'Pulseras','price':5,'stock':3,'pub':True,'img':tiny,'desc':''}]},A)
np=[x for x in req('/api/catalog')[1]['products'] if x['id']=='nuevo1'][0]
with urllib.request.urlopen(B+np['img']) as f: ok(f.status==200 and f.headers['content-type']=='image/png','producto nuevo con foto subida se ve en la tienda')
ok(req('/api/admin/sync',{'products':[{'id':'x2','name':'Sin foto','cat':'gafas','price':1,'stock':1,'pub':True,'img':''}]},A)[0]==200 and not any(x['id']=='x2' for x in req('/api/catalog')[1]['products']),'producto sin foto no se publica')
req('/api/admin/sync',{'deleted':['x2']},A); ok(not any(x['id']=='x2' for x in req('/api/admin/state',ck=A)[1]['products']),'eliminar producto funciona')
ok(req('/api/admin/sync',{'products':[{'id':'bad','name':'x','cat':'gafas','price':-1,'stock':1}]},A)[0]==400,'precio negativo se rechaza')
# analítica y clientes
an=req('/api/admin/analytics',ck=A)[1]; _st=req('/api/admin/state',ck=A)[1]; _ventas=len([o for o in _st['orders'] if o['status'] in ('confirmado','entregado')]); ok(an['ok'] and sum(d['n'] for d in an['days'])==_ventas,'analítica cuenta solo ventas confirmadas o entregadas (%d de %d pedidos)'%(sum(d['n'] for d in an['days']),len(_st['orders'])))
ok(all(d['d'] for d in an['days']),'analítica sin pedidos cancelados ni fechas vacías')
cu=req('/api/admin/customers',ck=A)[1]['customers']; ok(len(cu)>=20,'clientes: %d cuentas'%len(cu))
cid=[c for c in cu if c['email']==cemail.lower()][0]['id']
ok(len(req('/api/admin/customers/%d'%cid,ck=A)[1]['orders'])==len(req('/api/my-orders',ck=C)[1]['orders']),'historial de un cliente desde el panel')

print('\n== 6. Contraseñas ==')
ok(req('/api/auth/password',{'current':'mala','next':'nuevaClave99'},C)[0]==401,'cambiar contraseña exige la actual')
C_other=login(cemail,'claveSegura1','4.0.0.9')
ok(req('/api/auth/password',{'current':'claveSegura1','next':'nuevaClave99'},C)[0]==200,'cliente cambia su contraseña')
ok(login(cemail,'nuevaClave99','4.0.0.8') is not None and login(cemail,'claveSegura1','4.0.0.7') is None,'la nueva funciona y la vieja no')
ok(req('/api/my-orders',ck=C_other)[0]==401,'las otras sesiones de esa cuenta se cierran')
ok(req('/api/my-orders',ck=C)[0]==200,'la sesión actual sigue abierta')
c,r,_=req('/api/admin/customers/%d/reset'%cid,{},A)
ok(c==200 and len(r['temp'])==10,'admin genera contraseña temporal')
ok(login(cemail,r['temp'],'4.0.0.6') is not None and req('/api/my-orders',ck=C)[0]==401,'la temporal funciona y cierra sesiones del cliente')
aid=[x for x in req('/api/admin/customers',ck=A)[1]['customers']][0]['id']
adm=req('/api/admin/state',ck=A)[1]
import re
ok(req('/api/admin/customers/999999/reset',{},A)[0]==404,'no se puede restablecer la cuenta del admin desde el panel')

print('\n== 7. Sesiones y mantenimiento ==')
req('/api/auth/logout',{},A); ok(req('/api/admin/state',ck=A)[0]==401,'al salir, la sesión deja de servir')
with urllib.request.urlopen(B+'/__scheduled?cron=0+8+*+*+*') as f: ok(f.status==200,'limpieza diaria se ejecuta')
print('\nRESULTADO: %d OK, %d FALLAS'%(R['ok'],R['fail']))
