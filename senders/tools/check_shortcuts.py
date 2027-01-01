"""Rearranging the shortcuts row by finger and by hand. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright


def tray(page):
    """The chevron opens or closes Halo. Its Shortcuts button leads on to the row of programs."""
    page.locator("#apps").click()
    if page.locator("#halo").is_visible():
        page.locator("#halo").get_by_role("button", name="Shortcuts", exact=True).click()


DRIVER = """
window.hands=()=>{handed=2;active=true;facing='user';reachSlider.value=0;reachSlider.oninput()
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})}
let t=1000
window.hand=(x,y,closed,n=1)=>{for(let i=0;i<n;i++){const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=closed?.005:.04;m[4].x-=g;m[8].x+=g;readHands([m],t+=50)}return drawn[0]?.at}
window.nohand=()=>{for(let i=0;i<8;i++)readHands([],t+=50)}
window.turned=v=>{full=!!v;turn=v;layout()}
window.hide=v=>setShade(v)
"""
html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
launched, errors, asked = [], [], [0]


def answer(flags):
    def route(r):
        key = r.request.url.split("/", 3)[3]
        if not key:
            return r.fulfill(content_type="text/html", body=html.replace(
                "<style>", '<script>window.spliceApps=true;window.spliceControl="test";' + flags + "</script><style>", 1))
        if key == "apps":
            asked[0] += 1  # the titles keep changing, so a held row would be redrawn if it were allowed to be
            return r.fulfill(json=[dict(id=str(i), title=f"Window {asked[0]}", slot=0, group=g, browser=False, minimized=False,
                                        bounds=[.2, .2, .8, .8]) for i, g in enumerate(("discord", "ableton", "other"))])
        if key in ("launch", "focus", "popout"):
            launched.append((key, r.request.post_data_json))
        r.fulfill(status=404)
    return route


ORDER = """()=>[...document.querySelectorAll('#appTree [data-key]')].filter(e=>e.offsetWidth&&!e.hidden)
 .sort((a,b)=>a.offsetLeft-b.offsetLeft).map(e=>e.dataset.key)"""
APPS = ["youtube", "discord", "ableton", "stremio", "browser", "explorer"]
EXTRA = "window.spliceSound=true;window.spliceClip=true;"

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))

    def start(size, flags=EXTRA):
        context = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=True, service_workers="block")
        page = context.new_page()
        page.set_default_timeout(4000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", answer(flags))
        page.add_init_script("Element.prototype.requestFullscreen=undefined")
        page.goto("http://127.0.0.1/")
        return page, context.new_cdp_session(page)

    def opened(page):
        if page.locator("#appTree").is_hidden():
            tray(page)
        page.wait_for_selector("#cards .pick")
        page.wait_for_timeout(250)
        return page.evaluate(ORDER)

    def centre(page, key):
        e = page.locator(f'#appTree [data-key="{key}"]')
        b = e.bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    def show(page, key):
        page.evaluate("k=>document.querySelector(`#appTree [data-key=\"${k}\"]`).scrollIntoView({inline:'center',block:'nearest'})", key)

    def touch(cdp, kind, at=None):
        cdp.send("Input.dispatchTouchEvent", {"type": "touch" + kind, "touchPoints": [] if at is None else [{"x": at[0], "y": at[1]}]})

    def path(page, cdp, a, b, steps=10):
        for i in range(1, steps + 1):
            touch(cdp, "Move", [a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps])
            page.wait_for_timeout(20)

    def hold(page, cdp, key):
        a = centre(page, key)
        touch(cdp, "Start", a)
        page.wait_for_timeout(600)
        return a

    def middle(page, size, name):
        order = opened(page)
        i = order.index("all")
        assert abs(i - (len(order) - 1 - i)) <= 1, order
        x = centre(page, "all")[0]
        row = page.locator("#appTree").bounding_box()  # the middle of the row, which is narrower than a phone on its side
        assert abs(x - (row["x"] + row["width"] / 2)) < 30, (x, row, order)
        if os.getenv("SHOT"):
            page.screenshot(path=f"{os.environ['SHOT']}/{name}-{size[0]}x{size[1]}.png")
        return order

    # default: all-apps in the middle, with and without the clipboard and sound buttons
    for size in ((844, 390), (390, 844)):
        for flags, n in ((EXTRA, 14), ("", 12)):
            page, _ = start(size, flags)
            order = middle(page, size, "row" if flags else "plain")
            assert len(order) == n, order
            assert [k for k in order if k in APPS] == APPS, order
            page.context.close()
    print("All windows starts in the middle")

    page, cdp = start((844, 390))
    default = opened(page)
    # a finger holds an item still, slides it and lets go; the list refreshes meanwhile
    a = hold(page, cdp, "youtube")
    assert page.locator('[data-key="youtube"].held').count() == 1
    if os.getenv("SHOT"):
        page.screenshot(path=f"{os.environ['SHOT']}/held-844x390.png")
    b = centre(page, "stremio")
    path(page, cdp, a, (b[0] + 8, b[1]))
    page.wait_for_timeout(2200)
    assert page.locator('[data-key="youtube"].held').count() == 1
    touch(cdp, "End")
    page.wait_for_timeout(500)
    moved = page.evaluate(ORDER)
    assert moved.index("youtube") == default.index("stremio") and sorted(moved) == sorted(default), (default, moved)
    assert page.locator("#appTree").is_visible() and page.locator(".held").count() == 0 and not launched, launched
    # held and let go without moving: nothing opens and nothing changes
    hold(page, cdp, "discord")
    touch(cdp, "End")
    page.wait_for_timeout(500)
    assert page.evaluate(ORDER) == moved and page.locator("#appTree").is_visible() and not launched
    page.reload()
    assert opened(page) == moved
    print("A finger reorders, the drop opens nothing, and the order is kept after a reload")

    # a cancelled touch, Hide everything and a closed row put the old order back
    for how in ("cancel", "shade", "close"):
        a = hold(page, cdp, "layouts")
        path(page, cdp, a, (a[0] + 200, a[1]))
        assert page.evaluate(ORDER) != moved
        if how == "cancel":
            touch(cdp, "Cancel")
        else:
            page.evaluate("hide(true)" if how == "shade" else "document.querySelector('#apps').click()")
            touch(cdp, "End")
            page.evaluate("hide(false)")
        page.wait_for_timeout(400)
        assert opened(page) == moved, how
    assert not launched
    print("Cancel, Hide everything and closing restore the order")

    # saved data that makes no sense is ignored, and new or missing items find a place
    for bad in ("{broken", '{"v":0,"order":["clip"]}', '{"v":1,"order":7}', '{"v":1,"order":["gone"]}'):
        page.evaluate("v=>localStorage.setItem('splice-row',v)", bad)
        page.reload()
        assert opened(page) == default, bad
    page.evaluate("localStorage.setItem('splice-row','{\"v\":1,\"order\":[\"explorer\",\"gone\",\"youtube\",\"explorer\"]}')")
    page.reload()
    got = opened(page)
    assert sorted(got) == sorted(default) and got.index("explorer") < got.index("youtube"), got
    page.evaluate("document.querySelector('#tidy').click()")
    page.wait_for_timeout(200)
    assert opened(page) == default and page.evaluate("localStorage.getItem('splice-row')") is None
    page.context.close()
    print("Bad saved data is ignored and Put screens back resets")

    # tap, quick slide and quick pull-up behave as before, in a row narrow enough to scroll
    page, cdp = start((390, 844))
    default = opened(page)
    left = page.evaluate("appTree.scrollLeft")
    a = centre(page, "all")
    touch(cdp, "Start", a)
    path(page, cdp, a, (a[0] - 80, a[1]), 4)
    touch(cdp, "End")
    page.wait_for_timeout(500)
    assert page.evaluate("appTree.scrollLeft") > left + 40 and page.evaluate(ORDER) == default and not launched, (left, page.evaluate("[appTree.scrollLeft,appTree.scrollWidth,appTree.clientWidth]"), page.evaluate(ORDER), default, launched)
    show(page, "stremio")
    a = centre(page, "stremio")
    touch(cdp, "Start", a)
    path(page, cdp, a, (a[0], a[1] - 250), 5)
    assert page.locator(".ghost").count() == 1
    touch(cdp, "End")
    page.wait_for_timeout(300)
    assert launched and launched[-1][0] == "launch" and launched[-1][1]["id"] == "stremio", launched
    launched.clear()
    page.reload()
    opened(page)
    # held near the end of the row, the row scrolls; pulled clearly out, a held app still becomes a screen
    show(page, "all")
    a = hold(page, cdp, "all")
    before = page.evaluate("appTree.scrollLeft")
    b = page.locator("#appTree").bounding_box()
    path(page, cdp, a, (b["x"] + b["width"] - 10, a[1]))
    page.wait_for_timeout(900)
    assert page.evaluate("appTree.scrollLeft") > before + 40
    touch(cdp, "End")
    page.wait_for_timeout(400)
    assert page.evaluate(ORDER)[-1] == "all"
    show(page, "stremio")
    kept = page.evaluate(ORDER)
    a = hold(page, cdp, "stremio")
    path(page, cdp, a, (a[0] + 60, a[1]))
    path(page, cdp, (a[0] + 60, a[1]), (a[0] + 60, a[1] - 250))
    assert page.locator(".ghost").count() == 1 and page.locator(".held").count() == 0
    assert page.evaluate(ORDER) == kept
    touch(cdp, "End")
    page.wait_for_timeout(300)
    assert launched and launched[-1][1]["id"] == "stremio", launched
    launched.clear()
    page.reload()
    opened(page)
    page.tap('#appTree [data-key="d3"]')
    assert page.locator("#now").text_content() == "Linux"
    page.context.close()
    print("Tap, slide, pull-up and edge scrolling work")

    # the turned view: the row runs down the phone
    page, cdp = start((390, 844))
    page.evaluate("turned(1)")
    page.wait_for_timeout(300)
    order = opened(page)
    a, b = centre(page, "all"), centre(page, order[order.index("all") + 2])
    assert abs(a[0] - b[0]) < 3 and b[1] > a[1] + 60, (a, b)
    hold(page, cdp, "all")
    path(page, cdp, a, (b[0], b[1] + 8))
    touch(cdp, "End")
    page.wait_for_timeout(400)
    assert page.evaluate(ORDER).index("all") == order.index("all") + 2 and not launched
    page.context.close()
    print("Turned view works")

    # a tracked hand: hold a pinch, move, open
    page, _ = start((852, 393))
    default = opened(page)
    page.evaluate("hands()")
    # where the camera puts the pointer, as a straight line in each direction
    def at(x, y):
        return page.evaluate("([x,y])=>{nohand();return hand(x,y,false,6)}", [x, y])
    lo, hi = at(350, 250), at(500, 320)
    def aim(q):
        return [350 + (q[0] - lo[0]) * 150 / (hi[0] - lo[0]), 250 + (q[1] - lo[1]) * 70 / (hi[1] - lo[1])]
    def pinch(q, closed, n):
        return page.evaluate("([x,y,c,n])=>hand(x,y,c,n)", [*aim(q), closed, n])
    def take(key, to):
        a, b = centre(page, key), centre(page, to)
        page.evaluate("nohand()")
        pinch(a, False, 8)
        pinch(a, True, 16)
        assert page.locator(f'[data-key="{key}"].held').count() == 1
        for i in range(1, 7):
            pinch((a[0] + (b[0] + 8 - a[0]) * i / 6, a[1]), True, 2)
        pinch((b[0] + 8, a[1]), True, 4)
        return (b[0] + 8, a[1])
    end = take("youtube", "stremio")
    pinch(end, False, 3)
    moved = page.evaluate(ORDER)
    assert moved.index("youtube") == default.index("stremio") and page.locator(".held").count() == 0, (default, moved)
    assert page.locator("#appTree").is_visible() and not launched
    take("discord", "explorer")
    page.evaluate("nohand()")
    assert page.evaluate(ORDER) == moved and page.locator(".held").count() == 0 and not launched
    page.reload()
    assert opened(page) == moved
    page.evaluate("hands()")
    show(page, "d3")
    a = centre(page, "d3")  # a short pinch still opens
    pinch(a, False, 8)
    pinch(a, True, 3)
    pinch(a, False, 3)
    assert page.locator("#appTree").is_hidden() and page.locator("#now").text_content() == "Linux"
    page.context.close()
    print("A hand reorders, a lost hand restores, a short pinch still opens")
    assert not errors, errors
    browser.close()
print("Shortcut row passed")
