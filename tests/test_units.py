"""Length and sentence measures that work for Chinese and Japanese as well as spaced scripts."""

import unittest

from klaryon import filter_document
from klaryon.quality import _SENTENCE_END, _WORDS
from klaryon.sentences import sentence_ranges
from klaryon.units import units, word_count

SPACED = [
    "The harbour committee met on Tuesday, and residents asked for an earlier crossing.",
    "Liman komitesi salı günü toplandı; sakinler daha erken bir sefer istedi.",
    "Der Ausschuss tagte am Dienstag, und die Anwohner baten um eine frühere Fähre.",
    "Комитет собрался во вторник, и жители попросили о более раннем рейсе.",
    "don’t  stop\u00a0now\t—  okay?",
]

ARTICLE_ZH = [
    "中国天气网讯 今天江南、华南等地强降雨持续，湖南南部、江西中部、浙江南部、福建北部等地部分地区将有大暴雨。",
    "昨天，南方主雨带位于贵州、广西北部至江南中南部一带，广东、福建等地也出现了分散性暖区强降雨。",
    "今天，江南中南部、贵州南部、华南北部等地降雨仍较强，中央气象台预计部分地区有大到暴雨。",
    "明天开始，暖湿气流明显增强，雨带西段依然维持在广西、贵州，东段则将逐渐北抬至江南北部。",
    "气象部门提醒，近期南方雨水频繁，公众需注意防范强降雨可能引发的山洪、滑坡、泥石流等次生灾害。",
]
MENUS = [
    "首页 预报 预警 雷达 云图 天气地图 专业产品 资讯 视频 节气",
    "台风路径 空间天气 图片 专题 环境 旅游 碳中和 气象科普 一带一路 产创平台",
    "北京 上海 成都 杭州 南京 天津 深圳 重庆 西安 广州 青岛 武汉",
    "故宫 阳朔漓江 龙门石窟 野三坡 颐和园 九寨沟 东方明珠 凤凰古城 秦始皇陵 桃花源",
    "曼谷 东京 首尔 吉隆坡 新加坡 巴黎 罗马 伦敦 雅典 柏林 纽约 温哥华",
    "亚洲 欧洲 北美洲 南美洲 非洲 大洋洲 南极洲 北极 太平洋 大西洋",
    "国内 本地 国际 社会 财经 科技 体育 娱乐 健康 教育",
    "天津 石家庄 太原 呼和浩特 沈阳 长春 哈尔滨 南京 杭州 合肥",
    "福州 南昌 济南 郑州 武汉 长沙 广州 南宁 海口 成都",
]


def menu(line):
    return "<p>" + " ".join(f"<a href='/{i}'>{w}</a>" for i, w in enumerate(line.split())) + "</p>"


class UnitsTest(unittest.TestCase):
    def test_spaced_scripts_are_measured_exactly_as_before(self):
        for text in SPACED:
            self.assertEqual(units(text), text.split())
            self.assertEqual(word_count(text), len(text.split()))
        self.assertEqual(_WORDS.findall("The cat sat. Don’t stop!"), ["The", "cat", "sat", "Don’t", "stop"])
        self.assertEqual(_SENTENCE_END.findall("It works. Does it? Yes!"), [".", "?", "!"])

    def test_each_han_or_kana_character_is_one_unit(self):
        self.assertEqual(word_count("今天天气很好"), 6)
        self.assertEqual(word_count("東京へ行きます。 Tokyo trip"), 9)
        self.assertEqual(_WORDS.findall("天气很好，don’t"), ["天", "气", "很", "好", "don’t"])

    def test_full_width_stops_end_sentences(self):
        self.assertEqual(_SENTENCE_END.findall("今天下雨。明天晴天！真的吗？"), ["。", "！", "？"])
        self.assertEqual(list(sentence_ranges("今天下雨。明天晴天！")), [(0, 5), (5, 10)])

    def test_chinese_article_is_not_read_as_a_list_of_menus(self):
        body = "".join(f"<p>{p}</p>" for p in ARTICLE_ZH)
        source = ("<html><head><title>天气</title></head><body><div class='top'>" + "".join(menu(m) for m in MENUS)
                  + "</div><div class='content'><h1>江南华南强降雨持续 华北黄淮高温再度发展</h1>"
                  + body + "</div></body></html>")
        text = filter_document(source, input_format="html", article_body=True).text
        for paragraph in ARTICLE_ZH:
            self.assertIn(paragraph, text)
        for line in MENUS:
            self.assertNotIn(line, text)


if __name__ == "__main__":
    unittest.main()
