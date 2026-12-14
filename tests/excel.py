from playwright.sync_api import sync_playwright
import openpyxl, zipfile
R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1366,'height':900},accept_downloads=True); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://localhost:8787/'); pg.wait_for_timeout(500)
    pg.evaluate("fetch('/api/auth/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email:'admin@velora.test',password:'ClaveDePrueba-123'})})"); pg.wait_for_timeout(500)
    pg.goto('about:blank'); pg.goto('http://localhost:8787/#panel'); pg.wait_for_selector('#v-panel h1'); pg.wait_for_timeout(800)
    # cambio sin guardar justo antes de exportar: el Excel debe incluirlo
    pg.evaluate("document.querySelector('.side [data-view=inventario]').click()"); pg.wait_for_timeout(500)
    pid=pg.evaluate("document.querySelector('[data-si]').dataset.si")
    pg.click('[data-si="%s"]'%pid)
    with pg.expect_download() as dl: pg.click('#v-inventario [data-xlsx]')
    path='/tmp/velora-reporte.xlsx'; dl.value.save_as(path); pg.wait_for_timeout(500)
    ok(dl.value.suggested_filename.startswith('velora-reporte-') and dl.value.suggested_filename.endswith('.xlsx'),'nombre del archivo: '+dl.value.suggested_filename)
    ok('Excel descargado' in pg.inner_text('#toast'),'aviso: '+pg.inner_text('#toast'))
    st=pg.evaluate("fetch('/api/admin/export').then(r=>r.json())")
    ok(not errs,'sin errores JS %s'%errs)
    b.close()
ok(zipfile.ZipFile(path).testzip() is None,'el archivo .xlsx es válido (zip íntegro)')
wb=openpyxl.load_workbook(path)
ok(wb.sheetnames==['Resumen','Pedidos','Productos vendidos','Inventario','Clientes','Ventas por mes'],'hojas: '+', '.join(wb.sheetnames))
P=wb['Pedidos']; rows=list(P.iter_rows(min_row=2,values_only=True))
ok(len(rows)==len(st['orders'])==5,'Pedidos: %d filas = %d en la base (todo el historial, incluido el de hace 50 días)'%(len(rows),len(st['orders'])))
h=[c.value for c in P[1]]; ok(h[0]=='Pedido' and 'Dirección' in h and 'Cobrado el' in h,'encabezados con tildes: '+' | '.join(h))
r1=[r for r in rows if r[0]=='V-0001'][0]
ok(r1[5]=='Av. Orellana & Cornejo, piso 12 <Torre "Norte">' and r1[8]=='¡Feliz cumpleaños, mamá! 💛','caracteres especiales intactos (&, <, ", ¡, ñ, emoji)')
ok(hasattr(r1[1],'year') and isinstance(r1[12],float) or isinstance(r1[12],int),'fechas son fechas reales y montos son números (se pueden sumar y ordenar)')
ok(P['M2'].number_format=='"$"#,##0.00' and P['B2'].number_format=='dd/mm/yyyy hh:mm','formato de dinero $ y fecha dd/mm/aaaa hh:mm')
ok(P.freeze_panes=='A2' and P.auto_filter.ref and P.auto_filter.ref.startswith('A1:'),'encabezado fijo y filtros activados (%s)'%P.auto_filter.ref)
ventas=sum(r[12] for r in rows if r[9] in ('Confirmado','Entregado')); cobrado=sum(r[12] for r in rows if r[10]=='Cobrado')
RS={r[0]:r[1] for r in wb['Resumen'].iter_rows(values_only=True) if r and r[0]}
ok(abs(RS['Vendido (confirmados + entregados)']-ventas)<0.001 and abs(ventas-(57.25+9.5+32))<0.001,'Resumen: vendido $%.2f = suma de la hoja Pedidos'%ventas)
ok(abs(RS['Cobrado']-cobrado)<0.001 and abs(RS['Por cobrar']-(ventas-cobrado))<0.001,'Resumen: cobrado $%.2f + por cobrar $%.2f = vendido'%(cobrado,RS['Por cobrar']))
V=list(wb['Productos vendidos'].iter_rows(min_row=2,values_only=True))
ok(len(V)==6,'Productos vendidos: una fila por producto (6)')
for o in ['V-0001','V-0003']:
    t=sum(r[9] for r in V if r[0]==o); tot=[r[12] for r in rows if r[0]==o][0]
    ok(abs(t-tot)<0.001,'%s: suma de productos $%.2f = total del pedido $%.2f'%(o,t,tot))
I=list(wb['Inventario'].iter_rows(min_row=2,values_only=True))
dbp={p_['name']:p_['stock'] for p_ in st['products']}
ok(len(I)==len(st['products']) and all(dbp[r[1]]==r[4] for r in I),'Inventario: %d productos, stock idéntico a la base (incluye el +1 que hice justo antes de descargar)'%len(I))
C=list(wb['Clientes'].iter_rows(min_row=2,values_only=True)); ok(len(C)==2,'Clientes: 2')
VM=list(wb['Ventas por mes'].iter_rows(min_row=2,values_only=True))
ok(abs(sum(r[2] for r in VM)-ventas)<0.001,'Ventas por mes suma $%.2f = vendido total'%sum(r[2] for r in VM))
print('RESULTADO: %d OK, %d fallas'%(R['ok'],R['f']))
