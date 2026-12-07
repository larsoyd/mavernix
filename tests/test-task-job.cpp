#include <QSignalSpy>
#include <QTest>

#include <csignal>
#include <sys/types.h>

#include "task-job.hpp"

class TestTaskJob : public QObject
{
    Q_OBJECT

    static QStringList lines(TaskJob& job)
    {
        QStringList all;
        for (int row = 0; row < job.log()->rowCount(); ++row)
        {
            all << job.log()->index(row, 0).data().toString();
        }
        return all;
    }

    static bool finish(TaskJob& job, const QString& script)
    {
        QSignalSpy ended(&job, &TaskJob::finished);
        job.start(QStringLiteral("sh"), {QStringLiteral("-c"), script});
        return ended.wait(10000);
    }

private slots:
    void statusAndFractionLinesDriveTheWindow()
    {
        TaskJob job;
        QVERIFY(finish(job, QStringLiteral("echo '@status Compiling'; echo '@fraction 0.25'; echo plain")));
        QCOMPARE(job.status(), QStringLiteral("Compiling"));
        QCOMPARE(job.fraction(), 0.25);
        QCOMPARE(lines(job), QStringList{QStringLiteral("plain")});
    }

    void fractionIsUnknownUntilTold()
    {
        TaskJob job;
        QCOMPARE(job.fraction(), -1.0);
        QVERIFY(finish(job, QStringLiteral("echo hello")));
        QCOMPARE(job.fraction(), -1.0);
    }

    void malformedFractionsGoToTheLog()
    {
        TaskJob job;
        QVERIFY(finish(job, QStringLiteral("echo '@fraction x'; echo '@fraction 1.5'; echo '@fractions 0.5'")));
        QCOMPARE(job.fraction(), -1.0);
        QCOMPARE(lines(job), (QStringList{QStringLiteral("@fraction x"), QStringLiteral("@fraction 1.5"),
                                         QStringLiteral("@fractions 0.5")}));
    }

    void bothStreamsAreLoggedAndTheLastLineNeedsNoNewline()
    {
        TaskJob job;
        QVERIFY(finish(job, QStringLiteral("echo out; echo err >&2; sleep 0.2; printf 'tail\\r'")));
        QStringList got = lines(job);
        QCOMPARE(got.size(), 3);
        QVERIFY(got.contains(QStringLiteral("out")));
        QVERIFY(got.contains(QStringLiteral("err")));
        QCOMPARE(got.last(), QStringLiteral("tail"));
    }

    void theLogKeepsOnlyTheNewestLines()
    {
        TaskJob job;
        QVERIFY(finish(job, QStringLiteral("seq 1 %1").arg(TaskJob::maxLines + 50)));
        QCOMPARE(job.log()->rowCount(), TaskJob::maxLines);
        QCOMPARE(lines(job).first(), QStringLiteral("51"));
        QCOMPARE(lines(job).last(), QString::number(TaskJob::maxLines + 50));
    }

    void exitCodesPassThrough()
    {
        TaskJob ok;
        QVERIFY(finish(ok, QStringLiteral("exit 0")));
        QCOMPARE(ok.state(), QStringLiteral("done"));
        QCOMPARE(ok.exitCode(), 0);

        TaskJob bad;
        QVERIFY(finish(bad, QStringLiteral("exit 3")));
        QCOMPARE(bad.state(), QStringLiteral("failed"));
        QCOMPARE(bad.exitCode(), 3);
    }

    void stopEndsTheWholeGroup()
    {
        TaskJob job;
        QSignalSpy ended(&job, &TaskJob::finished);
        job.start(QStringLiteral("sh"), {QStringLiteral("-c"), QStringLiteral("sleep 100 & echo $!; wait")});
        QTRY_COMPARE_WITH_TIMEOUT(job.log()->rowCount(), 1, 5000);
        const pid_t grandchild = job.log()->index(0, 0).data().toString().toInt();
        QVERIFY(grandchild > 0);
        job.stop();
        QVERIFY(ended.wait(5000));
        QCOMPARE(job.state(), QStringLiteral("stopped"));
        QCOMPARE(job.exitCode(), 128 + SIGTERM);
        QTRY_VERIFY_WITH_TIMEOUT(::kill(grandchild, 0) != 0, 5000);
    }

    void aMissingProgramFails()
    {
        TaskJob job;
        QSignalSpy ended(&job, &TaskJob::finished);
        job.start(QStringLiteral("/nonexistent/program"), {});
        QVERIFY(ended.wait(5000));
        QCOMPARE(job.state(), QStringLiteral("failed"));
        QCOMPARE(job.exitCode(), 127);
        QVERIFY(!lines(job).isEmpty());
    }
};

QTEST_GUILESS_MAIN(TestTaskJob)
#include "test-task-job.moc"
