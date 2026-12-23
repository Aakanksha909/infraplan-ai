"""Exercise the actual workspace and optionally capture desktop/mobile screenshots."""
import argparse, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

def run(screenshots=None):
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        url = f'http://127.0.0.1:{port}'
        env = {**os.environ, 'INFRAPLAN_DB': str(Path(tmp) / 'test.sqlite'), 'INFRAPLAN_MODE': 'offline'}
        with open(Path(tmp) / 'server.log', 'w+') as log:
            server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'infraplan.api:app', '--host', '127.0.0.1', '--port', str(port)], env=env, stdout=log, stderr=log)
            try:
                for _ in range(100):
                    try:
                        with urlopen(url + '/health', timeout=1) as r:
                            if r.status == 200:
                                break
                    except OSError:
                        time.sleep(0.1)
                else:
                    log.seek(0)
                    raise RuntimeError('Server did not start:\n' + log.read())
                with sync_playwright() as p:
                    executable = os.getenv('CHROMIUM_EXECUTABLE')
                    opts = {'executable_path': executable} if executable else {}
                    browser = p.chromium.launch(headless=True, **opts)
                    page = browser.new_page(viewport={'width': 1440, 'height': 1100}, device_scale_factor=1)
                    errors = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.goto(url, wait_until='domcontentloaded')
                    page.locator('.plan').first.wait_for(timeout=60000)
                    assert page.locator('.plan').count() == 4
                    assert 'Independent checks passed' in page.locator('#verify').inner_text()
                    page.locator('[data-plan=resilient]').click()
                    assert 'Resilient plan' == page.locator('#plan-title').inner_text()
                    page.locator('#lines .source-link').first.click()
                    assert page.locator('#source-dialog').is_visible()
                    page.locator('#close-source').click()
                    page.locator('#unavailable').select_option(index=1)
                    page.locator('#simulate').click()
                    page.wait_for_function("document.querySelector('#risk-result').textContent.includes('devices available')", timeout=30000)
                    page.locator('#replan').click()
                    page.locator('[data-plan=replan]').wait_for(timeout=60000)
                    page.locator('#review').click()
                    page.wait_for_function("document.querySelector('#review').textContent.includes('Reviewed locally')")
                    with page.expect_download() as download:
                        page.locator('#export').click()
                    assert download.value.suggested_filename.endswith('.xlsx')
                    page.locator('#budget').fill('10000')
                    page.locator('#generate').click()
                    page.wait_for_function("document.querySelector('#status').textContent.includes('Minimum modelled budget')", timeout=60000)
                    page.locator('#reset').click()
                    page.locator('#generate').click()
                    page.locator('[data-plan=balanced]').wait_for(timeout=60000)
                    page.locator('[data-plan=balanced]').click()
                    assert not errors, errors
                    if screenshots:
                        path = Path(screenshots)
                        path.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(path / 'dashboard.png'), full_page=True, animations='disabled')
                    mobile = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True)
                    mobile.goto(url, wait_until='domcontentloaded')
                    mobile.locator('[data-plan=balanced]').wait_for(timeout=60000)
                    assert mobile.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                    if screenshots:
                        mobile.screenshot(path=str(path / 'mobile.png'), full_page=True, animations='disabled')
                    browser.close()
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
    print('Browser smoke passed (FastAPI)')
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--screenshots')
    run(parser.parse_args().screenshots)
