"""Tencent Finance endpoint settings shared by collectors and diagnostics."""

KLINE_URL = "https://ifzq.gtimg.cn/appstock/app/kline/mkline"
DAILY_KLINE_URL = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"
QUOTE_URL = "https://qt.gtimg.cn/q="
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
    "Accept": "application/json,text/plain,*/*",
}
TIMEOUT = (5, 12)
DAILY_KLINE_TIMEOUT = (8, 20)
