"""台灣縣市與海外地區清單與各來源的地區對應。

單一真實來源：前端的地區格、104 來源端 `area` 代碼、LinkedIn `location` 參數、
以及結果端 location 過濾，都共用這份表。
台灣縣市 `code` 取自 104 官方 Area.json（新竹、嘉義 104 本就縣市併為一碼）；
海外地區 `code` 為 `None`，透過 `linkedin_location` 向 LinkedIn 搜尋，並於結果端比對 `aliases`。
"""
from __future__ import annotations

# 順序與前端地區格一致。
# key：顯示文字（前端直接顯示、後端據此回查）；
# code：104 area 代碼（海外地區為 None）；
# linkedin_location：傳給 LinkedIn 搜尋的地點名稱（台灣縣市預設為 "Taiwan"）；
# aliases：結果端 location 子字串比對。
TAIWAN_REGIONS: list[dict] = [
    {"key": "台北市", "code": "6001001000", "aliases": ["台北", "臺北", "taipei"]},
    {"key": "新北市", "code": "6001002000", "aliases": ["新北", "new taipei"]},
    {"key": "桃園市", "code": "6001005000", "aliases": ["桃園", "taoyuan"]},
    {"key": "台中市", "code": "6001008000", "aliases": ["台中", "臺中", "taichung"]},
    {"key": "台南市", "code": "6001014000", "aliases": ["台南", "臺南", "tainan"]},
    {"key": "高雄市", "code": "6001016000", "aliases": ["高雄", "kaohsiung"]},
    {"key": "基隆市", "code": "6001004000", "aliases": ["基隆", "keelung"]},
    {"key": "新竹縣市", "code": "6001006000", "aliases": ["新竹", "hsinchu"]},
    {"key": "苗栗縣", "code": "6001007000", "aliases": ["苗栗", "miaoli"]},
    {"key": "彰化縣", "code": "6001010000", "aliases": ["彰化", "changhua"]},
    {"key": "南投縣", "code": "6001011000", "aliases": ["南投", "nantou"]},
    {"key": "雲林縣", "code": "6001012000", "aliases": ["雲林", "yunlin"]},
    {"key": "嘉義縣市", "code": "6001013000", "aliases": ["嘉義", "chiayi"]},
    {"key": "屏東縣", "code": "6001018000", "aliases": ["屏東", "pingtung"]},
    {"key": "宜蘭縣", "code": "6001003000", "aliases": ["宜蘭", "yilan"]},
    {"key": "花蓮縣", "code": "6001020000", "aliases": ["花蓮", "hualien"]},
    {"key": "台東縣", "code": "6001019000", "aliases": ["台東", "臺東", "taitung"]},
]

OVERSEAS_REGIONS: list[dict] = [
    {
        "key": "美國",
        "code": None,
        "linkedin_location": "United States",
        "aliases": [
            "united states", "usa", "u.s.", "美國", "america",
            "california", "new york", "san francisco", "舊金山", "旧金山",
            "bay area", "silicon valley", "seattle", "austin",
            "boston", "texas", "washington", "chicago", "los angeles",
            "san jose", "sunnyvale", "mountain view", "menlo park",
            ", ca", ", ny", ", tx", ", wa", ", ma", ", il", ", co",
            ", va", ", ga", ", nc", ", fl", ", pa", ", nj", ", or",
            ", az", ", ut", ", mn", ", oh", ", mi",
        ],
    },
    {
        "key": "日本",
        "code": None,
        "linkedin_location": "Japan",
        "aliases": [
            "japan", "日本", "tokyo", "東京", "osaka", "大阪",
            "fukuoka", "福岡", "kyoto", "京都", "yokohama", "橫濱", "nagoya", "名古屋",
        ],
    },
    {
        "key": "澳洲",
        "code": None,
        "linkedin_location": "Australia",
        "aliases": [
            "australia", "澳洲", "澳大利亞", "sydney", "雪梨", "悉尼",
            "melbourne", "墨爾本", "brisbane", "布里斯本", "perth", "伯斯",
            "canberra", "adelaide",
        ],
    },
    {
        "key": "荷蘭",
        "code": None,
        "linkedin_location": "Netherlands",
        "aliases": [
            "netherlands", "the netherlands", "荷蘭",
            "amsterdam", "阿姆斯特丹", "rotterdam", "鹿特丹",
            "utrecht", "eindhoven", "the hague", "delft",
        ],
    },
    {
        "key": "德國",
        "code": None,
        "linkedin_location": "Germany",
        "aliases": [
            "germany", "deutschland", "德國",
            "berlin", "柏林", "munich", "münchen", "慕尼黑",
            "frankfurt", "法蘭克福", "hamburg", "漢堡",
            "stuttgart", "cologne", "köln", "düsseldorf",
        ],
    },
    {
        "key": "英國",
        "code": None,
        "linkedin_location": "United Kingdom",
        "aliases": [
            "united kingdom", "uk", "u.k.", "england", "britain", "great britain", "英國",
            "london", "倫敦", "manchester", "曼徹斯特", "edinburgh", "愛丁堡",
            "cambridge", "oxford", "bristol", "birmingham",
        ],
    },
]

REGIONS: list[dict] = [*TAIWAN_REGIONS, *OVERSEAS_REGIONS]

_BY_KEY = {r["key"]: r for r in REGIONS}
KEYS = [r["key"] for r in REGIONS]
OVERSEAS_KEYS = [r["key"] for r in OVERSEAS_REGIONS]


def parse_keys(raw: str | None) -> list[str]:
    """前端傳來的逗號字串 → 有效地區 key（保序、去重、丟掉未知值）。"""
    out: list[str] = []
    for part in (raw or "").split(","):
        k = part.strip()
        if k in _BY_KEY and k not in out:
            out.append(k)
    return out


def area_codes(keys: list[str]) -> list[str]:
    """選定地區 → 104 area 代碼（僅含台灣縣市，保序去重）。"""
    out: list[str] = []
    for k in keys:
        r = _BY_KEY.get(k)
        code = r.get("code") if r else None
        if code and code not in out:
            out.append(code)
    return out


def linkedin_locations(keys: list[str]) -> list[str]:
    """選定地區 → LinkedIn 搜尋用 location 清單（保序去重；空則預設 ['Taiwan']）。"""
    if not keys:
        return ["Taiwan"]
    out: list[str] = []
    for k in keys:
        r = _BY_KEY.get(k)
        if not r:
            continue
        loc = r.get("linkedin_location") or "Taiwan"
        if loc not in out:
            out.append(loc)
    return out or ["Taiwan"]


def linkedin_deeplink_location(keys: list[str]) -> str:
    """產生 LinkedIn 深連結用的單一代表地區字串。"""
    if not keys:
        return "Taiwan"
    r = _BY_KEY.get(keys[0])
    if r and r.get("linkedin_location"):
        return r["linkedin_location"]
    return f"{keys[0]}, Taiwan"


def match_location(location: str | None, keys: list[str]) -> bool:
    """結果端：job location 是否落在選定縣市（任一別名子字串命中）。

    keys 為空 → 不限，一律 True。location 空/未知 → 視為命中（不因缺地點而誤殺；
    104 一定有地點且已於來源端用 area 篩過，這裡只是其餘來源的保險）。
    """
    if not keys:
        return True
    loc = (location or "").lower()
    if not loc.strip():
        return True
    for k in keys:
        r = _BY_KEY.get(k)
        if r and any(a.lower() in loc for a in r["aliases"]):
            return True
    return False
