"""Later pages of a forum thread that number their posts on from the previous page."""

import unittest

from klaryon import filter_document
from klaryon.quality import Decision, _floor_numbers, _thread_posts
from klaryon.types import Block

OPENING = ("本人于2022年入市，至今经历过三次腰斩，虽然本金不多，只有几千块钱，但对一个普通大学生来说已经很痛了，"
           "是个名副其实的韭菜。但做股票实在是太有意思了，所以我决定在这里记录每天的操作和反思，希望大家多多指教。")
REPLIES = [
    "今日操作：二十四块三卖出长白山，两块九七卖出我爱我家。反思：长白山六个点就走了，都没想过它还能去碰涨停。",
    "今日操作：八块四五卖出滨江集团，两块零六卖出新华联。反思：这个星期败给了自己的倔强，头铁一直不肯止损。",
    "今日操作：无。反思：同样的交易策略，在股市里这个月亏了百分之八，期货却赚了百分之二十六，值得好好想想。",
    "我就不从技术角度上来说了，直接跟你从战略角度来讲，中国走的是实业立国的路线，所以市场是为实体产业服务的。",
]


def decision(text, action="review", reasons=("detached_from_body",), kind="list", link=0.0):
    return Decision(Block(text, kind=kind, link_ratio=link), action, reasons, ())


def thread(first=31, gap=True, short_second=False, linked_second=False):
    ds = [decision(OPENING, "keep", ("prose",), kind="paragraph")]
    for k, reply in enumerate(REPLIES):
        ds.append(decision("老韭菜", "drop", ("link_collection",), link=1.0))
        if gap:
            ds.append(decision("5月11日 09:25"))
        ds.append(decision(str(first + k), "drop", ("link_collection",), link=1.0))
        if k == 1 and short_second:
            reply = "哈哈，同意。"
        if k == 1 and linked_second:
            ds.append(decision("@老韭菜 " + reply, "drop", ("link_collection",), link=0.6))
        else:
            ds.append(decision(reply))
    return ds


def page(first=31):
    posts = "".join(f"<li><a href='/u/7'>老韭菜</a></li><li>5月{11 + k}日 09:25</li>"
                    f"<li><a href='#r{first + k}'>{first + k}</a></li><li>{reply}</li>"
                    for k, reply in enumerate(REPLIES))
    return ("<html><body><nav><a href='/'>首页</a> <a href='/hot'>最热</a></nav>"
            f"<div class='topic'><h1>我的炒股日记</h1><p>{OPENING}</p><p>需要登录后方可回复。</p></div>"
            f"<div class='replies'><ul>{posts}</ul></div><footer>© 2024 论坛</footer></body></html>")


class FloorNumberTest(unittest.TestCase):
    def test_numbers_that_count_on_mark_posts(self):
        ds = thread()
        markers = _floor_numbers(ds)
        self.assertEqual([ds[i].block.text for i in markers], ["31", "32", "33", "34"])
        self.assertEqual([ds[i].block.text for i in _thread_posts(ds)], REPLIES)

    def test_a_short_or_linked_reply_does_not_end_the_run(self):
        self.assertEqual(len(_floor_numbers(thread(short_second=True))), 4)
        ds = thread(linked_second=True)
        self.assertEqual(len(_floor_numbers(ds)), 4)
        self.assertNotIn(1, [i for i in _thread_posts(ds) if ds[i].block.link_ratio])

    def test_pagination_and_broken_counts_are_not_posts(self):
        pages = [decision(str(n), "drop", ("link_collection",), link=1.0) for n in range(1, 6)]
        self.assertEqual(_floor_numbers([decision(OPENING, "keep", ("prose",), kind="paragraph"), *pages]), [])
        ds = thread()
        ds[7] = decision("40", "drop", ("link_collection",), link=1.0)
        self.assertEqual(_floor_numbers(ds), [])

    def test_replies_on_a_later_page_are_kept(self):
        text = filter_document(page(), input_format="html", article_body=True).text
        self.assertIn(OPENING, text)
        for reply in REPLIES:
            self.assertIn(reply, text)


if __name__ == "__main__":
    unittest.main()
