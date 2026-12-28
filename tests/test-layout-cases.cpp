// a few hundred seeded layouts get the answers that the proved gap, arrow key and seam rules gave
// their generator says how to record or try more

#include <QtTest>

#include <vector>

#include "gap-math.hpp"
#include "seam-math.hpp"
#include "snap-steps.hpp"

namespace
{
using numbers = std::vector<int>;

// a move in a case is counted from here
const int STILL = 1 << 30;
// how wide a window is across the way its seam moves, where a case does not say
const int BREADTH = 100;

struct case_t
{
    QByteArray kind;
    QByteArray line;
    numbers asked;
    numbers answer;
};

// where the layout lies, as the rules must not care, and which way its seam runs
struct place_t
{
    int x;
    int y;
    bool vertical;
};

const place_t PLACES[] = {{0, 0, true}, {0, 0, false}, {-1920, 37, true}, {2560, -1440, false}};

numbers read(const QByteArray& text)
{
    numbers found;
    for (const QByteArray& word : text.simplified().split(' '))
    {
        if (!word.isEmpty())
        {
            found.push_back(word.toInt());
        }
    }
    return found;
}

std::vector<case_t> cases(const QByteArray& kind)
{
    QFile file(qEnvironmentVariable("LAYOUT_CASES", QStringLiteral(LAYOUT_CASES)));
    std::vector<case_t> found;
    if (!file.open(QIODevice::ReadOnly))
    {
        return found;
    }

    while (!file.atEnd())
    {
        const QByteArray line = file.readLine().trimmed();
        if (line.startsWith(kind + ' '))
        {
            const int equals = line.indexOf('=');
            found.push_back(
                {kind, line, read(line.mid(kind.size(), equals - kind.size())), read(line.mid(equals + 1))});
        }
    }
    return found;
}

QByteArray text(const numbers& list)
{
    QByteArray out;
    for (int n : list)
    {
        out += QByteArray::number(n) + ' ';
    }
    return out.trimmed();
}

shared_edges::box_t box(const place_t& place, int along, int length, int across, int breadth)
{
    return place.vertical ? shared_edges::box_t{place.x + along, place.y + across, length, breadth}
                          : shared_edges::box_t{place.x + across, place.y + along, breadth, length};
}

numbers gap_answer(const case_t& c, const place_t& place)
{
    const numbers& a = c.asked;
    const window_gaps::box_t area = {place.x + a[0], place.y + a[0], a[1] - a[0], a[1] - a[0]};
    const window_gaps::box_t tile = {place.x + a[2], place.y + a[2], a[3] - a[2], a[3] - a[2]};
    window_gaps::box_t inner = window_gaps::gapped(tile, area, a[4]);
    const window_gaps::box_t shown = inner;
    inner.width -= a[5];
    inner.height -= a[5];
    const window_gaps::box_t found = window_gaps::plain(inner, area, a[4]);
    if (place.vertical)
    {
        return {shown.x - place.x, shown.x + shown.width - place.x, found.x - place.x, found.x + found.width - place.x};
    }
    return {shown.y - place.y, shown.y + shown.height - place.y, found.y - place.y, found.y + found.height - place.y};
}

numbers key_answer(const case_t& c, const place_t&)
{
    using namespace snap_keys;
    const numbers& a = c.asked;
    const uint32_t edges =
        (a[1] ? EDGE_TOP : 0) | (a[2] ? EDGE_BOTTOM : 0) | (a[3] ? EDGE_LEFT : 0) | (a[4] ? EDGE_RIGHT : 0);
    const snap_step step = next_snap_step(edges, snap_direction(a[0]));
    return {int(step.kind), bool(step.edges & EDGE_TOP), bool(step.edges & EDGE_BOTTOM), bool(step.edges & EDGE_LEFT),
        bool(step.edges & EDGE_RIGHT)};
}

numbers seam_answer(const case_t& c, const place_t& place)
{
    using namespace shared_edges;
    const numbers& a = c.asked;
    std::vector<window_t> windows;
    for (std::size_t at = 3; at + 3 < a.size(); at += 4)
    {
        windows.push_back({box(place, a[at], a[at + 1], a[at + 2], a[at + 3])});
    }

    const std::size_t dragged = a[2];
    const bool ends = a[3 + 4 * dragged] + a[4 + 4 * dragged] == a[0];
    const side_t side = place.vertical ? (ends ? side_t::RIGHT : side_t::LEFT) : (ends ? side_t::BOTTOM : side_t::TOP);
    const auto seam = find_seam(windows, dragged, side, a[1], true);
    numbers marks(windows.size(), 0);
    for (std::size_t index : seam->before)
    {
        marks[index] += 1;
    }
    for (std::size_t index : seam->after)
    {
        marks[index] += 2;
    }

    // a seam with windows on one side only is none, unless that was asked for
    const bool both = !seam->before.empty() && !seam->after.empty();
    if (seam->vertical != place.vertical || find_seam(windows, dragged, side, a[1]).has_value() != both)
    {
        return {};
    }
    return marks;
}

numbers drag_answer(const case_t& c, const place_t& place)
{
    using namespace shared_edges;
    const numbers& a = c.asked;
    std::vector<window_t> windows;
    seam_t seam;
    seam.vertical = place.vertical;
    for (std::size_t at = 4; at + 4 < a.size(); at += 5)
    {
        (a[at] ? seam.before : seam.after).push_back(windows.size());
        window_t window = {box(place, a[at + 1], a[at + 2], 0, BREADTH)};
        (place.vertical ? window.min_width : window.min_height) = a[at + 3];
        (place.vertical ? window.max_width : window.max_height) = a[at + 4];
        windows.push_back(window);
    }

    const box_t area = box(place, a[2], a[3] - a[2], 0, BREADTH);
    const int by = limit_move(windows, seam, a[0] - STILL, a[1], area);
    numbers found = {by + STILL};
    for (std::size_t index = 0; index < windows.size(); index++)
    {
        const box_t moved = moved_box(windows[index], seam, index, by);
        if ((place.vertical ? moved.height : moved.width) != BREADTH)
        {
            return {};
        }
        found.push_back(place.vertical ? moved.x - place.x : moved.y - place.y);
        found.push_back(place.vertical ? moved.width : moved.height);
    }
    return found;
}

// 0 and 1 are the two borders of one way, 2 stands for both
uint32_t edges_of(int own, uint32_t first, uint32_t last)
{
    return own == 0 ? first : own == 1 ? last : first | last;
}

numbers fit_answer(const case_t& c, const place_t& place)
{
    using namespace shared_edges;
    const numbers& a = c.asked;
    const uint32_t edges = edges_of(a[0], EDGE_LEFT, EDGE_RIGHT) | edges_of(a[1], EDGE_TOP, EDGE_BOTTOM);
    std::vector<tile_t> others;
    for (std::size_t at = 7; at + 5 < a.size(); at += 6)
    {
        const uint32_t across = a[at] ? edges_of(1 - a[0], EDGE_LEFT, EDGE_RIGHT) : EDGE_LEFT | EDGE_RIGHT;
        const uint32_t down = a[at + 1] ? edges_of(1 - a[1], EDGE_TOP, EDGE_BOTTOM) : EDGE_TOP | EDGE_BOTTOM;
        others.push_back({{place.x + a[at + 2], place.y + a[at + 3], a[at + 4], a[at + 5]}, across | down});
    }

    const box_t slot = {place.x + a[2], place.y + a[3], a[4] - a[2], a[5] - a[3]};
    const box_t fitted = fit_beside(slot, edges, others, a[6]);
    return {
        fitted.x - place.x, fitted.y - place.y, fitted.x + fitted.width - place.x, fitted.y + fitted.height - place.y};
}
} // namespace

class TestLayoutCases : public QObject
{
    Q_OBJECT

  private slots:
    void answers_match_data()
    {
        QTest::addColumn<QByteArray>("kind");
        for (const char* kind : {"gap", "key", "seam", "drag", "fit"})
        {
            QTest::newRow(kind) << QByteArray(kind);
        }
    }

    void answers_match()
    {
        QFETCH(QByteArray, kind);
        const auto answer = kind == "gap"    ? gap_answer
                            : kind == "key"  ? key_answer
                            : kind == "seam" ? seam_answer
                            : kind == "drag" ? drag_answer
                                             : fit_answer;
        const std::vector<case_t> asked = cases(kind);
        QVERIFY2(asked.size() >= 64, "too few recorded cases");
        for (const case_t& c : asked)
        {
            for (const place_t& place : PLACES)
            {
                const numbers got = answer(c, place);
                if (got != c.answer)
                {
                    QFAIL(QByteArray(
                        "case " + c.line + " at " + text({place.x, place.y, place.vertical}) + " gave " + text(got))
                            .constData());
                }
            }
        }
        qInfo("[layout] kind=%s cases=%zu places=%zu", kind.constData(), asked.size(), std::size(PLACES));
    }
};

QTEST_APPLESS_MAIN(TestLayoutCases)
#include "test-layout-cases.moc"
