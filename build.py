"""一键生成：从汉化版 ROM 提取全部文本，写出纯文本版（output/）和网站（docs/）。

用法：python3 build.py [ROM 路径]（默认取 rom/ 目录下的 .gba）
"""
import csv
import glob
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # 用 python3 -I 运行时也能导入同目录模块
from fe7text import (CHAPTERS, CHAR_TABLE, CLASS_TABLE, ITEM_TABLE, JINTIAN_NAMES, JINTIAN_TYPOS, ROUTES, TEXT_COUNT, Rom,
                     build_pages, chapter_enemies, face_names, fmt, item_data, load_tbl, script, table, text, unit_data, write_txt)
from fe7site import export_art, renamer, write_site


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    rom = Rom(sys.argv[1] if len(sys.argv) > 1 else glob.glob(os.path.join(here, 'rom', '*.gba'))[0])
    tbl = load_tbl(os.path.join(here, 'fe7_cn.tbl'))
    out, site = os.path.join(here, 'output'), os.path.join(here, 'docs')
    os.makedirs(os.path.join(out, '章节'), exist_ok=True)
    faces = face_names(rom, tbl)

    with open(os.path.join(out, '全文本.txt'), 'w', encoding='utf-8') as f:
        for i in range(TEXT_COUNT):
            body = script(rom, tbl, i, faces)
            if body:
                f.write('#%04X\n%s\n\n' % (i, fmt(body)))

    glossary = [['类别', '编号', '名称', '说明']]
    for kind, base, size, off in (('人物', CHAR_TABLE, 0x34, 4), ('职业', CLASS_TABLE, 0x54, 4), ('道具', ITEM_TABLE, 0x24, 6)):
        for k, name_id, a in table(rom, tbl, base, size, off):
            glossary.append([kind, '%02X' % k, text(rom, tbl, name_id), text(rom, tbl, rom.u16(a + 2)).replace('\n', ' ')])
    with open(os.path.join(out, '名词表.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f).writerows(glossary)

    pages = build_pages(rom, tbl, faces)
    for p in pages:
        if 'subpages' in p:  # 支援对话：每个角色一个文件
            os.makedirs(os.path.join(out, p['name']), exist_ok=True)
            for sp in p['subpages']:
                write_txt(sp, os.path.join(out, p['name'], sp['name'] + '.txt'))
            continue
        sub = '章节' if p['name'][:2].isdigit() else ''
        write_txt(p, os.path.join(out, sub, p['name'] + '.txt'))

    fixes = {}  # 堇天纠错（jintian.py 生成）：{文本ID: [(原文锚点, 修正行, (cv号, 条目号), 说话人)]}
    jt_path = os.path.join(here, 'jintian.json')
    for r in (json.load(open(jt_path, encoding='utf-8')) if os.path.exists(jt_path) else []):
        fix = [(sp, renamer({**JINTIAN_TYPOS, '玛克': '{军师名}'})(t)) for sp, t in r['fix']]
        for i in r.get('ids', []):
            fixes.setdefault(int(i, 16), []).append((r['anchor'], fix, (r['cv'], r['no']), r.get('speaker')))

    units, items = unit_data(rom, tbl), item_data(rom, tbl)
    music = json.load(open(os.path.join(here, 'music.json'), encoding='utf-8'))  # 曲目表，音频在 music/
    recruit = json.load(open(os.path.join(here, 'recruit.json'), encoding='utf-8'))  # 入手方式，译自 Serenes Forest
    chara = json.load(open(os.path.join(here, 'chara.json'), encoding='utf-8'))['chars']  # 角色主页：官网简介、FEH 形象，图片在 chara/
    for c in chara:  # chara/art/ 里有官方立绘的用立绘，没有的用 FEH 形象
        c['sf'] = os.path.exists(os.path.join(here, 'chara', 'art', c['slug'] + '.jpg'))
    enemies = [[(ROUTES.get(k), chapter_enemies(rom, tbl, k)) for k in ks] for ks, _ in CHAPTERS]
    shutil.rmtree(site, ignore_errors=True)  # docs/ 全部由脚本生成，先清空，免得留下改名前的旧页面
    os.makedirs(site)
    shutil.copytree(os.path.join(here, 'music'), os.path.join(site, 'music'))
    shutil.copytree(os.path.join(here, 'chara'), os.path.join(site, 'img', 'chara'))
    art = export_art(rom, tbl, faces, pages, units[0], items, site, people=[c['name'] for c in chara])
    write_site(pages, glossary, units, items, music, recruit, enemies, site, art=art, chara=chara)  # GitHub Pages：main 分支 /docs
    write_site(pages, glossary, units, items, music, recruit, enemies, site, jt={'fixes': fixes, 'names': JINTIAN_NAMES}, art=art, chara=chara)

    # 自检：几处人工核对过的原文和数据
    assert '纵横捭阖' in text(rom, tbl, 0x6CD).replace('\n', '')
    assert '克扣我军饷' in text(rom, tbl, 0x7F).replace('\n', '')
    ch = lambda n: open(glob.glob(os.path.join(out, '章节', f'{n:02d}_*.txt'))[0], encoding='utf-8').read()
    assert '琳：刚才的那些家伙们也叫我『琳迪斯』！\n肯特：！难道说……' in ch(1)  # 跨文本沿用头像
    assert '多尔克斯被干掉了' not in ch(3) and '多尔克斯被干掉了' in ch(4)
    assert pages[0]['bgs'][0x834] == 'cg/00' and pages[2]['bgs'][0x8BE] == 'cg/02'  # 帐篷里的琳、拔剑的琳
    chars, _, classes = units
    lyn = next(c for c in chars if c['name'] == '琳')
    assert list(lyn['growth'].values())[:7] == [70, 40, 60, 60, 55, 20, 30] and lyn['base']['速度'] == 9
    assert next(c for c in chars if c['name'] == '雷万')['lv'] == 5
    assert [classes[8]['cap'][s] for s in ('力量', '技术', '速度')] == [24, 29, 30]  # 利刃领主
    item = {i['name']: i for i in items}
    assert item['铁剑']['price'] == 460 and item['银剑']['might'] == 13 and item['突刺剑']['rank'] == '艾利乌德专用'
    assert item['幽兰戴尔']['bonus'] == '力量+5' and item['铁弓']['effective'][0] == '飞行' and item['治愈之杖']['range'] == '1～魔力/2'
    caelin = enemies[19][0][1]  # 艾15章・赫16章：四种模式开场敌军人数、头目、艾篇普通第3～4回合的山贼增援
    assert [len(g) for g in caelin['main']] == [19, 21, 18, 24] and caelin['main'][0][0]['name'] == '巴乌卡'
    assert (3, 4, (0,)) in [r[:3] for r in caelin['reinf']]
    assert {c['name'] for c in chara} <= set(art['portrait'])  # chara.json 的名字都对得上游戏里的人物
    hector = open(os.path.join(site, 'chara', 'hector.html'), encoding='utf-8').read()
    assert '现任侯爵尤瑟的弟弟' in hector and 'img/chara/art/hector.jpg' in hector and hector.count('img/chara/feh/') == 9 and 'support/sup' in hector  # 官网介绍、立绘、FEH 形象、支援
    assert sum(c['sf'] for c in chara) == 52
    florina = open(os.path.join(site, 'chara', 'florina.html'), encoding='utf-8').read()  # 双人英雄在搭档的主页上也要有
    assert 'lin_ninja-friend_duo' in florina and 'hilda_skyward_wings' in florina
    assert len(art['map']) == 48 and art['map'][0][1:] == (240, 160) and art['map'][37][1:] == (480, 448)  # 关卡地图：序章 15×10 格、艾26章 30×28 格
    c31 = open(os.path.join(site, 'story', 'c31.html'), encoding='utf-8').read()  # 剧情页在正文后放收起的「本章地图」，分路线的两张都有
    assert c31.index('<details class="chmap">') > c31.rindex('class="av"') and 'img/map/31.png' in c31 and 'img/map/32.png' in c31
    assert 'img/map/47.png' in open(os.path.join(site, 'data', 'enemies.html'), encoding='utf-8').read()
    mpage = open(os.path.join(site, 'other', 'music.html'), encoding='utf-8').read()  # 播放器浮在顶部时 ⋮ 菜单往上展开，「下载」会出屏幕：原生菜单去掉下载，播放器栏另放链接
    assert 'controlslist="nodownload"' in mpage and 'id="dl"' in mpage and mpage.index('class="player"') < mpage.index('class="tracks"')
    print('完成：', out, site)


if __name__ == '__main__':
    main()
