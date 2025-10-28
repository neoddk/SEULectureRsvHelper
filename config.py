# ./SEULectureRsvHelper/: MIT
# @file        config.py
# @brief       Various configuration information for SEULectureRsvHelper main program execution.
# @details     ♪♬ You know the rules, and so do I ~♪♬

# === 用户配置：用于 CAS + 短信二次验证 ===
CAS_USERNAME = "12345678"
CAS_PASSWORD = "pA55w0rD"

# === Cookie 持久化 ===
COOKIE_JAR_PATH = "cookiejar.pkl"  # 本地持久化，免二次登录

# === 超级鹰/验证码解析 ===
verify_code_params = {
    'user': 'xxxxxxx',
    'pass': 'xxxxxxx',
    'softid': 'xxxxxxx',
    'codetype': 1902,
    'file_base64': ''
}

verify_code_headers = {
    'Connection': 'Keep-Alive',
    'User-Agent': 'Mozilla/4.0 (compatible; MSIE 8.0; Windows NT 5.1; Trident/4.0)',
}

# === 讲座系统通用请求头（不用放 Cookie） ===
lecture_headers = {
    'Accept': '*/*',
    'Accept-Encoding': 'gzip, deflate, br',
    'Accept-Language': 'zh-CN,zh;q=0.9,zh-TW;q=0.8,en-US;q=0.7,en;q=0.6',
    'Connection': 'keep-alive',
    'Origin': 'https://ehall.seu.edu.cn',
    'Referer': 'https://ehall.seu.edu.cn/gsapp/sys/yddjzxxtjappseu/*default/index.do',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129 Safari/537.36',
    'X-Requested-With': 'XMLHttpRequest',
}

# === 同域 CAS & 二次验证接口 ===
CAS_URL_GET_PUBKEY       = 'https://auth.seu.edu.cn/auth/casback/getChiperKey'
CAS_URL_LOGIN            = 'https://auth.seu.edu.cn/auth/casback/casLogin'
CAS_URL_VERIFY_TGT       = 'https://auth.seu.edu.cn/auth/casback/verifyTgt'
CAS_URL_SEND_STAGE2_CODE = 'https://auth.seu.edu.cn/auth/casback/sendStage2Code'  # 发送短信验证码

# 讲座应用基址
EHALL_BASE = "https://ehall.seu.edu.cn"
LECTURE_APP_BASE = f"{EHALL_BASE}/gsapp/sys/yddjzxxtjappseu"
LECTURE_APP_HOME = f"{LECTURE_APP_BASE}/*default/index.do"  # 作为 verifyTgt 的 service

# === 目标讲座关键词 ===
lecture_key = "【线上】【艺术】乐鉴四境经典·创新·改编·融合的民乐之旅"
