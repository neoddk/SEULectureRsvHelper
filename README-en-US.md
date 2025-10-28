# ./SEULectureRsvHelper/: MIT
# @file        README-en-US.md
# @brief       SEULectureRsvHelper guidance.
# @details     ♪♬ You know the rules, and so do I ~♪♬

# README-en-US

# SEULectureRsvHelper — How I rebuilt an auto-reservation helper for SEU lectures

> A developer’s log on fixing the login flow (CAS + SMS 2FA), the pitfalls that caused endless 401s, and a practical guide to using the tool end-to-end.
> 

---

## Why this project?

SEU upgraded the lecture reservation portal to **CAS + SMS 2FA**. My old script, which naively hit business APIs with hard-coded cookies, immediately ran into **401 Unauthorized**. I rewrote the whole sign-in and “session landing” flow; this post documents what changed and how to use the new helper.

---

## Root cause of the “I logged in but still 401” problem

Logging into **CAS** is only half the story. After CAS returns a `ticket`, you must **redeem that ticket on the eHall/lecture domain** to get first-party cookies (e.g., `_WEU`, `GS_SESSIONID`). Without that **ticket → site session** step, list or reservation APIs will stay 401 even though CAS login “succeeds.” The exact chain (including **http → https** order) matters for cookies to be issued.

---

## My debugging toolbox (the few tricks that make issues obvious)

- **Browser Network panel (F12)**
    
    Turn on *Preserve log* and *Disable cache*. Visit the lecture homepage and **inspect the redirect chain**: CAS login → back to eHall `/login?service=...` → the first `ticket=ST-...` request (often **http**) → the final **https** page should set `Set-Cookie: _WEU=...; GS_SESSIONID=...`.
    
- **Minimal script logging**
    
    Print the key URLs (especially the **`verifyTgt redirectUrl`**), the **names** of cookies currently stored (not their values), and the **first ~200 chars** of any non-200 response. For “page-like” GETs, temporarily remove `X-Requested-With` and use a browser-style `Accept`; some servers won’t send `Set-Cookie` to AJAX-looking requests.
    

---

## Architecture in one picture (words)

1. **Headless CAS login**
    
    Fetch CAS public key → RSA-encrypt password/SMS → `casLogin` (retry with SMS when needed). Encapsulated in `CasAuthenticator`.
    
2. **Bind CAS ticket to the lecture app (session landing)**
    
    Call `verifyTgt` with **service = lecture homepage (http variant)** → receive **`redirectUrl`** (a ticketed **http** URL) → then **hit the same homepage over https using the same ticket** so the server finally sets `_WEU/GS_SESSIONID`. Treat these **page-style GETs** like a browser (drop `X-Requested-With`). If `Unauthorized Service`, fall back to `ehall/login?service=http://...`.
    
3. **Health check & initialization**
    
    After login, GET **http** homepage, then **https** homepage; then call the list API and expect `code: 0`. On failure, log status, first 200 chars, and cookie names; re-login if needed.
    

---

## Complete request flow (canonical sequence)

- `POST .../getChiperKey` → obtain `publicKey` for RSA
- `POST .../casLogin` (possibly `code=502` → send SMS → login again)
- `POST .../verifyTgt` with `service=http://.../*default/index.do` → receive **ticketed http URL**
- **CRITICAL:** `GET https://.../*default/index.do?ticket=ST-...` → response sets `_WEU`, `GS_SESSIONID`, `route`
- Initialization GETs (http then https), then the list API:`POST .../modules/hdyy/queryActivityList.do` → expect `{ code: 0, ... }`
- Later: captcha fetch, solve, and `addReservation.do` with `wid` + `vcode`.

---

## The biggest pitfalls (and their fixes)

1. **415 Unsupported Media Type**
    
    CAS endpoints expect **JSON**; missing `Content-Type: application/json` causes 415. Use `json=payload` or ensure headers+body match.
    
2. **“Username contains illegal characters”**
    
    A stray global header (e.g., `Content-Length: 0`) nuked the JSON body, so the server parsed an empty request. Also: don’t leave placeholders as real credentials. Clean any cross-polluting headers.
    
3. **Login OK, list API still 401**
    
    Only got CAS-side `TGT/route` and never received `_WEU/GS_SESSIONID` on the **eHall/lecture domain**. Follow the **http ticket URL → https with same ticket** pattern; treat “page” GETs like a browser (drop `X-Requested-With`).
    
4. **`ticket=Unauthorized Service`**
    
    `service` isn’t whitelisted. Point `service` to the actual **http homepage** or use `ehall/login?service=http://...` as a fallback.
    

---

## How to use SEULectureRsvHelper

> The following mirrors the project’s working flow and the production chain above.
> 

### 1) Prepare environment

- ****Credentials**** via env vars (recommended):

```bash
export SEU_CAS_USER=“your_id”
export SEU_CAS_PASS=“your_password”
```

- Keep cookies **out of git**; if you persist a `cookiejar.pkl`, add it to `.gitignore`.

### 2) Run the helper

- Start the script; it will:
    1. perform headless CAS login (prompting for the **6-digit SMS** when needed),
    2. **bind** the CAS ticket to the lecture app (http→https ticket landing),
    3. run a **health check** (http first-visit, then https) and **list** upcoming lectures expecting `code:`

### 3) Make a reservation

- For a selected `WID`:
    - fetch captcha (`vcode` as base64),
    - solve it (e.g., via a third-party solver),
    - `POST .../addReservation.do` with `{ wid, vcode }`. Expect `{ "code": 0, "datas": 1 }`.

### 4) Keep the session alive

- Ping a detail endpoint every ~30s if you’re holding a slot or waiting to book.

## Troubleshooting Quick Table

| Symptom | Likely cause | Quick fix |
| --- | --- | --- |
| `415 Unsupported Media Type` | Missing JSON headers/body | Use `json=...` or set `Content-Type: application/json`. 👾 |
| `“用户名含有非法字符”` | Broken body due to bad global headers; placeholder creds | Remove `Content-Length`, etc.; fill real credentials. 👾  |
| CAS login OK, APIs 401 | No `_WEU/GS_SESSIONID` issued | Follow **http ticket URL → https + same ticket**; do page-style GETs. 👾  |
| `ticket=Unauthorized Service` | Wrong `service` | Use the **http homepage** or `ehall/login?service=http://...`. |