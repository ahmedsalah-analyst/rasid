"""R3 في المتصفح: الجلسة اللي اتقفلت من مكان تاني بترجّع المستخدم لصفحة الدخول ومعاه السبب."""


def _poll(page, expr, timeout_ms=10000, step=200):
    waited = 0
    while waited < timeout_ms:
        try:
            if page.evaluate(expr):
                return True
        except Exception:
            pass   # الصفحة بتتنقل في اللحظة دي — نستنى ونجرّب تاني
        page.wait_for_timeout(step)
        waited += step
    return False


def test_revoked_session_returns_to_sign_in(page, live_server):
    user = live_server["next_admin"]()
    page.goto(live_server["url"] + "/", wait_until="domcontentloaded")
    page.fill("#username", user)
    page.fill("#password", live_server["admin_pass"])
    page.click("#login-btn")
    page.wait_for_timeout(1500)
    page.goto(live_server["url"] + "/data/", wait_until="domcontentloaded")
    assert _poll(page, "() => document.getElementById('ce-table').options.length > 1")
    # «خروج من كل الأجهزة» من جهاز تاني = كل جلسات الحساب اتقفلت
    live_server["sql"](f"UPDATE rasid_sessions s JOIN rasid_users u ON u.user_id = s.user_id "
                       f"SET s.revoked = 1 WHERE u.username = '{user}'")
    try:
        page.evaluate("fetch('/api/my-activity')")
    except Exception:
        pass   # ممكن الصفحة تتنقل قبل ما الـevaluate يرجع
    assert _poll(page, "() => location.pathname === '/'")
    assert _poll(page, "() => !!document.querySelector('.pz-toast') && "
                       "document.querySelector('.pz-toast').textContent.includes('اتقفلت')")
