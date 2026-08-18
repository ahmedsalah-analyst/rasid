"""
powerbi.py — توليد Power BI embed token من السيرفر (embed آمن — «App owns data»).

⚠️ كود «أعمى»: مكتوب حسب توثيق Power BI REST API + Azure AD client-credentials،
   بس متجرّبش هنا (محتاج service principal + Power BI Pro + تقرير منشور حقيقي).
   العميل بيحطّ الأسرار في app_config.json ويختبره بنفسه.

الأسرار المطلوبة في app_config.json:
    "powerbi": { "tenant_id": "...", "client_id": "...", "client_secret": "..." }
وكل خانة powerbi:
    { "mode": "powerbi", "workspace_id": "...", "report_id": "...", "embed_url": "..." }

مرجع: learn.microsoft.com/power-bi/developer/embedded (Embed for your customers).
"""
import json
import urllib.parse
import urllib.request

_AAD_SCOPE = "https://analysis.windows.net/powerbi/api/.default"


def _http_post_json(url, data=None, headers=None, form=False):
    if form:
        body = urllib.parse.urlencode(data).encode()
        hdrs = {"Content-Type": "application/x-www-form-urlencoded"}
    else:
        body = json.dumps(data or {}).encode()
        hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def _aad_token(tenant_id, client_id, client_secret):
    """AAD access token عبر client credentials (service principal)."""
    url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": _AAD_SCOPE,
    }
    res = _http_post_json(url, data, form=True)
    tok = res.get("access_token")
    if not tok:
        raise RuntimeError("مفيش access_token من Azure AD — راجع أسرار الـ service principal")
    return tok


def get_embed_token(slot: dict, pbi_cfg: dict) -> dict:
    """
    بترجّع {token, embed_url, report_id, expiration} جاهزين للـ powerbi-client في الـfront.
    بترمي استثناء بوصف واضح لو الإعداد ناقص أو الطلب فشل.
    """
    tenant = (pbi_cfg or {}).get("tenant_id")
    client = (pbi_cfg or {}).get("client_id")
    secret = (pbi_cfg or {}).get("client_secret")
    wsid   = slot.get("workspace_id")
    rptid  = slot.get("report_id")
    if not all([tenant, client, secret, wsid, rptid]):
        raise RuntimeError("إعداد Power BI ناقص (tenant/client/secret/workspace_id/report_id)")

    aad = _aad_token(tenant, client, secret)
    auth = {"Authorization": f"Bearer {aad}"}

    # embed_url: من الإعداد وإلا نجيبه من تفاصيل التقرير
    embed_url = slot.get("embed_url")
    if not embed_url:
        rurl = f"https://api.powerbi.com/v1.0/myorg/groups/{wsid}/reports/{rptid}"
        req = urllib.request.Request(rurl, headers=auth)
        with urllib.request.urlopen(req, timeout=25) as r:
            embed_url = json.loads(r.read().decode("utf-8")).get("embedUrl")

    # GenerateToken (View)
    gen_url = f"https://api.powerbi.com/v1.0/myorg/groups/{wsid}/reports/{rptid}/GenerateToken"
    res = _http_post_json(gen_url, {"accessLevel": "View"}, headers=auth)
    token = res.get("token")
    if not token:
        raise RuntimeError("Power BI ما رجّعش embed token")
    return {
        "token": token,
        "embed_url": embed_url,
        "report_id": rptid,
        "expiration": res.get("expiration"),
    }
