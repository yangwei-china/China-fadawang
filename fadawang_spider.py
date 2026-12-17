#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
法答网精选答问 —— 增量抓取脚本（人民法院报版）
================================================
来源：人民法院报官网（rmfyb.com）站内搜索
功能：
  1. 抓取搜索页「法答网精选答问」全部结果（含第十八批、第二十七批等全部批次）
  2. 抓取每条结果对应的详情页正文
  3. 与本地历史记录比对，只抓取新增内容（增量、去重）
  4. 正文保存为 Markdown 文件（文件名以发布日期 YYYY-MM-DD 开头）

纯 Python 标准库实现，无需安装任何第三方依赖。
"""

import os
import re
import sys
import json
import time
import html
import urllib.request
import urllib.parse

# ------------------------- 配置 -------------------------
SEARCH_KEYWORD = "法答网精选答问"
BASE_URL = "https://www.rmfyb.com"
SEARCH_URL = BASE_URL + "/search.html?" + urllib.parse.urlencode({
    "wd": SEARCH_KEYWORD,
    "search_range": 1,   # 1=标题
    "order": 2,          # 2=时间倒序
    "begin_time": "",
    "end_time": "",
})
SOURCE_NAME = "人民法院报"

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
              "AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/120.0 Safari/537.36")

REQUEST_DELAY = 0.3    # 每次请求间隔（秒），避免给服务器造成压力
REQUEST_TIMEOUT = 30   # 单次请求超时（秒）
MAX_PAGES = 100        # 最多翻页数（安全上限）

# 目录：脚本在「脚本」文件夹内，数据在上级目录的「法答网」文件夹内
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(BASE_DIR, "法答网")
MANIFEST_PATH = os.path.join(SCRIPT_DIR, "抓取记录.json")
INDEX_PATH = os.path.join(DATA_DIR, "索引.md")


# ------------------------- 网络与解析工具 -------------------------
def fetch(url, retries=3):
    """GET 请求并返回 UTF-8 文本；失败自动重试。"""
    last_err = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "zh-CN,zh;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            last_err = e
            if i < retries - 1:
                time.sleep(1 + i)
    raise RuntimeError("请求失败 %s：%s" % (url, last_err))


def strip_tags(s):
    """去掉 HTML 标签并反转义实体。"""
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def clean_text(s):
    """去掉标签、压缩空白，用于摘要等纯文本。"""
    return re.sub(r"\s+", " ", strip_tags(s)).strip()


def clean_title(s):
    """标题：去标签、去全部空白，合并为一行。"""
    return re.sub(r"\s+", "", strip_tags(s))


def _boldify(m):
    """把 <b>/<strong> 块内每一行文字分别加粗（避免跨段落加粗失效）。"""
    out = []
    for ln in m.group(1).split("\n"):
        ln = ln.strip(" \t")
        out.append("**%s**" % ln if ln else "")
    return "\n".join(out)


def html_to_markdown(fragment):
    """把详情页正文的 HTML 片段转成 Markdown，尽量忠实原文。"""
    s = fragment
    s = re.sub(r"<img[^>]*>", "", s)          # 去掉报纸扫描图
    s = re.sub(r"<br\s*/?>", "\n", s)         # <br> 换行（<br><br> 即成空行）
    s = re.sub(r"<b[^>]*>(.*?)</b>", _boldify, s, flags=re.S)
    s = re.sub(r"<strong[^>]*>(.*?)</strong>", _boldify, s, flags=re.S)
    s = re.sub(r"<[^>]+>", "", s)             # 去掉其余标签（font/div/p 等）
    s = html.unescape(s)

    lines = [ln.strip(" \t") for ln in s.split("\n")]
    out = []
    blank = 0
    for ln in lines:
        if ln.strip() == "":
            if blank == 0:
                out.append("")
            blank += 1
        else:
            blank = 0
            out.append(ln)
    while out and out[0] == "":
        out.pop(0)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out)


def sanitize_filename(name):
    """把标题转成安全的文件名。"""
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    name = name.strip().rstrip(".")
    return name or "未命名"


def article_id_from_url(url):
    """从详情页 URL 提取唯一编号，用于去重。"""
    m = re.search(r"(article_\d+_\d+_\d+)", url)
    return m.group(1) if m else url


def parse_cn_date(s):
    """把「2025年05月01日星期四」转成「2025-05-01」。"""
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", s)
    if m:
        return "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
    return ""


def parse_search_page(page_html):
    """解析搜索页，返回结果列表。"""
    results = []
    for m in re.finditer(r'<a href="(/content/[^"]+)"[^>]*>(.*?)</a>', page_html, re.S):
        url_path = m.group(1)
        block = m.group(2)

        tm = re.search(r"item_title'>(.*?)</div>", block, re.S)
        title = clean_title(tm.group(1)) if tm else ""

        sm = re.search(r"item_content'>(.*?)</div>", block, re.S)
        summary = clean_text(sm.group(1)) if sm else ""

        pm = re.search(r"page_num'>(.*?)</span>", block, re.S)
        page_num = pm.group(1).strip() if pm else ""
        date = page_num[:10] if len(page_num) >= 10 else page_num
        banmian = page_num[11:].strip() if len(page_num) > 11 else ""

        results.append({
            "id": article_id_from_url(BASE_URL + url_path),
            "url": BASE_URL + url_path,
            "title": title,
            "date": date,
            "banmian": banmian,
            "summary": summary,
        })
    return results


def detect_total_pages(page_html):
    """从第一页推断总页数。"""
    m = re.search(r'total_page_num = "(\d+)"', page_html)
    if m:
        return int(m.group(1))
    return None


def parse_detail(page_html):
    """解析详情页，返回 (完整标题, 日期, 版面, 正文markdown)。"""
    title = ""
    tm = re.search(r'<p class="title">(.*?)</p>', page_html, re.S)
    if tm:
        title = clean_title(tm.group(1))

    subtitle = ""
    sm = re.search(r'<p class="introduce">(.*?)</p>', page_html, re.S)
    if sm:
        subtitle = clean_title(sm.group(1))
    full_title = title + subtitle if (title and subtitle) else (title or subtitle)

    date_str = ""
    dm = re.search(r'operate_data">(.*?)</div>', page_html, re.S)
    if dm:
        date_str = parse_cn_date(dm.group(1))

    body = ""
    bm = re.search(r'<div class="conten_text_box">(.*?)<!--文章结束-->', page_html, re.S)
    if not bm:
        bm = re.search(r'<div class="conten_text_box">(.*?)</div>', page_html, re.S)
    if bm:
        body = html_to_markdown(bm.group(1))

    return full_title, date_str, body


# ------------------------- 记录读写 -------------------------
def load_manifest():
    if os.path.exists(MANIFEST_PATH):
        try:
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("fetched", {})
        except Exception:
            return {}
    return {}


def save_manifest(fetched):
    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump({"fetched": fetched}, f, ensure_ascii=False, indent=2)


def build_markdown(title, date, banmian, url, body):
    lines = ["# %s" % title, ""]
    meta = ["来源：%s" % SOURCE_NAME]
    if date:
        meta.append("发布日期：%s" % date)
    if banmian:
        meta.append("版面：%s" % banmian)
    lines.append("> " + "　|　".join(meta))
    lines.append("")
    lines.append("原文链接：<%s>" % url)
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(body)
    lines.append("")
    return "\n".join(lines)


def write_index(fetched):
    """根据抓取记录生成/更新 索引.md（只列磁盘上实际存在的文件）。"""
    items = []
    for it in fetched.values():
        fp = os.path.join(DATA_DIR, it.get("filename", ""))
        if it.get("filename") and os.path.exists(fp):
            items.append(it)
    items.sort(key=lambda x: x.get("date", ""), reverse=True)

    lines = ["# 法答网精选答问 · 索引", ""]
    lines.append("共 %d 篇　|　来源：人民法院报　|　最后更新：%s"
                 % (len(items), time.strftime("%Y-%m-%d %H:%M:%S")))
    lines.append("")
    lines.append("| 发布日期 | 标题 | 文件 |")
    lines.append("| --- | --- | --- |")
    for it in items:
        title = it.get("title", "")
        fname = it.get("filename", "")
        lines.append("| %s | [%s](<%s>) | %s |" % (it.get("date", ""), title, fname, fname))
    lines.append("")
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ------------------------- 主流程 -------------------------
def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    fetched = load_manifest()

    print("=" * 52)
    print("法答网精选答问 · 增量抓取（人民法院报）")
    print("=" * 52)

    # 1. 抓取搜索页（全部分页）
    print("[1/3] 抓取搜索页结果列表 ...")
    try:
        first_html = fetch(SEARCH_URL)
    except Exception as e:
        print("搜索页请求失败：%s" % e)
        sys.exit(1)

    total_pages = detect_total_pages(first_html) or MAX_PAGES
    total_pages = min(total_pages, MAX_PAGES)
    all_items = parse_search_page(first_html)
    for p in range(2, total_pages + 1):
        time.sleep(REQUEST_DELAY)
        try:
            ph = fetch(SEARCH_URL + "&p=%d" % p)
        except Exception as e:
            print("  第 %d 页请求失败，跳过：%s" % (p, e))
            continue
        items = parse_search_page(ph)
        if not items:
            break
        all_items.extend(items)
    print("  搜索到 %d 条结果（共 %d 页）" % (len(all_items), total_pages))

    # 2. 计算增量
    new_items = [it for it in all_items if it["id"] not in fetched]
    print("[2/3] 历史已抓取 %d 条，本次新增 %d 条" % (len(fetched), len(new_items)))
    if not new_items:
        print("  无新增内容，无需抓取。")
        write_index(fetched)
        print("完成。")
        return

    # 3. 逐条抓取详情并保存
    print("[3/3] 抓取新增正文并保存为 Markdown ...")
    ok = 0
    fail = 0
    for i, item in enumerate(new_items, 1):
        time.sleep(REQUEST_DELAY)
        print("  [%d/%d] %s" % (i, len(new_items), item["title"] or item["url"]))
        try:
            dh = fetch(item["url"])
            title, date_str, body = parse_detail(dh)
            if not title:
                title = item["title"]
            if not body:
                raise RuntimeError("正文为空")
            date = item["date"] or date_str
            date_part = date[:10]
            name = sanitize_filename(title)
            filename = (date_part + " " + name if date_part else name) + ".md"
            filepath = os.path.join(DATA_DIR, filename)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(build_markdown(title, date, item["banmian"], item["url"], body))
            fetched[item["id"]] = {
                "id": item["id"],
                "title": title,
                "date": date,
                "banmian": item["banmian"],
                "url": item["url"],
                "filename": filename,
                "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            ok += 1
        except Exception as e:
            fail += 1
            print("    失败：%s" % e)

    save_manifest(fetched)
    write_index(fetched)

    print("-" * 52)
    print("本次新增成功 %d 条，失败 %d 条；历史累计 %d 条" % (ok, fail, len(fetched)))
    print("抓取目录：%s" % DATA_DIR)
    if fail:
        print("提示：失败的条目本次未计入记录，下次运行会自动重试。")
    print("完成。")


if __name__ == "__main__":
    main()
