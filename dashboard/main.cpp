#include "window.h"
#include <QApplication>
#include <QIcon>
#include <cstdio>
#include <cstring>
int main(int argc, char **argv) {
    if (argc == 2 && std::strcmp(argv[1], "--version") == 0) {
        std::puts("agy-proxy-dashboard 0.1.0");
        return 0;
    }
    QApplication app(argc, argv);
    app.setApplicationName("AGY-Proxy");
    app.setDesktopFileName("io.github.PLASMA_FR.AgyProxy");
    app.setWindowIcon(QIcon::fromTheme("agy-proxy"));
    Window w;
    w.show();
    return app.exec();
}
