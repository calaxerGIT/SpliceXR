"""Optional browser check of the App monitors switch. From senders run python tools/check_app_monitors.py with Playwright Chromium installed."""
import io,json,os
from playwright.sync_api import sync_playwright
from PIL import Image
b=io.BytesIO(); Image.new("RGB",(500,270),"blue").save(b,"JPEG")
asked=[]; errs=[]
def go(val):
    def f(route):
        k=route.request.url.split("/")[-1]
        if not k: return route.fulfill(content_type="text/html",body=open("room/index.html").read().replace("<style>",'<script>window.spliceLive=true;window.spliceApps=true;window.spliceControl="t";window.spliceMonitors=%s</script><style>'%val,1))
        if k in "012": return route.fulfill(headers={"Mode":"VIEW"},content_type="image/jpeg",body=b.getvalue())
        if k=="popouts": return route.fulfill(json=[])
        if k=="apps": return route.fulfill(json=[dict(id="1",title="Ed",slot=0,group="youtube",browser=True,minimized=False,bounds=None,icon=None)])
        if k=="icon": return route.fulfill(json={"png":None})
        if k=="appmonitors":
            asked.append(route.request.post_data_json); return route.fulfill(json={"on":asked[-1]["id"]})
        if k=="popout": return route.fulfill(json=dict(slot=6,label="Ed",near=0,why="Shown the usual way."))
        if k=="6": return route.fulfill(headers={"Mode":"VIEW","Frame":"1"},content_type="image/jpeg",body=b.getvalue())
        route.fulfill(status=404)
    return f
with sync_playwright() as p:
    br=p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for val in ("null","false"):
        page=br.new_page(viewport={"width":844,"height":390},has_touch=True); page.on("pageerror",lambda e:errs.append(e))
        page.route("**/*",go(val)); page.goto("http://localhost/"); page.wait_for_timeout(600)
        page.tap("#apps"); page.wait_for_selector("#cards .pick"); page.tap("#layouts")
        t=page.get_by_role("button",name="App monitors")
        if val=="null": assert t.count()==0; continue
        assert t.get_attribute("aria-pressed")=="false"
        t.scroll_into_view_if_needed(); t.tap(); page.wait_for_timeout(300)
        assert t.get_attribute("aria-pressed")=="true" and asked==[{"id":True}]; print(page.locator("#appNote").text_content())
        page.tap("#moreApps"); page.locator(".pick").first.tap(); page.wait_for_timeout(1200)
        print("hint:",page.locator("#tip").text_content()); assert "usual" in page.locator("#tip").text_content()
    assert not errs, errs
    br.close()
    print("App monitors switch, its absence without a driver, and the fallback message passed")
