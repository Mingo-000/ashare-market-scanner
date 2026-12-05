"""Tencent Finance endpoint settings shared by collectors and diagnostics."""

KLINE_URL = "https://ifzq.gtimg.cn/appstock/app/kline/mkline"
DAILY_KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://gu.qq.com/",
    "Accept": "application/json,text/plain,*/*",
}
TIMEOUT = (5, 12)
DAILY_KLINE_TIMEOUT = (8, 20)
