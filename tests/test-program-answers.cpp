#include <QtTest>

#include "answers.hpp"

using news_t = answers_t::news_t;

class TestProgramAnswers : public QObject
{
    Q_OBJECT

  private:
    // the look at which it was said to hang, 0 for never
    static int hangs_at(answers_t& window, int looks)
    {
        for (int look = 1; look <= looks; look++)
        {
            if (window.look(true, false) == news_t::hangs)
            {
                return look;
            }
        }
        return 0;
    }

  private slots:
    void oneThatAnswersIsLeftAlone()
    {
        answers_t window(true);
        QVERIFY(window.idle());
        QVERIFY(window.ask());
        QVERIFY(!window.idle());
        QCOMPARE(window.look(false, false), news_t::none);
        QVERIFY(!window.hangs());
    }

    void itIsAskedOnceAndThenLeftForTwoSeconds()
    {
        answers_t window(true);
        QVERIFY(window.ask());
        QVERIFY(!window.ask());
        window.look(false, false);
        for (int look = 0; look < 4; look++)
        {
            QVERIFY(!window.idle());
            window.look(false, false);
        }
        QVERIFY(window.idle());
        QVERIFY(window.ask());
    }

    // it may stop answering right after an answer, with nobody asking a second time
    void aQuestionInItsRestIsPutAfterIt()
    {
        answers_t window(true);
        window.ask();
        window.look(false, false);
        QVERIFY(!window.ask());
        for (int look = 0; look < 4; look++)
        {
            QVERIFY(!window.due());
            window.look(false, false);
        }
        QVERIFY(!window.idle());
        QVERIFY(window.due());
        QVERIFY(window.ask());
        QVERIFY(!window.due());
        QCOMPARE(hangs_at(window, 30), 4);
        // once is enough
        window.look(false, false);
        for (int look = 0; look < 4; look++)
        {
            window.look(false, false);
        }
        QVERIFY(!window.due());
        QVERIFY(window.idle());
    }

    void oneThatTakesTwoSecondsHangs()
    {
        answers_t window(true);
        window.ask();
        QCOMPARE(hangs_at(window, 30), 4);
        QVERIFY(window.hangs());
        // told of once
        QCOMPARE(window.look(true, false), news_t::none);
    }

    void aSlowOneDoesNot()
    {
        answers_t window(true);
        window.ask();
        QCOMPARE(hangs_at(window, 3), 0);
        QCOMPARE(window.look(false, false), news_t::none);
        QVERIFY(!window.hangs());
        // the next question starts from nothing
        for (int look = 0; look < 4; look++)
        {
            window.look(false, false);
        }
        window.ask();
        QCOMPARE(hangs_at(window, 30), 4);
    }

    void oneThatHangsIsAskedOnUntilItAnswers()
    {
        answers_t window(true);
        window.ask();
        hangs_at(window, 4);
        QVERIFY(!window.ask());
        QCOMPARE(window.look(false, true), news_t::none);
        QVERIFY(window.hangs());
        QVERIFY(!window.idle());
        QVERIFY(window.due());
        QVERIFY(window.ask());
        QCOMPARE(window.look(true, false), news_t::none);
        QVERIFY(window.hangs());
        QCOMPARE(window.look(false, false), news_t::answers);
        QVERIFY(!window.hangs());
    }

    // a question that ran out is no answer, whenever that is
    void aQuestionThatRunsOutIsNoAnswer()
    {
        answers_t window(true);
        window.ask();
        for (int look = 0; look < 3; look++)
        {
            window.look(true, false);
        }
        QCOMPARE(window.look(false, true), news_t::hangs);
        QVERIFY(window.hangs());
    }

    void oneThatNeverAnsweredMayNotKnowTheQuestion()
    {
        answers_t window(false);
        window.ask();
        QCOMPARE(hangs_at(window, 19), 0);
        QCOMPARE(window.look(false, true), news_t::none);
        QVERIFY(window.idle());
        // it answers the next, and from then on it is held to it
        QVERIFY(window.ask());
        window.look(false, false);
        for (int look = 0; look < 4; look++)
        {
            window.look(false, false);
        }
        window.ask();
        QCOMPARE(hangs_at(window, 30), 4);
    }
};

QTEST_GUILESS_MAIN(TestProgramAnswers)
#include "test-program-answers.moc"
