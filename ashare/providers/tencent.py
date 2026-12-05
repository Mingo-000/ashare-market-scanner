"""Tencent Finance quote endpoint settings shared by collection and diagnostics."""

KLINE_URL = "https://ifzq.gtimg.cn/appstock/app/kline/mkline"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
    "Accept": "application/json,text/plain,*/*",
}
TIMEOUT = (5, 12)
