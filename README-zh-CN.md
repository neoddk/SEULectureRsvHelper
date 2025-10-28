# ./SEULectureRsvHelper/: MIT
# @file        README-zh-CN.md
# @brief       SEULectureRsvHelper guidance.
# @details     ♪♬ You know the rules, and so do I ~♪♬

# SEULectureRsvHelper

#### 介绍

This is SEULectureRsvHelper. SEU upgraded the lecture reservation portal to **CAS + SMS 2FA**. I rewrote the whole sign-in and “session landing” flow; this post documents how to use the helper. ♪♬ You know the rules, and so do I ~♪♬

#### 接口账户配置

由于脚本需要自动获取验证码图片，并识别验证码，因此选用超级鹰接口服务。其账户配置过程如下：

1. 访问 http://www.chaojiying.com/ ，注册账号，充值1元作为接口费用。
2. 进入个人中心 > 软件ID，申请一个软件ID。
3. 将用户名，密码，软件ID分别填入到 config.py 中的 verify_code_params['user']，verify_code_params['pass']，verify_code_params['softid']。如下所示：

'''
verify_code_params = {
    'user': 'xxxxxxx',
    'pass': 'xxxxxxx',
    'softid': 'xxxxxxx',
    'codetype': 1902, //可能是这个值，具体看接口服务商的说明
    'file_base64': ''
}
'''

#### 脚本使用

1. 浏览器访问 http://ehall.seu.edu.cn/gsapp/sys/yddjzxxtjappseu/*default/index.do#/hdyy 看能不能正常打开网页登录，如果不行，WiFi切换为非校园网试试，例如手机热点或SEU-ISP，如果SEU-ISP不行就用热点试试。
2. 填入 config.py 中的接口账户配置（超级鹰相关配置 + 学校账号）
3. 填入 config.py 中的目标讲座关键词，例如lecture_key = "【线上】【艺术】乐鉴四境经典·创新·改编·融合的民乐之旅"
4. （可选）设置 main.py 中的scheduler.add_job定时预约任务触发时间，默认常用时间为19:00:02-3s，不要太贪心。
5. 根据requirements.txt安装好相应依赖。
6. 在讲座预约时间开始前30分钟内，运行 main.py ，待讲座预约成功控制台将输出相关信息。（不要太早运行，用户认证证书会过期，导致预约失败）

*. 运行结束后当前目录下会多出一个cookiejar.pkl文件，这是本地持久化，免二次登录。如果之后出问题了就把这个删了换个ip再试试。
