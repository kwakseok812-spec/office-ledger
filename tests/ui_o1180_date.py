"""O-1180 날짜 바꾸기 시험(Playwright, 가짜 서버 ?mock=1, 가짜 값만 사용).
확인하는 것: (1) 날짜 칸을 누르면 달력 열기(showPicker)가 불린다 (2) 날짜를 바꿔 저장하면 바꾼 날짜로 저장된다
(3) 미래 날짜는 오늘로 맞춰진다 (4) 운영비·연구비 두 장부 모두. 폰 폭 412·360, PC 폭 1280.
사용: python ui_o1180_date.py [그림 폴더]"""
import sys, os, http.server, socketserver, threading, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SH = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None
PORT = 18542


class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html; charset=utf-8'}

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), functools.partial(H, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
fails = []


def check(name, ok, info=''):
    print(('통과 ' if ok else '실패 ') + name + (' · ' + info if info else ''))
    if not ok:
        fails.append(name)


with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h, touch in ((412, 860, True), (360, 780, True), (1280, 800, False)):
        for led in ('opex', 'research'):
            tag = f'{w}px {led}'
            ctx = b.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch, locale='ko-KR')
            ctx.add_init_script("window.__sp=0; HTMLInputElement.prototype.showPicker=function(){window.__sp++;};")
            pg = ctx.new_page()
            pg.goto(f'http://127.0.0.1:{PORT}/index.html?mock=1&auto=1'); pg.wait_for_timeout(1000)
            if led == 'research':
                pg.evaluate("window.__ex.store.setLedger('research')"); pg.wait_for_timeout(300)
            pg.locator('[data-act="go-records"]').first.click(); pg.wait_for_timeout(400)
            pg.locator('[data-act="add-tx"]').first.click(); pg.wait_for_timeout(500)
            today = pg.evaluate("window.__ex.store.today()")
            chip = pg.locator('.sheet .chip-date').first
            if touch:
                chip.tap()
            else:
                chip.click()
            check(f'{tag} 날짜 칸을 누르면 달력 열기가 불린다', pg.evaluate("window.__sp") >= 1, str(pg.evaluate("window.__sp")))
            led_row = pg.evaluate("window.__ex.store.curLedger()")
            start = led_row['period_start']
            target = max(start, today[:8] + '01') if today[:8] + '01' >= start else start
            inp = pg.locator('.sheet input[type=date][data-f=tx_date]')
            inp.fill(target); pg.wait_for_timeout(300)
            label = pg.locator('.sheet .chip-date').first.inner_text()
            check(f'{tag} 고른 날짜가 화면에 반영', target[5:7].lstrip('0') + '/' + target[8:10].lstrip('0') in label or target[8:10].lstrip('0') in label, label.replace('\n', ' '))
            pg.locator('.sheet [data-f="amount"]').fill('12300'); pg.locator('.sheet [data-f="summary"]').fill('날짜시험')
            if led == 'research':
                pass
            pg.locator('.sheet [data-act="save-tx"]').click(); pg.wait_for_timeout(900)
            got = pg.evaluate("window.__ex.store.state.tx.filter(t=>t.summary==='날짜시험').map(t=>t.tx_date)")
            check(f'{tag} 바꾼 날짜({target})로 저장된다', got == [target], str(got))
            if SH and led == 'opex':
                os.makedirs(SH, exist_ok=True); pg.screenshot(path=os.path.join(SH, f'date_{w}.png'))
            ctx.close()
    # 미래 날짜는 오늘로 맞춘다
    ctx = b.new_context(viewport={'width': 412, 'height': 860}, locale='ko-KR'); pg = ctx.new_page()
    pg.goto(f'http://127.0.0.1:{PORT}/index.html?mock=1&auto=1'); pg.wait_for_timeout(1000)
    pg.locator('[data-act="go-records"]').first.click(); pg.wait_for_timeout(300)
    pg.locator('[data-act="add-tx"]').first.click(); pg.wait_for_timeout(400)
    today = pg.evaluate("window.__ex.store.today()")
    pg.evaluate("(d)=>{const i=document.querySelector('.sheet input[data-f=tx_date]'); i.max=''; i.value='2099-01-01'; i.dispatchEvent(new Event('input',{bubbles:true})); i.dispatchEvent(new Event('change',{bubbles:true}));}", today)
    pg.wait_for_timeout(300)
    check('미래 날짜는 오늘로 맞춰진다', pg.locator('.sheet input[data-f=tx_date]').input_value() == today)
    b.close()
print('전체', '통과' if not fails else '실패 ' + str(fails))
sys.exit(1 if fails else 0)
