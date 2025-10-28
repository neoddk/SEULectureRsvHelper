# ./SEULectureRsvHelper/: MIT
# @file        main.py
# @brief       SEULectureRsvHelper main program execution.
# @details     ♪♬ You know the rules, and so do I ~♪♬

import requests
import json
import time
import base64
import pickle
from apscheduler.schedulers.blocking import BlockingScheduler
from contextlib import contextmanager

from urllib.parse import quote, unquote, urlsplit, urlunsplit, parse_qs

from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
import base64 as b64

from config import (
    CAS_USERNAME, CAS_PASSWORD, COOKIE_JAR_PATH,
    verify_code_params, verify_code_headers,
    lecture_headers, lecture_key,
    CAS_URL_GET_PUBKEY, CAS_URL_LOGIN, CAS_URL_VERIFY_TGT, CAS_URL_SEND_STAGE2_CODE,
    EHALL_BASE, LECTURE_APP_BASE, LECTURE_APP_HOME
)

@contextmanager
def page_headers(sess: requests.Session):
    """临时把导航GET的头改成“浏览器页面”，避免XHR头部干扰 Set-Cookie。"""
    old_accept = sess.headers.get("Accept")
    old_xrw = sess.headers.pop("X-Requested-With", None)  # 移除XHR头
    old_uir = sess.headers.get("Upgrade-Insecure-Requests")
    sess.headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    sess.headers["Upgrade-Insecure-Requests"] = "1"
    try:
        yield
    finally:
        if old_accept is None:
            sess.headers.pop("Accept", None)
        else:
            sess.headers["Accept"] = old_accept
        if old_xrw is not None:
            sess.headers["X-Requested-With"] = old_xrw
        if old_uir is None:
            sess.headers.pop("Upgrade-Insecure-Requests", None)
        else:
            sess.headers["Upgrade-Insecure-Requests"] = old_uir


# ===================== 公共 Session =====================
_session = None

def _load_cookies(sess: requests.Session) -> bool:
    try:
        with open(COOKIE_JAR_PATH, 'rb') as f:
            sess.cookies.update(pickle.load(f))
        return True
    except Exception:
        return False

def _save_cookies(sess: requests.Session):
    try:
        with open(COOKIE_JAR_PATH, 'wb') as f:
            pickle.dump(sess.cookies, f)
    except Exception:
        pass

def get_session() -> requests.Session:
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update(lecture_headers)
        _load_cookies(s)
        _session = s
    return _session

# ===================== CAS 无头登录器 =====================
class CasAuthenticator:
    """
    - getChiperKey -> RSA 公钥
    - casLogin 首次提交（可能返回 code=502，需短信二次验证）
    - sendStage2Code 发送短信
    - 读取用户终端输入的 6 位验证码，RSA 加密后重新 casLogin
    - verifyTgt + service=讲座应用首页，完成 SSO 并在 ehall 域落 Cookie
    """
    def __init__(self, sess: requests.Session):
        self.sess = sess

    def _get_rsa_pubkey(self) -> RSA.RsaKey:
        r = self.sess.post(CAS_URL_GET_PUBKEY)
        r.raise_for_status()
        pub = r.json()['publicKey'].replace('-', '+').replace('_', '/')
        pem = f"-----BEGIN RSA PUBLIC KEY-----\n{pub}\n-----END RSA PUBLIC KEY-----"
        return RSA.import_key(pem)

    def _rsa_b64(self, pubkey: RSA.RsaKey, plaintext: str) -> str:
        enc = PKCS1_v1_5.new(pubkey).encrypt(plaintext.encode())
        return b64.b64encode(enc).decode()

    def _cas_login_once(self, enc_pwd_b64: str, enc_sms_b64: str = "") -> dict:
        payload = {
            'captcha': '',
            'loginType': 'account',
            'mobilePhoneNum': '',
            'mobileVerifyCode': enc_sms_b64,      # 二次验证时带上
            'password': enc_pwd_b64,
            'rememberMe': True,
            'service': '',
            'username': CAS_USERNAME,
            'wxBinded': False
        }

        # 避免被 lecture_headers 里误加的 Content-Length 污染
        if 'Content-Length' in self.sess.headers:
            self.sess.headers.pop('Content-Length', None)

        r = self.sess.post(CAS_URL_LOGIN, data=json.dumps(payload), headers={'Content-Type': 'application/json'})
        r.raise_for_status()
        return r.json()

    def _send_sms_code(self):
        payload = {'userId': CAS_USERNAME}

        # 避免被 lecture_headers 里误加的 Content-Length 污染
        if 'Content-Length' in self.sess.headers:
            self.sess.headers.pop('Content-Length', None)

        r = self.sess.post(CAS_URL_SEND_STAGE2_CODE, data=json.dumps(payload), headers={'Content-Type': 'application/json'})
        r.raise_for_status()
        return r.text

    def _verify_tgt_bind_service(self):
        """把 CAS 票据换成 eHall/讲座应用会话：
        ① verifyTgt(service=http首页) -> 得到http票据URL
        ② 先用 https+同ticket 完成会话，如果必要时再用http保底
        ③ 命中首页与根路径，触发 _WEU/GS_SESSIONID/route 初始化
        """
        # ——— 统一把 service 设为 http 版本 ———
        service_http = LECTURE_APP_HOME.replace("https://", "http://")
        if 'Content-Length' in self.sess.headers:
            self.sess.headers.pop('Content-Length', None)

        # A) verifyTgt(service=http)
        resp = self.sess.post(
            CAS_URL_VERIFY_TGT,
            data=json.dumps({'service': service_http}),
            headers={'Content-Type': 'application/json'},
            allow_redirects=False
        )
        resp.raise_for_status()
        redir = resp.json().get('redirectUrl')
        if not redir or "Unauthorized Service" in redir:
            # http保底：直接走 eHall /login?service=http://...
            ehall_http = EHALL_BASE.replace("https://", "http://")
            login_url = f"{ehall_http}/login?service={quote(service_http, safe='')}"
            with page_headers(self.sess):
                self.sess.get(login_url, allow_redirects=True)
            redir = None

        print("[DBG] verifyTgt redirectUrl:", redir or "(fallback /login)")

        # B) 从 redirectUrl（或 fallback）提取 ticket，优先走“https+ticket”
        ticket = None
        if redir and "ticket=" in redir:
            qs = parse_qs(urlsplit(redir).query)
            tvals = qs.get("ticket")
            if tvals:
                ticket = tvals[0]

        # 计算 http/https 的首页与根路径
        service_https = service_http.replace("http://", "https://")
        home_http, home_https = service_http, service_https
        root_http = home_http.rsplit("/", 1)[0] + "/"
        root_https = home_https.rsplit("/", 1)[0] + "/"

        with page_headers(self.sess):
            # B1) 先用“https+ticket”命中（在这一步才下发 _WEU/GS_SESSIONID）
            if ticket:
                parts = list(urlsplit(home_https))
                # 确保 query 仅带 ticket
                parts[3] = f"ticket={ticket}"
                https_ticket_url = urlunsplit(parts)
                self.sess.get(https_ticket_url, allow_redirects=True)

            # B2) 再补一下 https 首页 / 根路径
            self.sess.get(home_https, allow_redirects=True)
            self.sess.get(root_https, allow_redirects=True)

            # B3) 若仍无关键会话，再进行保底操作，命中“http+ticket”与 http 根
            ck = self.sess.cookies.get_dict()
            if not any(k in ck for k in ["_WEU", "GS_SESSIONID", "JSESSIONID"]):
                if ticket:
                    parts = list(urlsplit(home_http))
                    parts[3] = f"ticket={ticket}"
                    http_ticket_url = urlunsplit(parts)
                    self.sess.get(http_ticket_url, allow_redirects=True)
                self.sess.get(home_http, allow_redirects=True)
                self.sess.get(root_http, allow_redirects=True)

        # 打印当前 cookie 键，确认是否拿到关键会话
        ck = self.sess.cookies.get_dict()
        print("[DBG] after bind-service cookies:", list(ck.keys()))



    def login(self, interactive=True):
        # 1) 公钥
        pubkey = self._get_rsa_pubkey()
        enc_pwd_b64 = self._rsa_b64(pubkey, CAS_PASSWORD)

        # 2) 首次尝试
        resp = self._cas_login_once(enc_pwd_b64)
        if resp.get('success'):
            # 直接成功（无需短信验证码）
            self._verify_tgt_bind_service()
            _save_cookies(self.sess)
            print("[CAS] Login success (no need for SMS).")
            return

        # 3) 判断是否要求二次验证（code=502 表示需要 2FA）:contentReference[oaicite:6]{index=6}
        if resp.get('code') == 502:
            print("[CAS] Secondary verification required. Sending SMS...")
            self._send_sms_code()
            if not interactive:
                raise RuntimeError("SMS required but interactive=False")
            sms = input("请输入短信验证码（6位）：").strip()
            # 重新取一次公钥
            pubkey = self._get_rsa_pubkey()
            enc_pwd_b64 = self._rsa_b64(pubkey, CAS_PASSWORD)
            enc_sms_b64 = self._rsa_b64(pubkey, sms)

            # 4) 携带加密后的短信码再次登录
            resp2 = self._cas_login_once(enc_pwd_b64, enc_sms_b64)
            if not resp2.get('success'):
                time.sleep(2)
                raise RuntimeError(f"CAS login failed after SMS. resp={resp2}")

            # 5) 绑定讲座应用 service，完成 SSO
            self._verify_tgt_bind_service()
            _save_cookies(self.sess)
            print("[CAS] Login success with SMS.")
            return

        # 其它失败
        raise RuntimeError(f"CAS login failed: {resp}")

# ===================== 讲座业务函数（统一走 session） =====================
def _safe_json(r: requests.Response):
    try:
        return r.json()
    except Exception:
        print("返回非 JSON：", r.status_code, r.text[:300])
        return {}

def _ensure_logged_in(session: requests.Session):
    url = f"{LECTURE_APP_BASE}/modules/hdyy/queryActivityList.do"

    # A. 先访 http → 再 https 首页，触发应用 Cookie
    home_http = LECTURE_APP_HOME.replace("https://", "http://")
    session.get(home_http, allow_redirects=True)
    session.get(LECTURE_APP_HOME, allow_redirects=True)

    # B. 再试列表接口
    r = session.post(url)
    if r.status_code == 200:
        try:
            if isinstance(r.json(), dict) and r.json().get('code') == 0:
                return True
        except Exception:
            pass

    # C. 走 CAS 登录
    CasAuthenticator(session).login(interactive=True)

    # D. 登录后再次“首访 http→https → 列表接口”
    session.get(home_http, allow_redirects=True)
    session.get(LECTURE_APP_HOME, allow_redirects=True)
    r2 = session.post(url)

    # This is for Debugging.
    if not (r2.status_code == 200 and _safe_json(r2).get('code') == 0):
        print("[DBG] queryActivityList status/text:", r2.status_code, r2.text[:200])
        print("[DBG] cookies keys:", list(session.cookies.get_dict().keys()))
    return (r2.status_code == 200 and _safe_json(r2).get('code') == 0)

def parse_verify_code(img_base64: bytes):
    verify_code_params['file_base64'] = img_base64
    r = requests.post(
        url='http://upload.chaojiying.net/Upload/Processing.php',
        data=verify_code_params,
        headers=verify_code_headers,
    )
    res = r.json()
    if res.get('err_no') == 0:
        return res['pic_str']
    else:
        print(f"解析验证码出错: {res.get('err_str')}")
        return None

def get_target_lecture(key: str):
    session = get_session()
    if not _ensure_logged_in(session):
        print("登录失败，无法获取讲座列表")
        return None

    r = session.post(f"{LECTURE_APP_BASE}/modules/hdyy/queryActivityList.do")
    print("[DBG] list api:", r.status_code, r.text[:200])
    if r.status_code == 401:
        print("401 未授权，尝试重新登录…")
        CasAuthenticator(session).login(interactive=True)
        r = session.post(f"{LECTURE_APP_BASE}/modules/hdyy/queryActivityList.do")

    if r.status_code != 200 or not r.text:
        print("讲座列表接口响应不成功，请检查登录状态！")
        print(r.text[:300])
        return None

    res = _safe_json(r)
    lecture_list = res.get('datas', {}).get('hdlbList')
    if not lecture_list:
        print("当前没有任何讲座可预约！")
        return None

    target_list = [it for it in lecture_list if key in it.get('JZMC', '')]
    if not target_list:
        print("当前关键词没有搜索到任何讲座！")
        return None

    if len(target_list) > 1:
        print("注意！当前关键词匹配多个讲座，默认选择最后一项。")
    return target_list[-1]

def get_lecture_verify_code(wid: str) -> bytes:
    session = get_session()
    if not _ensure_logged_in(session):
        raise RuntimeError("登录失败，无法获取验证码")

    r = session.get(f"{LECTURE_APP_BASE}/modules/hdyy/vcode.do", params={'_': int(time.time() * 1000)})
    if r.status_code == 401:
        print("401 未授权（验证码接口），尝试重新登录…")
        CasAuthenticator(session).login(interactive=True)
        r = session.get(f"{LECTURE_APP_BASE}/modules/hdyy/vcode.do", params={'_': int(time.time() * 1000)})

    res = _safe_json(r)
    base64_str = res.get('datas', '')
    if "base64," in base64_str:
        base64_str = base64_str.split("base64,", 1)[1]
    return base64_str.encode("utf-8")

def reserve_lecture(wid: str, verify_code: str) -> bool:
    session = get_session()
    if not _ensure_logged_in(session):
        print("登录失败，无法预约")
        return False

    params = {'wid': wid, 'vcode': verify_code}
    r = session.post(f"{LECTURE_APP_BASE}/modules/hdyy/addReservation.do", data=params)
    if r.status_code == 401:
        print("401 未授权（预约接口），尝试重新登录…")
        CasAuthenticator(session).login(interactive=True)
        r = session.post(f"{LECTURE_APP_BASE}/modules/hdyy/addReservation.do", data=params)

    res = _safe_json(r)
    print('预约接口响应数据: ', res)
    return res.get('code') == 0 and res.get('datas') == 1

def keep_alive(wid: str):
    session = get_session()
    r = session.post(f"{LECTURE_APP_BASE}/modules/hdyy/getActivityDetail.do", data={'wid': wid})
    if r.status_code == 401:
        print('保活失效，重新登录…')
        CasAuthenticator(session).login(interactive=True)
        r = session.post(f"{LECTURE_APP_BASE}/modules/hdyy/getActivityDetail.do", data={'wid': wid})

    res = _safe_json(r)
    if res.get('code') != 0:
        print('保活失效，请留意重新登录提示！')
    else:
        print('用户身份有效，登录状态保活')

def rob(wid: str):
    print("定时预约任务开始, wid: ", wid)
    verify_code_img_base64 = get_lecture_verify_code(wid)
    verify_code = parse_verify_code(verify_code_img_base64)
    print("解析验证码成功: ", verify_code)
    res = reserve_lecture(wid, verify_code)
    print("预约结果: ", res)

if __name__ == "__main__":
    lecture = get_target_lecture(lecture_key)
    if lecture is None:
        exit(1)

    print('搜索到目标讲座: ', lecture['JZMC'])
    keep_alive(lecture['WID'])

    scheduler = BlockingScheduler()
    scheduler.add_job(keep_alive, 'interval', seconds=30, args=[lecture['WID']])
    # 按需调整开抢时间，一般设置19:0:2-3秒即可，没必要设置得太快
    scheduler.add_job(rob, 'cron', hour=19, minute=0, second=1, args=[lecture['WID']])
    scheduler.start()
