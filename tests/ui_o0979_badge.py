"""O-0979 「영수증 스캔」 표시 시험(Playwright, 가짜 서버 ?mock=1, 가짜 값만 사용).
확인하는 것: 세 종류의 표시 — 손으로 등록(표시 없음, 「하나 더 입력」 포함) / 영수증 스캔(「영수증 스캔」) / 영수증 없이 말로 지시받아 넣은 건(「사무소 등록」).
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
        # 영수증 스캔 입구로 들어온 건: 영수증을 읽은 건(값 없음)과 영수증 없이 말로 지시받아 넣은 건(no_receipt:true)
        r = pg.evaluate("""async () => { const s = window.__ex_demo.server; const d = window.__ex.store.state.tx.find(t => t.summary === '시험 식당 하나').tx_date;
          const base = { key: 'k'.repeat(64), action: 'register', ledger: 'opex', date: d, category: '식비' };
          const a = s.scanCall({ ...base, amount: 7700, summary: '시험 스캔건', scan_id: 'abcdef12' });
          const b = s.scanCall({ ...base, amount: 8800, summary: '시험 말로건', scan_id: 'a0e1f2d3', no_receipt: true });
          await window.__ex.store.sync(); return [a.status, b.status, b.body.duplicate]; }""")
        check(f'{w}px 모의 스캔 입구 등록 2건 성공', r[:2] == [200, 200], str(r))
        rows = pg.evaluate("[...document.querySelectorAll('.tx-row')].map(r=>[r.querySelector('.r-sub b').textContent, [...r.querySelectorAll('.badge')].map(e=>e.textContent)])")
        got = {k: v for k, v in rows}
        check(f'{w}px 영수증 스캔 건에는 「영수증 스캔」', got.get('시험 스캔건') == ['영수증 스캔'], str(got.get('시험 스캔건')))
        check(f'{w}px 말로 등록 건에는 「사무소 등록」(「영수증 스캔」 아님)', got.get('시험 말로건') == ['사무소 등록'], str(got.get('시험 말로건')))
        check(f'{w}px 손 등록 건에는 표시 없음', got.get('시험 식당 하나') == [] and got.get('시험 식당 둘') == [], '')
        # 앱에서 말로 등록 건을 열어 저장해도 표시가 바뀌지 않는다(서버 보호 트리거 흉내)
        pg.evaluate("""async () => { const t = window.__ex.store.state.tx.find(x => x.summary === '시험 말로건'); await window.__ex.store.editTx(t.id, { ...t, memo: undefined, summary: '시험 말로건', amount: 8800 }); }""")
        pg.wait_for_timeout(300)
        keep = pg.evaluate("window.__ex.store.state.tx.find(x => x.summary === '시험 말로건').no_receipt")
        check(f'{w}px 앱에서 수정해도 no_receipt 가 그대로', keep is True, str(keep))
        pg.wait_for_timeout(3000)
        shot(pg, f'three_kinds_{w}.png')
        pg.context.close()
    b.close()
print('전체', '통과' if not fails else '실패 ' + str(fails))
sys.exit(1 if fails else 0)
