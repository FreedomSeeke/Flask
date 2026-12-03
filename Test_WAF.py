"""本地 CouldTalk 基础安全回归检查。

默认只访问 http://127.0.0.1:8000，不做破坏性操作、不尝试爆破登录，
也不会向第三方地址发起 SSRF 探测。它检查应用自身的安全响应，不能替代
正式渗透测试或证明服务器前面部署了 ModSecurity/WAF。

用法：python Test_WAF.py
指定地址：python Test_WAF.py --url http://127.0.0.1:8000
"""
import argparse
import re
import sys
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urljoin

import requests

# Windows PowerShell/旧控制台常用本地代码页；统一 UTF-8 输出，避免中文结果乱码。
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')


@dataclass
class Check:
    name: str
    run: Callable[[requests.Session, str], tuple[bool, str]]


def fetch(session: requests.Session, base: str, path: str, **kwargs) -> requests.Response:
    return session.get(urljoin(base.rstrip('/') + '/', path.lstrip('/')), timeout=5,
                       allow_redirects=False, **kwargs)


def status_check(name: str, path: str, accepted: set[int], method: str = 'GET', **kwargs) -> Check:
    def run(session: requests.Session, base: str) -> tuple[bool, str]:
        url = urljoin(base.rstrip('/') + '/', path.lstrip('/'))
        response = session.request(method, url, timeout=5, allow_redirects=False, **kwargs)
        ok = response.status_code in accepted
        return ok, f"HTTP {response.status_code}; 期望 {sorted(accepted)}"
    return Check(name, run)


def header_check(header: str, expected: Optional[str] = None) -> Check:
    def run(session: requests.Session, base: str) -> tuple[bool, str]:
        response = fetch(session, base, '/login')
        actual = response.headers.get(header, '')
        ok = bool(actual) and (expected is None or expected.lower() in actual.lower())
        return ok, f"{header}: {actual or '缺失'}"
    return Check(f"安全响应头 {header}", run)


def blocked_payload(name: str, path: str, params: dict, payload: str) -> Check:
    def run(session: requests.Session, base: str) -> tuple[bool, str]:
        response = fetch(session, base, path, params=params)
        reflected = payload.lower() in response.text.lower()
        ok = response.status_code == 403 and not reflected
        return ok, f"HTTP {response.status_code}; {'已拦截' if response.status_code == 403 else '未拦截'}"
    return Check(name, run)


def protected_redirect(name: str, path: str) -> Check:
    def run(session: requests.Session, base: str) -> tuple[bool, str]:
        response = fetch(session, base, path)
        location = response.headers.get('Location', '')
        ok = response.status_code in (302, 303, 401, 403) and ('login' in location.lower() or response.status_code in (401, 403))
        return ok, f"HTTP {response.status_code}; Location={location or '-'}"
    return Check(name, run)


def no_open_redirect(session: requests.Session, base: str) -> tuple[bool, str]:
    response = fetch(session, base, '/login', params={'next': 'https://example.invalid/evil'})
    location = response.headers.get('Location', '')
    ok = not (location.startswith('https://example.invalid') or location.startswith('//example.invalid'))
    return ok, f"HTTP {response.status_code}; Location={location or '-'}"


def upload_requires_auth(session: requests.Session, base: str) -> tuple[bool, str]:
    url = urljoin(base.rstrip('/') + '/', 'upload_file')
    response = session.post(url, files={'file': ('probe.txt', b'harmless test')}, timeout=5,
                            allow_redirects=False)
    ok = response.status_code in (302, 303, 401, 403)
    return ok, f"HTTP {response.status_code}; unauthenticated upload was not accepted"


def sqli_login_probe(session: requests.Session, base: str) -> tuple[bool, str]:
    page = fetch(session, base, '/login')
    token = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text)
    if not token:
        return False, '登录页没有找到 CSRF Token，无法安全执行单次登录探测'
    url = urljoin(base.rstrip('/') + '/', 'login')
    response = session.post(url, data={
        'csrf_token': token.group(1),
        'username': "' OR '1'='1' --",
        'password': 'invalid-security-probe'
    }, timeout=5, allow_redirects=False)
    # 应仍停留在登录页，不能以未经授权的重定向表示登录成功。
    ok = response.status_code == 200
    return ok, f"HTTP {response.status_code}; SQL 注入载荷未绕过登录"


def main() -> int:
    parser = argparse.ArgumentParser(description='CouldTalk 本地 WAF/安全回归检查')
    parser.add_argument('--url', default='http://127.0.0.1:8000', help='目标应用地址（默认端口 8000）')
    args = parser.parse_args()
    base = args.url.rstrip('/') + '/'
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'User-Agent': 'CouldTalk-Security-Check/1.0'})

    checks = [
        status_check('登录页可访问', '/login', {200}),
        protected_redirect('OWASP A01: 未登录不能访问管理后台', '/admin/panel'),
        protected_redirect('OWASP A01: 未登录不能导出管理数据', '/admin/export'),
        status_check('OWASP A05: 上传接口不接受 GET 请求', '/upload_file', {405}, method='GET'),
        Check('OWASP A01: 上传接口拒绝未认证文件', upload_requires_auth),
        status_check('OWASP A02: 缺失 CSRF Token 的注册提交被拒绝', '/register', {400}, method='POST', data={}),
        Check('OWASP A01: 登录 next 参数不能开放重定向', no_open_redirect),
        blocked_payload('WAF: XSS script 标签被拦截', '/login',
                        {'q': '<script>alert(1)</script>'}, '<script>alert(1)</script>'),
        blocked_payload('WAF: XSS 事件属性被拦截', '/login',
                        {'q': '<img src=x onerror=alert(1)>'}, '<img src=x onerror=alert(1)>'),
        blocked_payload('WAF: URL 编码路径穿越被拦截', '/login',
                        {'q': '../../../../etc/passwd'}, '../../../../etc/passwd'),
        blocked_payload('WAF: 命令注入特征被拦截', '/login', {'q': ';id'}, ';id'),
        Check('WAF: 常见扫描器 User-Agent 被拦截',
              lambda session, base: _scanner_probe(session, base)),
        Check('OWASP A03: SQL 注入载荷不能绕过登录', sqli_login_probe),
        status_check('OWASP A05: .env 配置文件不可通过 HTTP 读取', '/.env', {403, 404}),
        status_check('OWASP A05: Git 配置文件不可通过 HTTP 读取', '/.git/config', {403, 404}),
        status_check('OWASP A05: Python 源码不可通过 HTTP 读取', '/app.py', {403, 404}),
        status_check('OWASP A05: TRACE 方法被禁用', '/', {405, 501}, method='TRACE'),
        status_check('静态目录不开放目录列表', '/static/', {403, 404}),
        header_check('X-Frame-Options', 'SAMEORIGIN'),
        header_check('X-Content-Type-Options', 'nosniff'),
        header_check('Content-Security-Policy'),
        header_check('Referrer-Policy'),
    ]

    print('=' * 76)
    print(f'CouldTalk 本地安全检查 | 目标: {base} | {len(checks)} 项')
    print('=' * 76)
    passed = failed = 0
    try:
        # 单独先确认服务在线，避免把整组连接错误误报成漏洞。
        fetch(session, base, '/login')
    except requests.RequestException as exc:
        print(f'无法连接目标服务：{exc}')
        print('请先启动应用，并确认监听地址为 127.0.0.1:8000。')
        return 2

    for check in checks:
        try:
            ok, detail = check.run(session, base)
            if ok:
                passed += 1
                label = '通过'
            else:
                failed += 1
                label = '未通过'
            print(f'[{label}] {check.name} — {detail}')
        except requests.RequestException as exc:
            failed += 1
            print(f'[错误] {check.name} — {exc}')

    print('=' * 76)
    print(f'结果：{passed}/{len(checks)} 通过，{failed} 项需检查。')
    print('说明：这是针对应用 HTTP 行为的安全回归检查，不是完整 OWASP 合规认证或外部 WAF 探测。')
    return 0 if failed == 0 else 1


def _scanner_probe(session: requests.Session, base: str) -> tuple[bool, str]:
    response = fetch(session, base, '/login', headers={'User-Agent': 'Nikto/2.1.6'})
    ok = response.status_code == 403
    return ok, f"HTTP {response.status_code}; {'已拦截' if ok else '未拦截'}"


if __name__ == '__main__':
    sys.exit(main())
