#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
法答网精选答问 —— 数据清洗、主体名称脱敏、YAML Front Matter 生成
==================================================================
处理对象：法答网/ 目录下 41 篇抓取的 Markdown 文件

脱敏范围（仅针对「具体主体」，不脱敏法规名称与泛指表述）：
  1. 人名：咨询人、答疑专家、点评专家、案例当事人 —— 保留姓氏，名以「某/某某」替代
  2. 法院机构：咨询人/答疑专家所在法院及庭室 —— 保留层级通名，专名以「某」替代
  3. 高校/学会/研究会：点评专家所在学术机构 —— 统一替换为「某大学/某学院/某学会/某研究会」
  4. 案例当事人机构：政府机关等 —— 以「某」替代专名

不脱敏：法律法规/司法解释标题、泛指「人民法院」等制度表述、已含「某」的匿名名称、
        「最高人民法院」「人民法院报」「法答网」等作为权威来源或平台名称。

运行前自动备份原始文件到「法答网_原始备份/」。
"""

import os
import re
import glob
import shutil

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(BASE_DIR, "法答网")
BACKUP_DIR = os.path.join(BASE_DIR, "法答网_原始备份")
INDEX_NAME = "索引.md"

# 高校/学院/学会/研究会（点评专家所在学术机构），固定清单
INSTITUTIONS = {
    "中国政法大学": "某大学",
    "清华大学": "某大学",
    "中央财经大学": "某大学",
    "中国人民大学": "某大学",
    "北京师范大学": "某大学",
    "武汉大学": "某大学",
    "北京航空航天大学": "某大学",
    "中国劳动关系学院": "某学院",
    "中国法学会": "某学会",
    "中国劳动学会": "某学会",
    "北京市破产法学会": "某学会",
    "中国行为法学会": "某学会",
    "中国法学会环境资源法学研究会": "某研究会",
    "中国法学会民事诉讼法学研究会": "某研究会",
    "中国法学会案例法学研究会": "某研究会",
}

# 案例中出现的真实当事人名称（人工核查补充）
CASE_PARTY_NAMES = {
    "孙立兴": "孙某某",
}
CASE_PARTY_ORGS = {
    "天津新技术产业园区劳动人事局": "某劳动人事局",
    "潍坊市奎文区政府": "某区政府",
    "安徽省枞阳县人力资源和社会保障局": "某人力资源和社会保障局",
}


def anonymize_name(name):
    """人名脱敏：保留姓氏，名以「某」替代。2字→X某，≥3字→X某某。"""
    if not name:
        return name
    if len(name) == 1:
        return name
    if len(name) == 2:
        return name[0] + "某"
    return name[0] + "某某"


def anonymize_court(court):
    """法院名脱敏：保留层级/性质通名。"""
    if court == "最高人民法院":
        return "某人民法院"
    if court.endswith("海事法院"):
        return "某海事法院"
    if court.endswith("知识产权法院"):
        return "某知识产权法院"
    if court.endswith("铁路运输中级法院"):
        return "某铁路运输中级法院"
    if court.endswith("高级人民法院"):
        return "某高级人民法院"
    if court.endswith("中级人民法院"):
        return "某中级人民法院"
    if court.endswith("人民法院"):
        return "某基层人民法院"
    return "某法院"


def anonymize_div(div):
    """法院内设庭室/部门脱敏。"""
    div = div.strip()
    if not div:
        return ""
    if "办公室" in div or div.endswith("办"):
        return "某办"
    if "庭" in div or "法庭" in div:
        return "某庭"
    if "室" in div:
        return "某室"
    if "局" in div:
        return "某局"
    if "部" in div:
        return "某部"
    if "处" in div:
        return "某处"
    if "委" in div:
        return "某委"
    return "某部门"


def anonymize_court_org(org):
    """法院+庭室 整体脱敏。"""
    m = re.match(r"^(.*?法院)(.*)$", org)
    if m:
        return anonymize_court(m.group(1)) + anonymize_div(m.group(2))
    return anonymize_court(org)


def extract_names_and_courts(text):
    """从咨询人/答疑专家/点评专家行提取人名与法院机构。"""
    names = set()
    courts = set()
    for line in text.split("\n"):
        if not any(k in line for k in ("咨询人：", "答疑专家：", "点评专家：")):
            continue
        label = re.search(r"(咨询人|答疑专家|点评专家)：", line)
        if not label:
            continue
        rest = line[label.end():]
        rest = rest.replace("**", " ").strip()
        rest = re.sub(r"[　 ]+", " ", rest).strip()
        nm = re.search(r"([一-龥]{2,4})$", rest)
        if nm:
            names.add(nm.group(1))
            affil = rest[:nm.start()].strip()
        else:
            affil = rest
        if "法院" in affil:
            courts.add(affil)
    return names, courts


def build_replacements(files):
    """汇总全部待替换映射（人名/法院/学术机构/案例当事人）。"""
    all_names = set(CASE_PARTY_NAMES.keys())
    all_courts = set()
    for f in files:
        txt = open(f, encoding="utf-8").read()
        names, courts = extract_names_and_courts(txt)
        all_names |= names
        all_courts |= courts

    repl = {}
    for n in all_names:
        repl[n] = anonymize_name(n)
    for c in all_courts:
        repl[c] = anonymize_court_org(c)
    for k, v in INSTITUTIONS.items():
        repl[k] = v
    for k, v in CASE_PARTY_ORGS.items():
        repl[k] = v
    return repl


def apply_replacements(text, repl):
    """按长度从长到短应用替换，避免子串误替换。"""
    for key in sorted(repl, key=len, reverse=True):
        text = text.replace(key, repl[key])
    return text


def parse_md(text):
    """解析现有 Markdown，返回 (标题, 日期, 版面, 原文链接, 正文)。"""
    title = ""
    for ln in text.split("\n"):
        if ln.startswith("# "):
            title = ln[2:].strip()
            break
    date = banmian = url = ""
    m = re.search(r"发布日期：(\S+)", text)
    if m:
        date = m.group(1)
    m = re.search(r"版面：(\S+)", text)
    if m:
        banmian = m.group(1)
    m = re.search(r"原文链接：<(\S+)>", text)
    if m:
        url = m.group(1)
    body = text.split("\n---\n", 1)[1].strip() if "\n---\n" in text else text
    return title, date, banmian, url, body


def build_front_matter(title, date, banmian, url):
    """生成 YAML Front Matter。"""
    batch = ""
    m = re.search(r"（(第.+?批)）", title)
    if m:
        batch = m.group(1)
    topic = title.split("——", 1)[1] if "——" in title else ""

    def y(s):
        return s.replace("\\", "\\\\").replace('"', '\\"')

    lines = ["---"]
    lines.append('title: "%s"' % y(title))
    lines.append('batch: "%s"' % y(batch))
    lines.append('topic: "%s"' % y(topic))
    lines.append('publish_date: "%s"' % y(date))
    lines.append('source: "人民法院报"')
    lines.append('source_url: "%s"' % y(url))
    lines.append('page: "%s"' % y(banmian))
    lines.append("desensitized: true")
    lines.append("---")
    return "\n".join(lines)


def main():
    data_files = [f for f in sorted(glob.glob(os.path.join(DATA_DIR, "*.md")))
                  if os.path.basename(f) != INDEX_NAME]
    if not data_files:
        print("未找到数据文件。")
        return

    # 1. 备份原始文件
    if os.path.exists(BACKUP_DIR):
        shutil.rmtree(BACKUP_DIR)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for f in data_files:
        shutil.copy2(f, os.path.join(BACKUP_DIR, os.path.basename(f)))
    print("已备份原始文件到：%s（共 %d 篇）" % (BACKUP_DIR, len(data_files)))

    # 2. 构建替换映射
    repl = build_replacements(data_files)
    print("待脱敏条目：人名 %d、法院/庭室 %d、学术机构 %d、案例机构 %d（合计 %d）"
          % (len([k for k in repl if len(k) <= 4 and k not in INSTITUTIONS and k not in CASE_PARTY_ORGS]),
             len([k for k in repl if "法院" in k]),
             len(INSTITUTIONS), len(CASE_PARTY_ORGS), len(repl)))

    # 3. 逐文件处理
    ok = 0
    for f in data_files:
        txt = open(f, encoding="utf-8").read()
        title, date, banmian, url, body = parse_md(txt)
        body = apply_replacements(body, repl)
        front = build_front_matter(title, date, banmian, url)
        new = front + "\n\n# " + title + "\n\n" + body + "\n"
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(new)
        ok += 1
    print("已处理 %d 篇文件（写入 YAML Front Matter 并完成脱敏）。" % ok)


if __name__ == "__main__":
    main()
