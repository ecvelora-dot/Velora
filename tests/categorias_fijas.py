# Las categorías que venían de fábrica se pueden renombrar y eliminar (solo vacías), igual que las creadas
import json, urllib.request
from playwright.sync_api import sync_playwright
B='http://localhost:8787'; R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def get(u):
    try: r=urllib.request.urlopen(B+u); return r.status, r.read().decode()
    except urllib.error.HTTPError as e: return e.code,''
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1280,'height':900}); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('dialog',lambda d:d.accept())
    pg.goto(B+'/'); pg.wait_for_timeout(800); pg.click('#toAdmin'); pg.fill('#aform [name=email]','admin@velora.test'); pg.fill('#aform [name=password]','ClaveDePrueba-123'); pg.click('#aGo'); pg.wait_for_timeout(2500)
    # dejar "Gafas" vacía: sus productos pasan a Cinturones
    st=pg.evaluate("fetch('/api/admin/state').then(r=>r.json())")
    gaf=[dict(x,cat='cinturones',_base=x['stock']) for x in st['products'] if x['cat']=='gafas']
    pg.evaluate("b=>fetch('/api/admin/sync',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json())",{'products':gaf})
    pg.goto('about:blank'); pg.goto(B+'/#ajustes'); pg.wait_for_timeout(2500)
    if pg.locator('#catsPanel').count()==0: pg.click('.side .nav[data-view="ajustes"]'); pg.wait_for_timeout(800)
    ok(pg.locator('#catsPanel .cat-fix').count()==0 and pg.locator('#catsPanel [data-cat-del]').count()==6,'ya no hay categorías "Fijas": las 6 tienen Guardar y Eliminar')
    pg.click('[data-cat-del="anillos-mujer"]'); pg.wait_for_timeout(800)
    ok(pg.locator('#catIn-anillos-mujer').count()==1 and 'Primero mueve' in pg.inner_text('#toast'),'una categoría con productos no se puede eliminar (avisa mover productos)')
    pg.click('[data-cat-del="gafas"]'); pg.wait_for_timeout(2500)
    ok(pg.locator('#catIn-gafas').count()==0,'"Gafas" vacía se elimina')
    pg.fill('#catIn-cinturones','Cinturones y gafas'); pg.click('[data-cat-ren="cinturones"]'); pg.wait_for_timeout(2500)
    s=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>[j.settings.catsOff,j.settings.cats])")
    ok(s[0]==['gafas'] and {'k':'cinturones','l':'Cinturones y gafas'} in s[1],'se guarda en la base: eliminada %s, renombrada %s'%(s[0],s[1]))
    names=pg.locator('#catsPanel .cat-row input').evaluate_all("e=>e.map(x=>x.value)")
    ok(names==['Anillos mujer','Anillos hombre','Cinturones y gafas','Navidad','Juguetes y más'],'orden original conservado: '+', '.join(names))
    pg.click('.side .nav[data-view="inventario"]'); pg.wait_for_timeout(500); pg.click('[data-new="1"]:visible'); pg.wait_for_timeout(400)
    opts=pg.locator('#catSel option').all_inner_texts(); ok('Gafas' not in opts and 'Cinturones y gafas' in opts,'el formulario de producto ya no ofrece la eliminada y muestra el nombre nuevo')
    pg.click('#mClose') if pg.locator('#mClose').count() else pg.keyboard.press('Escape')
    v=b.new_page(); v.goto(B+'/'); v.wait_for_timeout(1500)
    pills=v.locator('#pills .cc-t').all_inner_texts()
    ok('Gafas' not in pills and 'Cinturones y gafas' in pills,'tienda: filtros actualizados · '+', '.join(pills))
    v.close()
    c1,_=get('/catalogo/gafas'); c2,body=get('/sitemap.xml'); ok(c1==404 and '/catalogo/gafas' not in body,'Google: la página de Gafas ya no existe ni está en el mapa del sitio')
    # volver a crearla
    pg.click('.side .nav[data-view="ajustes"]'); pg.wait_for_timeout(600); pg.fill('#catNew','Gafas'); pg.click('#catAdd'); pg.wait_for_timeout(2500)
    s=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>[j.settings.catsOff,j.settings.cats])")
    ok(s[0]==[] and pg.locator('#catIn-gafas').count()==1,'volver a crear "Gafas" la reactiva con su misma dirección')
    b.close()
ok(not errs,'sin errores de JavaScript '+str(errs[:2]))
print('RESULTADO FIJAS: %d OK, %d FALLAS'%(R['ok'],R['f']))
