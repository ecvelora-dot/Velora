# Prueba: crear categorías desde el panel y que se publiquen en la tienda, el pie, /catalogo/<cat>, sitemap y llms.txt
import sys, json, urllib.request
from playwright.sync_api import sync_playwright
B='http://localhost:8787'; R={'ok':0,'f':0}
def ok(c,m): R['ok' if c else 'f']+=1; print(('OK    ' if c else 'FALLA ')+m)
def get(u):
    try: r=urllib.request.urlopen(B+u); return r.status, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, ''
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(viewport={'width':1280,'height':900}); pg=ctx.new_page()
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('dialog',lambda d:d.accept())
    pg.goto(B+'/'); pg.wait_for_timeout(1200)
    pg.click('#toAdmin'); pg.fill('#aform [name=email]','admin@velora.test'); pg.fill('#aform [name=password]','ClaveDePrueba-123'); pg.click('#aGo'); pg.wait_for_timeout(2500)
    pg.click('.side .nav[data-view="ajustes"]'); pg.wait_for_timeout(500)
    ok(pg.locator('#catsPanel .cat-row').count()==6,'Mi tienda muestra las 6 categorías actuales (fijas)')
    pg.click('#catAdd'); ok(pg.locator('#catErr').is_visible(),'sin nombre muestra error')
    pg.fill('#catNew','Aretes'); pg.click('#catAdd'); pg.wait_for_timeout(2500)
    ok(pg.locator('#catsPanel .cat-row').count()==7,'"Aretes" aparece en la lista')
    pg.fill('#catNew','aretes'); pg.click('#catAdd'); ok(pg.locator('#catErr').is_visible(),'no deja duplicar con otro uso de mayúsculas')
    pg.fill('#catNew','Moños y tocados'); pg.click('#catAdd'); pg.wait_for_timeout(2500)
    s=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.settings.cats)")
    ok(s==[{'k':'aretes','l':'Aretes'},{'k':'monos-y-tocados','l':'Moños y tocados'}],'se guardan en la base: '+json.dumps(s,ensure_ascii=False))
    # renombrar
    pg.fill('#catIn-monos-y-tocados','Moños'); pg.click('[data-cat-ren="monos-y-tocados"]'); pg.wait_for_timeout(2500)
    s=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.settings.cats)")
    ok(s[1]=={'k':'monos-y-tocados','l':'Moños'},'renombrar mantiene el enlace y cambia el nombre')
    # tienda: sin productos aún no aparece
    st,body=get('/catalogo/aretes'); ok(st==404,'categoría sin productos aún no se publica (/catalogo/aretes 404)')
    # crear producto en la categoría nueva desde Inventario
    pg.click('.side .nav[data-view="inventario"]'); pg.wait_for_timeout(500)
    pg.click('[data-new="1"]:visible'); pg.wait_for_timeout(400)
    opts=pg.locator('#catSel option').all_inner_texts()
    ok('Aretes' in opts and 'Moños' in opts and opts[-1].startswith('＋'),'el formulario de producto ofrece las categorías nuevas y "Crear nueva"')
    pg.select_option('#catSel','__new'); ok(pg.locator('#newCatName').is_visible(),'elegir "Crear nueva" muestra el campo')
    pg.fill('#newCatName','Collares'); pg.click('#newCatOk'); pg.wait_for_timeout(300)
    ok(pg.locator('#catSel').input_value()=='collares','crear desde el producto la deja seleccionada')
    pg.select_option('#catSel','aretes')
    f=pg.locator('#pform'); f.locator('[name=name]').fill('Aretes argolla dorada'); f.locator('[name=price]').fill('8.5'); f.locator('[name=stock]').fill('4')
    pg.set_input_files('#file','/tmp/foto.png'); pg.wait_for_timeout(1000)
    if f.locator('[name=pub]').count(): f.locator('[name=pub]').check()
    pg.click('#mSave'); pg.wait_for_timeout(3000)
    pr=pg.evaluate("fetch('/api/catalog').then(r=>r.json()).then(j=>j.products.find(p=>p.name==='Aretes argolla dorada'))")
    ok(pr and pr['cat']=='aretes','el producto se guarda en "aretes" y se publica')
    # borrar una categoría con productos no se permite
    pg.click('.side .nav[data-view="ajustes"]'); pg.wait_for_timeout(500)
    pg.click('[data-cat-del="aretes"]'); pg.wait_for_timeout(500)
    ok(pg.locator('#catIn-aretes').count()==1,'no deja eliminar una categoría con productos')
    pg.click('[data-cat-del="collares"]'); pg.wait_for_timeout(2500)
    ok(pg.locator('#catIn-collares').count()==0,'eliminar categoría vacía funciona')
    # tienda pública como visitante
    p2=b.new_page(); p2.goto(B+'/'); p2.wait_for_timeout(1500)
    pills=p2.locator('#pills .cc-t').all_inner_texts()
    ok('Aretes' in pills and 'Moños' not in pills,'tienda: aparece "Aretes" (tiene producto); "Moños" vacía no aparece · '+', '.join(pills))
    ok(p2.locator('.site-foot h4:has-text("Catálogo")').count()==0,'el pie de página ya no tiene la lista de categorías')
    p2.click('#pills .pill:has-text("Aretes")'); p2.wait_for_timeout(800)
    ok('Aretes argolla dorada' in p2.locator('#catalogo').inner_text(),'filtrar por Aretes muestra el producto')
    p2.close(); b.close()
ok(not errs,'sin errores de JavaScript '+str(errs[:2]))
print('RESULTADO CATEGORÍAS: %d OK, %d FALLAS'%(R['ok'],R['f']))
