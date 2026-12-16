#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
原神角色养成记录 - 本地助手（零依赖，纯标准库）
====================================================
功能：
  1. 本地服务器：在浏览器里直接服务 index.html（启动后自动打开应用窗口）
  2. UID 展柜同步：输入 UID 走 Enka 展柜接口同步角色/武器/圣遗物（无需登录），
     多线路抓取 + 磁盘缓存，中文名来自 Enka 官方 store/gi/locs.json
  ※ 米游社登录/同步通道已撤下（扫码风控无法绕过），完整代码备份在
     backup/米游社登录功能备份/，需要时可整体恢复。

启动：双击 原神养成记录助手.exe（打包版），或命令行 python genshin-helper.py
"""
import hashlib
import base64
import io
import zipfile
import xml.etree.ElementTree as ET
import ctypes
from ctypes import wintypes
import json
import re
import os
import csv
import datetime
import posixpath
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---------------- 配置 ----------------
PORT = int(os.environ.get("HELPER_PORT", "8642"))
HERE = os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__))
BASE = getattr(sys, "_MEIPASS", HERE)               # PyInstaller 打包后资源目录
INDEX_HTML = os.path.join(BASE, "index.html")
APP_DATA = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "genshin-roster")
os.makedirs(APP_DATA, exist_ok=True)
HEARTBEAT_TIMEOUT = 20
LAST_HEARTBEAT = time.time()
HEARTBEAT_LOCK = threading.Lock()
# ---------------- UID 展柜同步（Enka 线路，无需登录） ----------------
# 数据源：enka.network/api/uid/{uid}（国内直连常被墙，走多线路赛跑 + 磁盘缓存兜底）
# 名字解析：Enka 官方 store/gi/locs.json（zh-cn，含全部角色/武器名的 Enka hash 映射）
#           + store/characters.json（SkillOrder 天赋顺序）
ENKA_UID_URL = "https://enka.network/api/uid/"
ENKA_LOC_URL = "https://gcore.jsdelivr.net/gh/EnkaNetwork/API-docs@master/store/gi/locs.json"
ENKA_AVATAR_URL = "https://gcore.jsdelivr.net/gh/EnkaNetwork/API-docs@master/store/gi/avatars.json"
ENKA_WEAPON_URL = "https://gcore.jsdelivr.net/gh/EnkaNetwork/API-docs@master/store/gi/weapons.json"
ENKA_LOCS_CACHE = os.path.join(HERE, "enka静态数据缓存.json")
ENKA_UID_CACHE = os.path.join(HERE, "展柜缓存.json")
UID_CACHE_TTL = 6 * 3600          # 展柜数据缓存 6 小时
STATIC_TTL = 7 * 24 * 3600        # 静态名字数据缓存 7 天

EQUIP_SLOT = {                    # Enka equipType → 应用内部位
    "EQUIP_BRACER": "花", "EQUIP_NECKLACE": "羽", "EQUIP_SHOES": "沙",
    "EQUIP_RING": "杯", "EQUIP_DRESS": "头",
}
SUBSTAT_MAP = {                   # Enka appendPropId → 应用内属性键（百分比带%号）
    "FIGHT_PROP_HP": "生命值", "FIGHT_PROP_HP_PERCENT": "生命值%",
    "FIGHT_PROP_ATTACK": "攻击力", "FIGHT_PROP_ATTACK_PERCENT": "攻击力%",
    "FIGHT_PROP_DEFENSE": "防御力", "FIGHT_PROP_DEFENSE_PERCENT": "防御力%",
    "FIGHT_PROP_CRITICAL": "暴击率", "FIGHT_PROP_CRITICAL_HURT": "暴击伤害",
    "FIGHT_PROP_CHARGE_EFFICIENCY": "元素充能", "FIGHT_PROP_ELEMENT_MASTERY": "元素精通",
}
MAIN_MAP = {                      # Enka 主词条 appendPropId → 圣遗物筛选模块的主词条名
    "FIGHT_PROP_HP": "固定生命值", "FIGHT_PROP_ATTACK": "固定攻击力",
    "FIGHT_PROP_HP_PERCENT": "生命值%", "FIGHT_PROP_ATTACK_PERCENT": "攻击力%",
    "FIGHT_PROP_DEFENSE_PERCENT": "防御力%",
    "FIGHT_PROP_CHARGE_EFFICIENCY": "元素充能效率", "FIGHT_PROP_ELEMENT_MASTERY": "元素精通",
    "FIGHT_PROP_CRITICAL": "暴击率", "FIGHT_PROP_CRITICAL_HURT": "暴击伤害",
    "FIGHT_PROP_HEAL_ADD": "治疗加成",
    "FIGHT_PROP_FIRE_ADD_HURT": "火元素伤害加成", "FIGHT_PROP_ELEC_ADD_HURT": "雷元素伤害加成",
    "FIGHT_PROP_WATER_ADD_HURT": "水元素伤害加成", "FIGHT_PROP_GRASS_ADD_HURT": "草元素伤害加成",
    "FIGHT_PROP_WIND_ADD_HURT": "风元素伤害加成", "FIGHT_PROP_ROCK_ADD_HURT": "岩元素伤害加成",
    "FIGHT_PROP_ICE_ADD_HURT": "冰元素伤害加成", "FIGHT_PROP_PHYSICAL_ADD_HURT": "物理伤害加成",
}
ENKA_RELICS_URL = "https://gcore.jsdelivr.net/gh/EnkaNetwork/API-docs@master/store/gi/relics.json"


def fetch_url_lines(url, timeout=15):
    """多线路抓取：直连 → cors.lol → allorigins → codetabs，逐条尝试"""
    attempts = [
        url,
        "https://api.cors.lol/?url=" + urllib.parse.quote(url, safe=""),
        "https://api.allorigins.win/raw?url=" + urllib.parse.quote(url, safe=""),
        "https://api.codetabs.com/v1/proxy?quest=" + url,
    ]
    errs = []
    for u in attempts:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 genshin-roster/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            errs.append(u.split("/")[2] + ": " + str(e)[:60])
    raise RuntimeError("所有线路均失败 → " + "；".join(errs))


def load_static():
    """Enka 静态数据：zh 名字表 + 角色元数据（天赋顺序）+ 武器表 + 套装表。7 天缓存，失败读旧缓存"""
    cache = None
    if os.path.exists(ENKA_LOCS_CACHE):
        try:
            cache = json.load(open(ENKA_LOCS_CACHE, encoding="utf-8"))
            if time.time() - cache.get("ts", 0) < STATIC_TTL and "sets" in cache:
                return cache["zh"], cache["meta"], cache["weapons"], cache["sets"]
        except Exception:
            pass
    try:
        zh = json.loads(fetch_url_lines(ENKA_LOC_URL).decode("utf-8"))["zh-cn"]
        meta = json.loads(fetch_url_lines(ENKA_AVATAR_URL).decode("utf-8"))
        weapons = json.loads(fetch_url_lines(ENKA_WEAPON_URL).decode("utf-8"))
        sets = json.loads(fetch_url_lines(ENKA_RELICS_URL).decode("utf-8")).get("Sets") or {}
    except Exception as e:
        if cache and "sets" in cache:
            return cache["zh"], cache["meta"], cache["weapons"], cache["sets"]
        raise RuntimeError(f"Enka 静态数据获取失败（{e}）")
    with open(ENKA_LOCS_CACHE, "w", encoding="utf-8") as f:
        json.dump({"ts": time.time(), "zh": zh, "meta": meta, "weapons": weapons, "sets": sets}, f, ensure_ascii=False)
    return zh, meta, weapons, sets


def parse_enka(raw_json):
    """Enka 展柜 JSON → 应用格式 {characters, pool}（前端确认/写入流程专用）"""
    zh, meta, weapons, sets = load_static()
    data = json.loads(raw_json)
    avlist = data.get("avatarInfoList") or []
    if not avlist:
        raise RuntimeError("该 UID 没有公开的展柜数据——请在游戏内「设置 → 展柜」设为公开后重试")
    characters, pool = [], []
    for av in avlist:
        aid = str(av.get("avatarId") or av.get("avatarID") or "")
        m = meta.get(aid) or {}
        name = zh.get(str(m.get("NameTextMapHash"))) or ("未知角色#" + aid)
        level = int(float((av.get("propMap") or {}).get("4001", {}).get("val", 1)))
        rec = {"name": name, "level": level, "constellation": len(av.get("talentIdList") or []),
               "role": "", "notes": "", "weaponCopy": 1, "weapon": "待定", "weaponLevel": None}
        sl = av.get("skillLevelMap") or {}
        extra = av.get("proudSkillExtraLevelMap") or {}
        order = m.get("SkillOrder") or []
        if len(order) >= 3:
            rec["talents"] = [int(sl.get(str(s), 1)) + int(extra.get(str(s), 0)) for s in order[:3]]
        for eq in av.get("equipList") or []:
            flat = eq.get("flat") or {}
            itype = flat.get("itemType") or ""
            if itype == "ITEM_WEAPON":
                wh = zh.get(str(flat.get("nameTextMapHash")))
                if not wh:                                   # 兜底：itemId → weapons.json → hash → 名字
                    wm = weapons.get(str(eq.get("itemId"))) or {}
                    wh = zh.get(str(wm.get("NameTextMapHash")))
                rec["weapon"] = wh or ("未知武器#" + str(eq.get("itemId")))
                rec["weaponLevel"] = (eq.get("weapon") or {}).get("level")
            elif itype == "ITEM_RELIQUARY":
                slot = EQUIP_SLOT.get(flat.get("equipType") or "")
                if not slot:
                    continue
                subs = []
                for s in flat.get("reliquarySubstats") or []:
                    k = SUBSTAT_MAP.get(s.get("appendPropId") or s.get("appendPropID") or "")
                    v = float(s.get("statValue") or s.get("propValue") or 0)
                    if k and v > 0:
                        subs.append({"t": k, "v": round(v, 1)})
                if subs:
                    main = MAIN_MAP.get((flat.get("reliquaryMainstat") or {}).get("mainPropId") or "")
                    # Enka 圣遗物等级 1~21 对应游戏 +0~+20
                    lv = max(0, int((eq.get("reliquary") or {}).get("level", 1)) - 1)
                    sm = sets.get(str(flat.get("setId"))) or {}
                    set_name = zh.get(str(sm.get("Name")))
                    pool.append({"slot": slot, "owner": name, "sub": subs, "main": main,
                                 "lv": lv, "set": set_name})
        characters.append(rec)
    return characters, pool


# ---------------- 展柜缓存（6 小时） ----------------
def uid_cache_get(uid, refresh):
    if os.path.exists(ENKA_UID_CACHE) and not refresh:
        try:
            c = json.load(open(ENKA_UID_CACHE, encoding="utf-8"))
            e = c.get(str(uid))
            if e and time.time() - e["ts"] < UID_CACHE_TTL:
                return e["data"]
        except Exception:
            pass
    return None


def uid_cache_put(uid, data):
    try:
        c = {}
        if os.path.exists(ENKA_UID_CACHE):
            try:
                c = json.load(open(ENKA_UID_CACHE, encoding="utf-8"))
            except Exception:
                pass
        c[str(uid)] = {"ts": time.time(), "data": data}
        with open(ENKA_UID_CACHE, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False)
    except Exception:
        pass


# ---------------- 百度网盘云端同步（个人开放平台 API） ----------------
# 机制：百度同步密钥.txt（两行 AppKey/SecretKey）→ OAuth 授权码换 token（凭证存百度凭证.json，
# 自动刷新）→ 云端 /apps/专属目录/genshin-roster-backup.json 与本机 db 互相同步。
# 决策在网页端做（比较云端 mtime 与本机记录），助手只提供 pull/push 原子操作。
BAIDU_KEY_FILE = os.path.join(HERE, "baidu-keys.txt")            # 兼容旧中文名：百度同步密钥.txt
BAIDU_KEY_FILE_OLD = os.path.join(HERE, "百度同步密钥.txt")
BAIDU_CRED_FILE = os.path.join(HERE, "baidu-credential.json")     # 兼容旧中文名：百度凭证.json
BAIDU_KEY_STORE = os.path.join(APP_DATA, "baidu-keys.json")
BAIDU_OAUTH = "https://openapi.baidu.com/oauth/2.0"
BAIDU_API = "https://pan.baidu.com/rest/2.0"               # 注意：路径 qs 以 /xpan/ 开头，这里不能带 xpan
BAIDU_REDIRECT = "https://openapi.baidu.com/oauth/2.0/login_success"   # 桌面应用标准回跳页（显示授权码）
CLOUD_BACKUP_NAME = "genshin-roster-backup.json"
BAIDU_CLOUD_DIR = "/apps/原神养成记录"              # 应用专属目录（=创建应用时的应用名称，百度限制只能读写这里）


def baidu_keys():
    """读取已保存的密钥；没有安全存储时兼容旧版密钥文件。"""
    stored = baidu_load_keys()
    if stored:
        return stored
    try:
        keyfile = BAIDU_KEY_FILE if os.path.exists(BAIDU_KEY_FILE) else BAIDU_KEY_FILE_OLD
        lines = [l.strip() for l in open(keyfile, encoding="utf-8") if l.strip()]
        vals = []
        for l in lines:
            v = l
            for kw in ("AppKey", "SecretKey", "Secret", "Key"):
                if v.lower().startswith(kw.lower()) and (len(v) == len(kw) or not v[len(kw)].isalnum()):
                    v = v[len(kw):].lstrip(" :：=").strip().strip('"\'')
                    break
            if v:
                vals.append(v)
        if len(vals) >= 2 and vals[0] and vals[1]:
            try:
                baidu_save_keys(vals[0], vals[1])
            except Exception:
                pass
            return vals[0], vals[1]
    except Exception:
        pass
    return None


def _dpapi(protect, value):
    """Use Windows DPAPI for local-only secret storage."""
    if os.name != "nt":
        if protect:
            return base64.b64encode(value.encode("utf-8")).decode("ascii")
        return base64.b64decode(value).decode("utf-8")
    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    raw = value.encode("utf-8") if protect else base64.b64decode(value)
    src = ctypes.create_string_buffer(raw)
    inp = Blob(len(raw), ctypes.cast(src, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    crypt = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not crypt(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Windows 数据保护失败")
    try:
        result = ctypes.string_at(out.pbData, out.cbData)
        return base64.b64encode(result).decode("ascii") if protect else result.decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def baidu_load_keys():
    try:
        with open(BAIDU_KEY_STORE, encoding="utf-8") as f:
            data = json.load(f)
        return _dpapi(False, data["app_key"]), _dpapi(False, data["secret_key"])
    except Exception:
        return None


def baidu_save_keys(app_key, secret_key):
    if not app_key or not secret_key:
        raise ValueError("AppKey 和 SecretKey 不能为空")
    data = {"app_key": _dpapi(True, app_key), "secret_key": _dpapi(True, secret_key)}
    tmp = BAIDU_KEY_STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, BAIDU_KEY_STORE)


def mask_secret(value):
    if not value:
        return ""
    if len(value) <= 6:
        return "*" * len(value)
    return value[:3] + "*" * max(3, len(value) - 6) + value[-3:]


def baidu_cred():
    try:
        credfile = BAIDU_CRED_FILE if os.path.exists(BAIDU_CRED_FILE) else os.path.join(HERE, "百度凭证.json")
        return json.load(open(credfile, encoding="utf-8"))
    except Exception:
        return None


def baidu_save_cred(d):
    with open(BAIDU_CRED_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def baidu_token():
    """返回可用 access_token；过期自动用 refresh_token 续期。失败返回 (None, 错误)"""
    cred = baidu_cred()
    if not cred:
        return None, "尚未授权"
    if time.time() < cred.get("expires_at", 0) - 60:
        return cred["access_token"], None
    keys = baidu_keys()
    if not keys:
        return None, "缺少 百度同步密钥.txt"
    try:
        url = (f"{BAIDU_OAUTH}/token?grant_type=refresh_token&refresh_token={cred['refresh_token']}"
               f"&client_id={keys[0]}&client_secret={keys[1]}")
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url), timeout=20).read().decode("utf-8"))
        if r.get("access_token"):
            cred.update({"access_token": r["access_token"],
                         "refresh_token": r.get("refresh_token", cred["refresh_token"]),
                         "expires_at": time.time() + r.get("expires_in", 2592000)})
            baidu_save_cred(cred)
            return cred["access_token"], None
        return None, "刷新失败：" + str(r.get("error_description", r.get("error", r)))
    except Exception as e:
        return None, f"刷新请求失败：{e}"


def baidu_api_get(qs, token, retries=2):
    """GET 百度 API；百度的 xpan 接口会间歇性返回 404/超时（实测），自动重试 2 次。
       HTTPError 时把响应体里的 errno/message 提出来，错误信息可读"""
    url = f"{BAIDU_API}{qs}{'&' if '?' in qs else '?'}access_token={token}"
    last = ""
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "genshin-roster/1.0"})
            return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = ""
            try: body = e.read().decode("utf-8", "replace")[:200]
            except Exception: pass
            last = f"HTTP {e.code}：{body}"
            if e.code not in (404, 500, 502, 503): break   # 只有疑似瞬时错误才重试
        except Exception as e:
            last = str(e)
        if attempt < retries:
            time.sleep(1.5)
    raise RuntimeError("百度接口请求失败（已重试）：" + last)


def baidu_app_dirs(token):
    r = baidu_api_get("/xpan/file?method=list&dir=/apps&web=1", token)
    if r.get("errno") != 0:
        raise RuntimeError("列出 /apps 失败 errno=" + str(r.get("errno")))
    return [x["path"] for x in (r.get("list") or []) if x.get("isdir")]


def baidu_backup_name(uid=""):
    uid = re.sub(r"\D", "", str(uid or "")).strip()
    return f"genshin-roster-backup-{uid}.json" if len(uid) == 9 else CLOUD_BACKUP_NAME


def baidu_find_cloud_backup(token, uid=""):
    """定位云端备份文件 → (path, server_mtime) 或 (None, None)。
       直查失败时扫描应用目录；无法完整确认时抛错，避免把查询失败当作无备份。"""
    backup_name = baidu_backup_name(uid)
    direct = BAIDU_CLOUD_DIR + "/" + backup_name
    try:
        paths = json.dumps([direct])
        r = baidu_api_get("/xpan/filemetas?access_token=1&paths=" + urllib.parse.quote(paths) + "&dlink=0", token)
        if r.get("errno") == 0:
            lst = (r.get("info") or [])
            if lst and not lst[0].get("isdir"):
                return lst[0]["path"], lst[0].get("server_mtime")
    except Exception:
        pass

    # A missing file is safe to report only after every visible app directory
    # has been listed successfully. A partial scan must never trigger an upload.
    for d in baidu_app_dirs(token):
        try:
            result = baidu_api_get(
                f"/xpan/file?method=list&dir={urllib.parse.quote(d)}&web=1", token)
        except Exception as e:
            raise RuntimeError(f"无法确认百度云备份是否存在（目录 {d} 查询失败）：{e}") from e
        if result.get("errno") != 0:
            raise RuntimeError(
                f"无法确认百度云备份是否存在（目录 {d} 查询失败 errno={result.get('errno')}）")
        for item in result.get("list") or []:
            if not item.get("isdir") and item.get("server_filename") == backup_name:
                return item["path"], item.get("server_mtime")
    return None, None


def baidu_download(token, path):
    url = f"{BAIDU_API}/xpan/file?method=download&access_token={token}&path={urllib.parse.quote(path)}"
    req = urllib.request.Request(url, headers={"User-Agent": "netdisk;genshin-roster/1.0"})
    return urllib.request.urlopen(req, timeout=60).read()


def baidu_upload(token, content, uid=""):
    """单步上传（官方"单步上传"接口，≤4MB 文件专用，覆盖写）到 /apps/专属目录。返回 server_mtime。
       注意：不能用三步式 precreate/superfile/create（实测会踩 IDC 路由 403/-11015、internal error 等坑）"""
    backup_name = baidu_backup_name(uid)
    target = BAIDU_CLOUD_DIR + "/" + backup_name
    path_q = urllib.parse.quote(target)
    boundary = "----genshinroster" + str(int(time.time() * 1000))
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{backup_name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    url = (f"{BAIDU_API}/xpan/file?method=upload&access_token={token}"
           f"&path={path_q}&ondup=overwrite")                      # ondup=overwrite：冲突覆盖，不产生副本
    last = ""
    for attempt in range(3):                                       # 百度接口间歇性 400/404/5xx，重试 2 次
        try:
            req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"User-Agent": "genshin-roster/1.0",
                                          "Content-Type": "multipart/form-data; boundary=" + boundary})
            r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
            if r.get("errno") not in (0, None):
                raise RuntimeError("上传失败 errno=" + str(r.get("errno")))
            return r.get("mtime") or int(time.time())
        except urllib.error.HTTPError as e:
            detail = ""
            try: detail = e.read().decode("utf-8", "replace")[:150]
            except Exception: pass
            last = f"HTTP {e.code}：{detail}"
        except Exception as e:
            last = str(e)
        if attempt < 2:
            time.sleep(2)
    raise RuntimeError("上传失败（已重试）：" + last)


# ---------------- 抽卡记录同步（读游戏缓存 → 米哈游祈愿 API） ----------------
# 原理：游戏内打开「祈愿历史记录」页面时，本机会留下带 authkey 的请求 URL（存于 webCaches 缓存，
#       约 24 小时有效）；助手从缓存提取 URL → 调官方祈愿接口分页拉取全部记录。authkey 只在本机使用。
GACHA_PATH_FILE = os.path.join(APP_DATA, "gacha-path.json")
GACHA_TYPES = [301, 302, 200, 500, 100]        # 角色活动/武器活动/常驻/集录/新手
GACHA_JOB = {"running": False, "done": False, "error": None, "records": None, "fetched": 0, "log": []}

def gacha_saved_path():
    try:
        with open(GACHA_PATH_FILE, encoding="utf-8") as f:
            path = str(json.load(f).get("path", "")).strip()
        return path if path and os.path.exists(path) else ""
    except Exception:
        return ""


def gacha_candidates():
    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")
    profile = os.environ.get("USERPROFILE", "")
    names = ["原神", "Genshin Impact", "GenshinImpact"]
    out = []
    for root in (os.path.join(local, "Low", "miHoYo"), os.path.join(local, "miHoYo"), os.path.join(roaming, "miHoYo")):
        for name in names:
            out.append(os.path.join(root, name, "webCaches"))
    for drive in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = drive + ":\\"
        out.extend(os.path.join(root, "Program Files", "HoYoPlay", name, "webCaches") for name in names)
        out.extend(os.path.join(root, "Program Files (x86)", "HoYoPlay", name, "webCaches") for name in names)
        for launcher in ("miHoYo Launcher", "HoYoPlay"):
            out.append(os.path.join(root, "Data", launcher, "games"))
        out.extend((
            os.path.join(root, "miHoYo Launcher", "games", "Genshin Impact"),
            os.path.join(root, "HoYoPlay", "games", "Genshin Impact"),
        ))
    if profile:
        out.append(os.path.join(profile, "Documents", "miHoYo", "Genshin Impact"))
    if sys.platform == "win32":
        try:
            import winreg
            uninstall_roots = (
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            )
            for hive, key_path in uninstall_roots:
                try:
                    with winreg.OpenKey(hive, key_path) as key:
                        for i in range(winreg.QueryInfoKey(key)[0]):
                            try:
                                with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                                    values = {}
                                    for value_name in ("DisplayName", "InstallLocation", "DisplayIcon"):
                                        try:
                                            values[value_name] = winreg.QueryValueEx(sub, value_name)[0]
                                        except Exception:
                                            pass
                                    text = " ".join(str(v) for v in values.values()).lower()
                                    if "genshin" in text or "mihoyo" in text or "hoyoplay" in text:
                                        install = str(values.get("InstallLocation", "")).strip().strip('"')
                                        if install:
                                            out.append(install)
                            except Exception:
                                pass
                except Exception:
                    pass
        except Exception:
            pass
    return out


def gacha_resolve_path(path):
    path = os.path.abspath(path) if path else ""
    if os.path.basename(path).lower() == "webcaches" and os.path.isdir(path):
        return path
    ancestor = path
    while os.path.isdir(ancestor):
        if os.path.basename(ancestor).lower() == "webcaches":
            return ancestor
        parent = os.path.dirname(ancestor)
        if parent == ancestor:
            break
        ancestor = parent
    for candidate in (
        os.path.join(path, "webCaches"),
        os.path.join(path, "Genshin Impact", "webCaches"),
        os.path.join(path, "Genshin Impact Game", "webCaches"),
        os.path.join(path, "games", "Genshin Impact", "Genshin Impact Game", "webCaches"),
    ):
        if os.path.isdir(candidate):
            return candidate
    if os.path.isdir(path):
        try:
            for root, dirs, files in os.walk(path):
                dirs[:] = [d for d in dirs if d.lower() not in ("node_modules", ".git", "__pycache__", "cache")]
                rel = os.path.relpath(root, path)
                depth = 0 if rel == "." else len(rel.split(os.sep))
                if depth > 6:
                    dirs[:] = []
                    continue
                if os.path.basename(root).lower() == "webcaches":
                    return root
        except Exception:
            pass
    return ""


def gacha_cache_base():
    saved = gacha_resolve_path(gacha_saved_path())
    if saved:
        return saved
    for candidate in gacha_candidates():
        resolved = gacha_resolve_path(candidate)
        if resolved:
            return resolved
    return ""


def gacha_save_path(path):
    resolved = gacha_resolve_path(path)
    if not resolved:
        raise ValueError("未找到有效的原神 webCaches 目录")
    with open(GACHA_PATH_FILE + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"path": path}, f, ensure_ascii=False)
    os.replace(GACHA_PATH_FILE + ".tmp", GACHA_PATH_FILE)
    return resolved


def gacha_parse_xlsx(raw):
    """读取 XLSX 的所有工作表，返回 [(工作表名, 行数据)]。"""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            shared = []
            ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            try:
                root = ET.fromstring(z.read("xl/sharedStrings.xml"))
                for si in root.findall("m:si", ns):
                    text = "".join(t.text or "" for t in si.iter("{%s}t" % ns["m"]))
                    shared.append(text)
            except Exception:
                pass
            workbook = ET.fromstring(z.read("xl/workbook.xml"))
            rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
            rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
            rel_targets = {rel.attrib.get("Id"): rel.attrib.get("Target", "")
                           for rel in rels}
            sheets = []
            for sheet in workbook.findall("m:sheets/m:sheet", ns):
                target = rel_targets.get(sheet.attrib.get(rel_ns + "id"))
                if not target:
                    continue
                sheet_path = (target.lstrip("/") if target.startswith("/")
                              else posixpath.normpath(posixpath.join("xl", target)))
                sheet_root = ET.fromstring(z.read(sheet_path))
                rows = []
                for row in sheet_root.findall(".//m:sheetData/m:row", ns):
                    values = {}
                    for cell in row.findall("m:c", ns):
                        ref = cell.attrib.get("r", "")
                        col_letters = re.match(r"[A-Z]+", ref)
                        col = 0
                        if col_letters:
                            for ch in col_letters.group(0):
                                col = col * 26 + ord(ch) - 64
                            col -= 1
                        kind = cell.attrib.get("t")
                        value = ""
                        if kind == "inlineStr":
                            value = "".join(t.text or "" for t in cell.findall(".//m:t", ns))
                        else:
                            v = cell.find("m:v", ns)
                            if v is not None:
                                value = v.text or ""
                                if kind == "s":
                                    try:
                                        value = shared[int(value)]
                                    except Exception:
                                        pass
                        values[col] = value
                    if values:
                        rows.append([values.get(i, "") for i in range(max(values.keys()) + 1)])
                sheets.append((sheet.attrib.get("name", ""), rows))
            return sheets
    except Exception as e:
        raise RuntimeError("无法读取 Excel .xlsx 文件：" + str(e))


def gacha_parse_import(raw, filename):
    name = filename.lower()
    if name.endswith(".xlsx"):
        worksheets = gacha_parse_xlsx(raw)
    else:
        text = raw.decode("utf-8-sig", "replace")
        lines = text.splitlines()
        dialect = csv.excel_tab if lines and "\t" in lines[0] else csv.excel
        worksheets = [("", list(csv.reader(lines, dialect=dialect)))]

    def pool_type(value):
        text = str(value or "").strip().lower().replace(" ", "")
        if text in ("301", "302", "200", "500", "100"):
            return int(text)
        if "集录" in text or "溯光" in text:
            return 500
        if "武器" in text and "活动" in text:
            return 302
        if "角色" in text and "活动" in text:
            return 301
        if "常驻" in text or "standard" in text:
            return 200
        if "新手" in text or "beginner" in text:
            return 100
        match = re.search(r"(301|302|500|200|100)", text)
        return int(match.group(1)) if match else None

    records = []
    sheet_errors = []
    for sheet_name, rows in worksheets:
        if not rows:
            continue
        sheet_pool = pool_type(sheet_name)
        header_index, headers = -1, []
        for i, row in enumerate(rows[:20]):
            cleaned = [str(v).strip().replace('"', "") for v in row]
            if any("时间" in v or "time" in v.lower() for v in cleaned) and any(
                "物品" in v or "名称" in v or "name" in v.lower() or "item" in v.lower() for v in cleaned):
                header_index, headers = i, cleaned
                break
        if header_index < 0:
            sheet_errors.append(sheet_name or "CSV")
            continue
        normalized = [h.lower().replace(" ", "") for h in headers]
        def find(*names):
            for i, h in enumerate(normalized):
                if any(n in h for n in names):
                    return i
            return -1
        time_i = find("时间", "time", "date", "日期")
        pool_i = find("卡池", "祈愿类型", "gacha_type", "gachatype", "pool", "banner")
        item_i = find("物品", "名称", "name", "item", "物品名称")
        rank_i = find("星级", "rank", "rarity", "star", "rank_type")
        if time_i < 0 or item_i < 0:
            sheet_errors.append(sheet_name or "CSV")
            continue
        for source_index, row in enumerate(rows[header_index + 1:]):
            available = [i for i in (time_i, pool_i, item_i, rank_i) if i >= 0]
            if available and len(row) <= max(available):
                continue
            time_value = str(row[time_i]).strip()
            pool_value = str(row[pool_i]).strip() if pool_i >= 0 else ""
            item = str(row[item_i]).strip()
            rank_value = str(row[rank_i]).strip() if rank_i >= 0 else ""
            if not item or not time_value:
                continue
            rank_match = re.search(r"[345]", rank_value)
            if rank_match:
                rank = int(rank_match.group(0))
            elif "五星" in rank_value or "5星" in rank_value or "★★★★★" in rank_value:
                rank = 5
            elif "四星" in rank_value or "4星" in rank_value or "★★★★" in rank_value:
                rank = 4
            elif "三星" in rank_value or "3星" in rank_value or "★★★" in rank_value:
                rank = 3
            else:
                rank = 4

            gacha_type = pool_type(pool_value) or sheet_pool or 200
            legacy_seed = f"{time_value}|{pool_value}|{item}|{rank}|{source_index}"
            seed = f"{legacy_seed}|{gacha_type}|{sheet_name}"
            record_id = str(int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12], 16))
            time_epoch = 0
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S",
                        "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M",
                        "%Y-%m-%d", "%Y/%m/%d"):
                try:
                    time_epoch = int(datetime.datetime.strptime(time_value, fmt).timestamp())
                    break
                except Exception:
                    pass
            record = {"uid": "", "gacha_type": gacha_type, "item_id": "",
                      "count": "1", "time": time_value, "name": item,
                      "lang": "zh-cn", "item_type": "", "rank_type": rank,
                      "time_epoch": time_epoch, "source_index": source_index,
                      "id": record_id}
            if pool_i < 0 and sheet_pool:
                record["legacy_id"] = str(int(hashlib.sha256(
                    legacy_seed.encode("utf-8")).hexdigest()[:12], 16))
            records.append(record)
    if not records:
        detail = "；未识别工作表：" + "、".join(sheet_errors) if sheet_errors else ""
        raise RuntimeError("表格中没有可导入的祈愿记录" + detail)
    return records


def gacha_find_url():
    """从游戏 webCaches 里提取最近一次的祈愿历史 URL（含 authkey）→ (url, None) 或 (None, 错误)"""
    base = gacha_cache_base()
    if not os.path.isdir(base):
        return None, "未找到原神 webCaches 缓存目录，请先打开一次祈愿历史记录，或点击“设置游戏/缓存目录”"
    data_files = []
    try:
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d.lower() not in ("node_modules", ".git", "__pycache__")]
            if "data_2" in files:
                data_files.append(os.path.join(root, "data_2"))
    except Exception as e:
        return None, "扫描缓存失败：" + str(e)
    if not data_files:
        return None, "缓存目录里没有 data_2 文件"

    def modified_at(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0

    data_files.sort(key=modified_at, reverse=True)
    denied_files = []
    read_errors = []
    for path in data_files:
        try:
            with open(path, "rb") as cache_file:
                data = cache_file.read().decode("utf-8", "replace")
        except PermissionError:
            denied_files.append(path)
            continue
        except OSError as e:
            read_errors.append((path, str(e)))
            continue

        data = data.replace("\x00", "")
        data = re.sub(r"[\r\n\t]", "", data)
        urls = re.findall(
            r'https://(?:public-operation-hk4e\.mihoyo\.com|hk4e-api\.mihoyo\.com|hk4e-api-os\.hoyoverse\.com)/gacha_info/api/getGachaLog[^\s"\'<>]*',
            data,
        )
        if urls:
            return urls[-1].replace("&", "&"), None

    if denied_files:
        paths = "、".join(denied_files[:3])
        more = f"（另有 {len(denied_files) - 3} 个文件）" if len(denied_files) > 3 else ""
        return None, (
            "Windows 拒绝读取祈愿缓存文件。请先退出原神和 HoYoPlay 后重试；"
            "如果仍失败，请确认当前 Windows 用户对缓存目录有读取权限，"
            "或在“设置游戏/缓存目录”中选择正确的 webCaches 目录。"
            f"无法读取：{paths}{more}"
        )
    if read_errors:
        path, reason = read_errors[0]
        return None, f"读取缓存失败：{path}（{reason}）"
    return None, "缓存里没有抽卡记录 URL——请先在游戏里打开一次「祈愿历史记录」页面，再回来点同步"


def gacha_fetch_all(url, known_ids, progress_cb=None):
    """按 5 种卡池分页拉取全部祈愿记录；增量：某页全部 id 已知则该池提前结束"""
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}{p.path}"
    params = {k: v[0] for k, v in urllib.parse.parse_qs(p.query).items()}
    out = []
    for gtype in GACHA_TYPES:
        end_id = "0"
        while True:
            q = dict(params)
            q.update({"gacha_type": str(gtype), "size": "20", "end_id": end_id})
            u = base + "?" + urllib.parse.urlencode(q)
            req = urllib.request.Request(u, headers={"User-Agent": "genshin-roster/1.0"})
            r = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
            if r.get("retcode") != 0:
                raise RuntimeError(f"祈愿接口 retcode={r.get('retcode')}：请先在游戏里重新打开一次「祈愿历史记录」页面（authkey 约 24 小时过期）")
            lst = (r.get("data") or {}).get("list") or []
            out.extend(lst)
            if progress_cb:
                progress_cb(gtype, len(out))
            if len(lst) < 20:
                break
            if known_ids and all(x.get("id") in known_ids for x in lst):
                break                                    # 本页全是已知记录，增量结束
            end_id = lst[-1]["id"]
            time.sleep(0.15)                             # 礼貌限速
    return out


def gacha_job_start(known_ids):
    if GACHA_JOB["running"]:
        return
    GACHA_JOB.update({"running": True, "done": False, "error": None, "records": None, "fetched": 0, "log": []})
    def work():
        try:
            url, err = gacha_find_url()
            if err:
                raise RuntimeError(err)
            known = set(known_ids or [])
            def cb(pool, total):
                GACHA_JOB["log"] = (GACHA_JOB["log"] + [f"卡池{pool} 已取 {total} 条"])[-5:]
                GACHA_JOB["fetched"] = total
            recs = gacha_fetch_all(url, known, cb)
            GACHA_JOB.update({"done": True, "records": recs, "fetched": len(recs)})
        except Exception as e:
            GACHA_JOB.update({"done": True, "error": str(e)})
        finally:
            GACHA_JOB["running"] = False
    threading.Thread(target=work, daemon=True).start()


# ---------------- HTTP 服务器 ----------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):          # 静默访问日志
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _html_file(self, path):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except Exception:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")   # 禁止缓存，防止用到旧版本页面
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if path in ("/", "/index.html"):
            self._html_file(INDEX_HTML)
        elif path in ("/af-sets-data.js", "/backup-format.js", "/sync-policy.js", "/allocation-search.js"):
            # 数据文件：打包后在 _MEIPASS，源码运行时在脚本目录
            fname = os.path.join(BASE, path.lstrip("/"))
            if not os.path.exists(fname):
                fname = os.path.join(HERE, path.lstrip("/"))
            try:
                with open(fname, "rb") as f:
                    data = f.read()
            except Exception:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif path == "/ping":
            self._json({"helper": True})
        elif path == "/heartbeat":
            global LAST_HEARTBEAT
            with HEARTBEAT_LOCK:
                LAST_HEARTBEAT = time.time()
            self._json({"ok": True})
        elif path == "/uid/sync":
            # UID 展柜同步（Enka，无需登录；多线路抓取 + 6 小时缓存，?refresh=1 强制刷新）
            try:
                uid = qs.get("uid", [""])[0].strip()
                if not re.fullmatch(r"\d{9}", uid):
                    raise RuntimeError("UID 必须是 9 位数字")
                refresh = qs.get("refresh", ["0"])[0] == "1"
                cached = uid_cache_get(uid, refresh)
                if cached:
                    chars, pool = cached["characters"], cached["pool"]
                else:
                    raw = fetch_url_lines(ENKA_UID_URL + uid)
                    chars, pool = parse_enka(raw.decode("utf-8"))
                    uid_cache_put(uid, {"characters": chars, "pool": pool})
                self._json({"ok": True, "characters": chars, "pool": pool})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif path == "/baidu/status":
            keys = baidu_keys()
            cred = baidu_cred()
            self._json({"hasKey": bool(keys),
                        "appKey": mask_secret(keys[0]) if keys else "",
                        "secretKey": mask_secret(keys[1]) if keys else "",
                        "authorized": bool(cred and cred.get("access_token")),
                        "expires_at": (cred or {}).get("expires_at")})
        elif path == "/gacha/config":
            self._json({"ok": True, "path": gacha_saved_path(), "detected": gacha_cache_base()})
        elif path == "/baidu/authorize-url":
            keys = baidu_keys()
            if not keys:
                self._json({"ok": False, "error": "缺少 百度同步密钥.txt"}); return
            qs2 = urllib.parse.urlencode({"response_type": "code", "client_id": keys[0],
                "redirect_uri": BAIDU_REDIRECT, "scope": "basic,netdisk", "display": "page"})
            self._json({"ok": True, "url": BAIDU_OAUTH + "/authorize?" + qs2})
        elif path == "/baidu/callback":
            code = qs.get("code", [""])[0]
            keys = baidu_keys()
            try:
                if not code: raise RuntimeError("缺少授权码")
                ex_url = (f"{BAIDU_OAUTH}/token?grant_type=authorization_code&code={code}"
                          f"&client_id={keys[0]}&client_secret={keys[1]}&redirect_uri={BAIDU_REDIRECT}")
                r = json.loads(urllib.request.urlopen(urllib.request.Request(ex_url), timeout=20).read().decode("utf-8"))
                if not r.get("access_token"):
                    raise RuntimeError(str(r.get("error_description", r.get("error", "换token失败"))))
                baidu_save_cred({"access_token": r["access_token"], "refresh_token": r.get("refresh_token", ""),
                                 "expires_at": time.time() + r.get("expires_in", 2592000)})
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write("<meta charset='utf-8'><body style='text-align:center;margin-top:80px;'><h2>✅ 百度网盘授权成功</h2><p>请回到本页面刷新状态，然后关闭此窗口。</p></body>".encode("utf-8"))
            except Exception as e:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(("<meta charset='utf-8'><body style='text-align:center;margin-top:80px;'><h2>❌ 授权失败</h2><p>" + str(e).replace("<", "&lt;") + "</p><p>请关闭此窗口重试。</p></body>").encode("utf-8"))
        elif path == "/baidu/cloud-info":
            try:
                token, err = baidu_token()
                if err: raise RuntimeError(err)
                uid = qs.get("uid", [""])[0].strip()
                p, m = baidu_find_cloud_backup(token, uid)
                self._json({"ok": True, "exists": bool(p), "mtime": m})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif path == "/baidu/pull":
            try:
                token, err = baidu_token()
                if err: raise RuntimeError(err)
                uid = qs.get("uid", [""])[0].strip()
                p, m = baidu_find_cloud_backup(token, uid)
                if not p: raise RuntimeError("云端还没有备份文件")
                content = baidu_download(token, p).decode("utf-8")
                self._json({"ok": True, "content": content, "mtime": m})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif path == "/gacha/progress":
            self._json({"ok": True, "running": GACHA_JOB["running"], "done": GACHA_JOB["done"],
                        "fetched": GACHA_JOB["fetched"], "log": GACHA_JOB["log"][-3:],
                        "error": GACHA_JOB["error"],
                        "records": (GACHA_JOB["records"] if GACHA_JOB["done"] and not GACHA_JOB["error"] else None)})
        else:
            self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/gacha/sync":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            gacha_job_start([str(x) for x in (body.get("known_ids") or [])])
            self._json({"ok": True, "started": True})
        elif parsed.path == "/gacha/import":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                raw = base64.b64decode(str(body.get("data", "")), validate=True)
                records = gacha_parse_import(raw, str(body.get("filename", "")).strip())
                self._json({"ok": True, "records": records})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif parsed.path == "/baidu/keys":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                baidu_save_keys(str(body.get("appKey", "")).strip(), str(body.get("secretKey", "")).strip())
                self._json({"ok": True})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif parsed.path == "/gacha/path":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                resolved = gacha_save_path(str(body.get("path", "")).strip())
                self._json({"ok": True, "path": resolved})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif parsed.path == "/baidu/exchange":
            keys = baidu_keys()
            try:
                if not keys: raise RuntimeError("缺少 百度同步密钥.txt")
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                code = str(body.get("code", "")).strip()
                if not code: raise RuntimeError("缺少授权码")
                ex_url = (f"{BAIDU_OAUTH}/token?grant_type=authorization_code&code={code}"
                          f"&client_id={keys[0]}&client_secret={keys[1]}&redirect_uri={BAIDU_REDIRECT}")
                r = json.loads(urllib.request.urlopen(urllib.request.Request(ex_url), timeout=20).read().decode("utf-8"))
                if not r.get("access_token"):
                    raise RuntimeError(str(r.get("error_description", r.get("error", "换token失败"))))
                baidu_save_cred({"access_token": r["access_token"], "refresh_token": r.get("refresh_token", ""),
                                 "expires_at": time.time() + r.get("expires_in", 2592000)})
                self._json({"ok": True})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif parsed.path == "/baidu/push":
            try:
                token, err = baidu_token()
                if err: raise RuntimeError(err)
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                content = str(body.get("content", "")).encode("utf-8")
                if not content: raise RuntimeError("内容为空")
                uid = str(body.get("uid", "")).strip()
                mtime = baidu_upload(token, content, uid)
                self._json({"ok": True, "mtime": mtime})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        elif parsed.path == "/shutdown":
            self._json({"ok": True, "message": "助手即将退出"})
            threading.Thread(target=SERVER.shutdown, daemon=True).start()
        else:
            self.send_error(404)


class HelperServer(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, request, client_address):
        pass                            # 客户端断开等异常静默（stderr 写满管道会阻塞整个服务）


SERVER = None


def heartbeat_watchdog():
    while True:
        time.sleep(5)
        with HEARTBEAT_LOCK:
            stale = time.time() - LAST_HEARTBEAT
        if stale > HEARTBEAT_TIMEOUT and SERVER is not None:
            threading.Thread(target=SERVER.shutdown, daemon=True).start()
            return

def open_app_window():
    """用 Edge/Chrome 的应用模式打开（无地址栏，看起来像独立软件）"""
    url = f"http://127.0.0.1:{PORT}"
    for path in [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]:
        if os.path.exists(path):
            subprocess.Popen([path, f"--app={url}", f"--window-size=1280,900"])
            return
    webbrowser.open(url)                     # 兜底：默认浏览器

def main():
    global SERVER
    import socket
    probe = socket.socket()
    port_busy = probe.connect_ex(("127.0.0.1", PORT)) == 0
    probe.close()
    open_app_window()                        # 先开窗口（含已运行的情况）
    if port_busy:
        print("助手已在运行，仅重新打开窗口")
        return
    SERVER = HelperServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=heartbeat_watchdog, daemon=True).start()
    SERVER.serve_forever()


if __name__ == "__main__":
    main()
