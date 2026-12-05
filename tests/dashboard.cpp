#include "window.h"
#include <QApplication>
#include <QComboBox>
#include <QElapsedTimer>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QPixmap>
#include <QProgressBar>
#include <QPushButton>
#include <QTableWidget>
#include <QThread>
#include <cstdio>
#include <functional>

bool until(const std::function<bool()> &fn) {
    QElapsedTimer t;
    t.start();
    do {
        QCoreApplication::processEvents(QEventLoop::AllEvents, 40);
        if (fn())
            return true;
        QThread::msleep(15);
    } while (t.elapsed() < 8000);
    return false;
}
int main(int argc, char **argv) {
    QApplication app(argc, argv);
    Window window;
    window.show();
    auto *nav = window.findChild<QListWidget *>("navigation");
    if (!nav || nav->count() != 5)
        return 1;
    auto has = [&](const QString &s) {
        for (auto *l : window.findChildren<QLabel *>()) {
            if (l->text().contains(s))
                return true;
        }
        return false;
    };
    if (!until([&] { return has("Running") && has("1.5.25"); })) {
        std::fputs("Missing online runtime state\n", stderr);
        return 2;
    }
    if (argc == 2 && !window.grab().save(argv[1]))
        return 3;
    nav->setCurrentRow(1);
    if (!until([&] {
            auto bars = window.findChildren<QProgressBar *>();
            return !bars.isEmpty() && bars.first()->value() == 250;
        }))
        return 4;
    nav->setCurrentRow(2);
    for (auto *b : window.findChildren<QPushButton *>())
        if (b->text() == "Discover models")
            b->click();
    if (!until([&] { return has("2 models returned"); }))
        return 5;
    for (auto *input : window.findChildren<QLineEdit *>())
        if (!input->placeholderText().isEmpty())
            input->setText("future");
    bool matched = false;
    for (auto *table : window.findChildren<QTableWidget *>())
        if (table->isVisible() && table->rowCount() == 1 &&
            table->item(0, 1)->text() == "future-model")
            matched = true;
    if (!matched)
        return 6;
    nav->setCurrentRow(3);
    if (!has("Recent activity"))
        return 7;
    nav->setCurrentRow(4);
    if (!has("Account observations"))
        return 8;
    std::puts("Five dashboard pages, account quota bar, catalog discovery and filtering passed.");
    return 0;
}
