// room left around tiled windows, the box a tile gets and the plain box it came from

#include <QtTest>

#include "gap-math.hpp"

using namespace window_gaps;

namespace
{
// a work area below a 22 px menu bar and above a 60 px dock, on a second screen
const box_t AREA = {1920, 22, 1000, 518};

box_t share(double x, double y, double width, double height)
{
    const int left = AREA.x + int(AREA.width * x);
    const int top = AREA.y + int(AREA.height * y);
    return {left, top, AREA.x + int(AREA.width * (x + width)) - left, AREA.y + int(AREA.height * (y + height)) - top};
}

char* text(const box_t& box)
{
    return QTest::toString(QStringLiteral("%1,%2 %3x%4").arg(box.x).arg(box.y).arg(box.width).arg(box.height));
}
} // namespace

namespace QTest
{
template <> char* toString(const box_t& box) { return text(box); }
} // namespace QTest

class TestWindowGaps : public QObject
{
    Q_OBJECT

  private slots:
    void maximized_keeps_the_gap_on_every_side()
    {
        QCOMPARE(gapped(AREA, AREA, 12), (box_t{1932, 34, 976, 494}));
    }

    void halves_sit_one_gap_apart()
    {
        const box_t left = gapped(share(0, 0, 0.5, 1), AREA, 12);
        const box_t right = gapped(share(0.5, 0, 0.5, 1), AREA, 12);
        QCOMPARE(left, (box_t{1932, 34, 482, 494}));
        QCOMPARE(right, (box_t{2426, 34, 482, 494}));
        QCOMPARE(right.x - (left.x + left.width), 12);
    }

    void an_odd_gap_stays_whole_between_tiles()
    {
        const box_t left = gapped(share(0, 0, 0.5, 1), AREA, 7);
        const box_t right = gapped(share(0.5, 0, 0.5, 1), AREA, 7);
        QCOMPARE(right.x - (left.x + left.width), 7);
        QCOMPARE(left.x - AREA.x, 7);
        QCOMPARE(AREA.x + AREA.width - (right.x + right.width), 7);
    }

    void quarters_meet_one_gap_apart_both_ways()
    {
        const box_t upper_left = gapped(share(0, 0, 0.5, 0.5), AREA, 10);
        const box_t lower_right = gapped(share(0.5, 0.5, 0.5, 0.5), AREA, 10);
        QCOMPARE(upper_left, (box_t{1930, 32, 485, 244}));
        QCOMPARE(lower_right, (box_t{2425, 286, 485, 244}));
    }

    void a_middle_third_has_inner_gaps_at_both_sides()
    {
        const box_t middle = gapped(share(1.0 / 3, 0, 1.0 / 3, 1), AREA, 12);
        QCOMPARE(middle, (box_t{2259, 34, 321, 494}));
    }

    void no_gap_leaves_the_box_alone()
    {
        const box_t half = share(0, 0, 0.5, 1);
        QCOMPARE(gapped(half, AREA, 0), half);
        QCOMPARE(plain(half, AREA, 0), half);
    }

    void plain_undoes_gapped()
    {
        for (int gap : {2, 7, 12, 48})
        {
            for (const box_t& box : {AREA, share(0, 0, 0.5, 1), share(0.5, 0.5, 0.5, 0.5),
                     share(1.0 / 3, 0, 1.0 / 3, 1), share(0, 0, 2.0 / 3, 1)})
            {
                QCOMPARE(plain(gapped(box, AREA, gap), AREA, gap), box);
            }
        }
    }

    void plain_finds_the_border_past_a_client_short_of_its_box()
    {
        // a terminal sized in whole cells ends a few pixels before its tile does
        box_t right = gapped(share(0.5, 0, 0.5, 1), AREA, 12);
        right.width -= 5;
        right.height -= 3;
        const box_t found = plain(right, AREA, 12);
        QCOMPARE(found.x + found.width, AREA.x + AREA.width);
        QCOMPARE(found.y + found.height, AREA.y + AREA.height);
    }

    void plain_keeps_neighbours_sharing_one_edge()
    {
        const box_t left = plain(gapped(share(0, 0, 0.5, 1), AREA, 12), AREA, 12);
        const box_t right = plain(gapped(share(0.5, 0, 0.5, 1), AREA, 12), AREA, 12);
        QCOMPARE(left.x + left.width, right.x);
    }

    void a_split_dragged_by_hand_keeps_its_place_as_the_dock_goes()
    {
        const box_t with_dock = {0, 22, 3440, 1339};
        const box_t without = {0, 22, 3440, 1418};
        QCOMPARE(in_new_room({1218, 22, 2222, 1339}, with_dock, without), (box_t{1218, 22, 2222, 1418}));
        QCOMPARE(in_new_room({0, 22, 1218, 669}, with_dock, without), (box_t{0, 22, 1218, 709}));
        QCOMPARE(in_new_room({0, 691, 1218, 670}, with_dock, without), (box_t{0, 731, 1218, 709}));
    }

    void a_half_stays_a_half()
    {
        // an odd room, whose halves leave its last row and column free
        const box_t was = {0, 22, 1001, 501};
        const box_t now = {0, 22, 1001, 601};
        QCOMPARE(in_new_room({0, 22, 500, 250}, was, now), (box_t{0, 22, 500, 300}));
        QCOMPARE(in_new_room({500, 272, 500, 250}, was, now), (box_t{500, 322, 501, 301}));
    }

    void a_side_between_keeps_its_share_of_the_room()
    {
        const box_t now = {0, 0, 2000, 500};
        QCOMPARE(in_new_room({1920 + 300, 22, 700, 518}, AREA, now), (box_t{600, 0, 1400, 500}));
        // no share is left of a room that was nothing
        QCOMPARE(in_new_room({0, 0, 700, 540}, {0, 0, 1920, 0}, now), box_t{});
        QCOMPARE(in_new_room({0, 0, 700, 540}, {0, 0, 0, 1080}, now), box_t{});
    }

    void tiles_that_meet_still_meet_and_none_leaves_the_room()
    {
        int seams = 0;
        for (int was_height : {500, 501, 669, 1339})
        {
            for (int now_height : {400, 501, 709, 1418, 1419})
            {
                const box_t was = {0, 22, 1000, was_height};
                const box_t now = {0, 30, 1000, now_height};
                int last = now.y;
                for (int at = 1; at < was_height; at++)
                {
                    const box_t upper = in_new_room({0, 22, 1000, at}, was, now);
                    const box_t lower = in_new_room({0, 22 + at, 1000, was_height - at}, was, now);
                    QCOMPARE(upper.y, now.y);
                    QCOMPARE(upper.y + upper.height, lower.y);
                    QCOMPARE(lower.y + lower.height, now.y + now.height);
                    QVERIFY(lower.y >= last && lower.height >= 0);
                    last = lower.y;
                    seams++;
                }
            }
        }
        QCOMPARE(seams, 15025);
    }

    void the_dock_may_come_and_go_and_every_tile_is_back_on_its_pixel()
    {
        int seams = 0;
        for (int with_dock = 1330; with_dock <= 1345; with_dock++)
        {
            for (int more = 0; more <= 90; more++)
            {
                const box_t small = {0, 22, 1000, with_dock};
                const box_t large = {0, 22, 1000, with_dock + more};
                for (int at = 2; at < with_dock - 1; at += 1 + more % 3)
                {
                    const box_t tile = {0, 22 + at, 1000, with_dock - at};
                    const box_t back = in_new_room(in_new_room(tile, small, large), large, small);
                    if (!(back == tile))
                    {
                        QFAIL(qPrintable(QStringLiteral("room=%1 more=%2 at=%3 back=%4")
                                .arg(with_dock).arg(more).arg(at).arg(back.y - 22)));
                    }
                    seams++;
                }
            }
        }
        QVERIFY(seams > 1000000);
    }
};

QTEST_GUILESS_MAIN(TestWindowGaps)
#include "test-window-gaps.moc"
