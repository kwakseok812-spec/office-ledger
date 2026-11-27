"""O-0979 「영수증 스캔」 표시 시험(Playwright, 가짜 서버 ?mock=1, 가짜 값만 사용).
확인하는 것: (1) 손으로 등록한 건은 저장 값이 manual 이고 목록에 「영수증 스캔」이 붙지 않는다.
             (2) 「하나 더 입력」으로 이어 등록해도 같다. (3) PC의 영수증 스캔 입구로 들어온 건에만 붙는다.
사용: python ui_o0979_badge.py [그림 폴더(없으면 그림 안 남김)]"""
import sys, os, http.server, socketserver, threading, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SH = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None
PORT = 18541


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


def shot(pg, name):
    if SH:
        os.makedirs(SH, exist_ok=True)
        pg.screenshot(path=os.path.join(SH, name))


with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in ((360, 780), (412, 860)):
        pg = b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2, locale='ko-KR').new_page()
        pg.goto(f'http://127.0.0.1:{PORT}/index.html?mock=1&auto=1')
        pg.wait_for_timeout(1000)
        pg.locator('[data-act="go-records"]').first.click(); pg.wait_for_timeout(400)
        check(f'{w}px 처음 목록(가져온 건)에는 표시가 없다', pg.locator('.badge').count() == 0)
        # 손으로 등록 2건(두 번째는 「하나 더 입력」)
        pg.locator('[data-act="add-tx"]').first.click(); pg.wait_for_timeout(500)
        pg.locator('.sheet [data-f="amount"]').fill('12300'); pg.locator('.sheet [data-f="summary"]').fill('시험 식당 하나')
        pg.locator('.sheet [data-act="save-more"]').click(); pg.wait_for_timeout(700)
        pg.locator('.sheet [data-f="amount"]').fill('45600'); pg.locator('.sheet [data-f="summary"]').fill('시험 식당 둘')
        pg.locator('.sheet [data-act="save-tx"]').click(); pg.wait_for_timeout(700)
        src = pg.evaluate("window.__ex.store.state.tx.filter(t=>t.summary.startsWith('시험 식당')).map(t=>t.source)")
        check(f'{w}px 손 등록 2건의 저장 값이 모두 manual', src == ['manual', 'manual'], str(src))
        pg.locator('.sheet [data-act="close-sheet"]').first.click(); pg.wait_for_timeout(500)
        check(f'{w}px 손 등록 뒤 목록에 「영수증 스캔」이 없다', pg.locator('.badge').count() == 0, str(pg.evaluate("[...document.querySelectorAll('.badge')].map(e=>e.textContent)")))
        shot(pg, f'manual_{w}.png')
        # 영수증 스캔 입구로 들어온 건(가짜 서버에서 scan 으로 넣음)에는 붙는다
        pg.evaluate("""async () => { const s = window.__ex_demo.server; const a = window.__ex.adapter.session; const led = window.__ex.store.curLedger();
          s.upsert('ex_tx', a.access_token, [{ ledger_id: led.id, tx_date: window.__ex.store.state.tx.find(t => t.summary === '시험 식당 하나').tx_date, category: '식비', meal: '중식', summary: '시험 스캔건', amount: 7700, source: 'scan', scan_id: 'abcdef12', user_id: a.user_id }]);
          await window.__ex.store.sync(); }""")
        pg.wait_for_timeout(600)
        badges = pg.evaluate("[...document.querySelectorAll('.tx-row')].filter(r=>r.querySelector('.badge')).map(r=>r.textContent)")
        check(f'{w}px 스캔으로 들어온 건에만 표시가 붙는다', len(badges) == 1 and '시험 스캔건' in badges[0], str(len(badges)))
        shot(pg, f'scan_row_{w}.png')
        pg.context.close()
    b.close()
print('전체', '통과' if not fails else '실패 ' + str(fails))
sys.exit(1 if fails else 0)
