#include "window.h"
#include <QApplication>
#include <QCheckBox>
#include <QCloseEvent>
#include <QComboBox>
#include <QDateTime>
#include <QDesktopServices>
#include <QDialog>
#include <QDialogButtonBox>
#include <QDir>
#include <QFormLayout>
#include <QFrame>
#include <QGridLayout>
#include <QHeaderView>
#include <QJsonDocument>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QLocale>
#include <QMenu>
#include <QMessageBox>
#include <QPlainTextEdit>
#include <QProcess>
#include <QProgressBar>
#include <QPushButton>
#include <QSignalBlocker>
#include <QStackedWidget>
#include <QStandardPaths>
#include <QStyle>
#include <QSystemTrayIcon>
#include <QTableWidget>
#include <QTimer>
#include <QUrl>
#include <QVBoxLayout>

namespace {
const QString missing = QStringLiteral("Unavailable — not exposed by Google");
QString value(const QJsonValue &v) {
    return v.isString() && !v.toString().isEmpty() ? v.toString() : missing;
}
QLabel *text(const QString &s, const char *kind = nullptr) {
    auto *label = new QLabel(s);
    label->setTextFormat(Qt::PlainText);
    label->setWordWrap(true);
    if (kind)
        label->setObjectName(kind);
    return label;
}
QPushButton *button(const QString &s, QBoxLayout *row, const std::function<void()> &fn) {
    auto *b = new QPushButton(s);
    row->addWidget(b);
    QObject::connect(b, &QPushButton::clicked, b, fn);
    return b;
}
QTableWidget *table(const QStringList &titles) {
    auto *t = new QTableWidget(0, titles.size());
    t->setHorizontalHeaderLabels(titles);
    t->verticalHeader()->hide();
    t->horizontalHeader()->setStretchLastSection(true);
    t->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    t->setEditTriggers(QAbstractItemView::NoEditTriggers);
    t->setSelectionBehavior(QAbstractItemView::SelectRows);
    t->setShowGrid(false);
    t->setAlternatingRowColors(true);
    return t;
}
void row(QTableWidget *table, const QStringList &values) {
    int n = table->rowCount();
    table->insertRow(n);
    for (int i = 0; i < values.size(); ++i)
        table->setItem(n, i, new QTableWidgetItem(values[i]));
}
QLabel *card(QGridLayout *grid, int r, int c, const QString &name) {
    auto *frame = new QFrame;
    frame->setObjectName("card");
    auto *layout = new QVBoxLayout(frame);
    layout->setContentsMargins(18, 14, 18, 14);
    layout->addWidget(text(name, "caption"));
    auto *v = text("Checking…", "metric");
    layout->addWidget(v);
    grid->addWidget(frame, r, c);
    return v;
}
QString stamp(const QJsonValue &v) {
    auto dt = QDateTime::fromString(v.toString(), Qt::ISODate);
    return dt.isValid() ? QLocale().toString(dt.toLocalTime(), QLocale::ShortFormat) : missing;
}
QString remaining(const QJsonValue &v) {
    auto dt = QDateTime::fromString(v.toString(), Qt::ISODate);
    if (!dt.isValid())
        return missing;
    auto seconds = QDateTime::currentDateTimeUtc().secsTo(dt);
    if (seconds <= 0)
        return "Refresh due";
    return QString("%1h %2m").arg(seconds / 3600).arg((seconds % 3600 + 59) / 60);
}
} // namespace
QWidget *Window::page(const QString &title, const QString &subtitle, QVBoxLayout *&layout) {
    auto *p = new QWidget;
    layout = new QVBoxLayout(p);
    layout->setSpacing(12);
    layout->setContentsMargins(26, 24, 26, 22);
    layout->addWidget(text(title, "heading"));
    layout->addWidget(text(subtitle, "caption"));
    pages->addWidget(p);
    return p;
}
Window::Window() {
    setWindowTitle("AGY-Proxy");
    resize(1040, 700);
    setMinimumSize(720, 520);
    auto *root = new QWidget;
    auto *outer = new QHBoxLayout(root);
    outer->setSpacing(0);
    outer->setContentsMargins(0, 0, 0, 0);
    setCentralWidget(root);
    auto *rail = new QFrame;
    rail->setObjectName("rail");
    rail->setFixedWidth(174);
    auto *side = new QVBoxLayout(rail);
    side->setContentsMargins(12, 22, 12, 16);
    side->addWidget(text("AGY-Proxy", "brand"));
    side->addSpacing(20);
    nav = new QListWidget;
    nav->setObjectName("navigation");
    nav->setAccessibleName("Navigation");
    nav->addItems({"Overview", "Accounts", "Models", "Activity", "Settings"});
    side->addWidget(nav);
    side->addWidget(text("Linux companion", "caption"));
    outer->addWidget(rail);
    auto *body = new QVBoxLayout;
    body->setContentsMargins(0, 0, 0, 0);
    outer->addLayout(body, 1);
    pages = new QStackedWidget;
    body->addWidget(pages, 1);
    notice = text("", "notice");
    notice->hide();
    body->addWidget(notice);

    QVBoxLayout *p;
    page("Overview", "Antigravity on this computer", p);
    auto *grid = new QGridLayout;
    grid->setSpacing(10);
    p->addLayout(grid);
    daemonLabel = card(grid, 0, 0, "Background service");
    runtimeLabel = card(grid, 0, 1, "Official runtime");
    registrationsLabel = card(grid, 1, 0, "Registered accounts");
    identityLabel = card(grid, 1, 1, "Last observed identity");
    catalogLabel = card(grid, 2, 0, "Available models");
    healthLabel = card(grid, 2, 1, "System health");
    p->addWidget(text("Quota monitor", "section"));
    quotaLabel = text("Waiting for an observation.");
    p->addWidget(quotaLabel);
    p->addWidget(text("Recent activity", "section"));
    overviewActivity = text("No local events yet.", "caption");
    p->addWidget(overviewActivity);
    p->addStretch();
    auto *actions = new QHBoxLayout;
    p->addLayout(actions);
    button("Open Antigravity", actions, [this] { launchSession(); })->setObjectName("primary");
    button("Resume conversation", actions, [this] { launchSession(true); });
    actions->addStretch();

    page("Accounts", "Registrations and the most recent observation from each account", p);
    auto *accountActions = new QHBoxLayout;
    p->addLayout(accountActions);
    add = button("Add account", accountActions, [this] { addAccount(); });
    add->setObjectName("primary");
    remove = button("Remove", accountActions, [this] { removeAccount(); });
    button("Current usage", accountActions, [this] { nativeUsage(); });
    button("Sign in / switch", accountActions, [this] { launchSession(); });
    accountActions->addStretch();
    accounts = new QListWidget;
    accounts->setAccessibleName("Registered accounts");
    accounts->setMaximumHeight(96);
    p->addWidget(accounts);
    accountInfo = text("");
    p->addWidget(accountInfo);
    fields = table({"Account attribute", "Value"});
    p->addWidget(fields, 2);
    buckets = table({"Quota bucket", "Remaining", "Consumed", "Reset time", "Countdown"});
    p->addWidget(buckets, 1);
    connect(accounts, &QListWidget::currentRowChanged, this, [this] { showAccounts(); });

    page("Models", "Catalog for the current Antigravity CLI sign-in", p);
    auto *filters = new QHBoxLayout;
    p->addLayout(filters);
    search = new QLineEdit;
    search->setPlaceholderText("Search names or identifiers");
    filters->addWidget(search, 2);
    provider = new QComboBox;
    provider->setAccessibleName("Model provider");
    provider->addItems({"All providers", "Google", "Anthropic", "OpenAI", "Unspecified"});
    filters->addWidget(provider);
    discover = button("Discover models", filters, [this] { loadModels(); });
    discover->setObjectName("primary");
    modelStatus = text("Choose Discover models to query the official CLI.", "caption");
    p->addWidget(modelStatus);
    models = table({"Model", "Identifier", "Provider¹"});
    p->addWidget(models, 1);
    detailLabel = text("Select a model for details.", "caption");
    p->addWidget(detailLabel);
    connect(models, &QTableWidget::itemSelectionChanged, this, &Window::modelDetail);
    p->addWidget(text("¹ Provider is classified locally from the identifier. Open /model in "
                      "Antigravity for entitlement and capability details.",
                      "caption"));
    connect(search, &QLineEdit::textChanged, this, [this] { showModels(); });
    connect(provider, &QComboBox::currentIndexChanged, this, [this] { showModels(); });

    page("Activity", "Local account, quota and runtime events", p);
    events = new QListWidget;
    p->addWidget(events, 1);
    auto *activityActions = new QHBoxLayout;
    p->addLayout(activityActions);
    forget = button("Clear local history", activityActions,
                    [this] { manage({"config", "clear-history"}); });
    activityActions->addStretch();

    page("Settings", "Service, appearance and account privacy", p);
    theme = new QComboBox;
    theme->addItems({"system", "dark", "light"});
    auto *form = new QFormLayout;
    p->addLayout(form);
    form->addRow("Theme", theme);
    connect(theme, &QComboBox::currentTextChanged, this,
            [this](const QString &s) { manage({"config", "set", "theme", s}); });
    auto toggle = [this, form](const QString &title, const QString &key) {
        auto *b = new QCheckBox(title);
        form->addRow(b);
        connect(b, &QCheckBox::toggled, this,
                [this, key](bool on) { manage({"config", "set", key, on ? "true" : "false"}); });
        return b;
    };
    traySetting = toggle("Show system tray icon", "tray");
    notifications = toggle("Notify on reported quota deadlines", "notifications");
    history = toggle("Keep local activity history", "history");
    login = new QCheckBox("Start the service at login");
    form->addRow(login);
    connect(login, &QCheckBox::toggled, this, [this](bool on) { setLogin(on); });
    p->addWidget(text("Account observations", "section"));
    p->addWidget(text("Register your email, then enable the status-line command in Antigravity. "
                      "Only registered accounts retain observations."));
    auto *setup = new QLineEdit(QDir::homePath() + "/.local/bin/agy-proxy statusline");
    setup->setReadOnly(true);
    form->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
    p->addWidget(setup);
    p->addWidget(text("Compliance", "section"));
    p->addWidget(text("Sessions and billing stay with Google. Account switching is manual. No "
                      "automatic failover or telemetry."));
    settingsStatus = text("", "caption");
    p->addWidget(settingsStatus);
    p->addStretch();
    auto *links = new QHBoxLayout;
    p->addLayout(links);
    button("Setup guide", links, [] {
        QDesktopServices::openUrl(QUrl("https://github.com/PLASMA-FR/agy-proxy#account-setup"));
    });
    button("Google plans & overages", links,
           [] { QDesktopServices::openUrl(QUrl("https://antigravity.google/docs/plans/")); });
    links->addStretch();

    QIcon icon = QIcon::fromTheme("agy-proxy");
    if (icon.isNull())
        icon = style()->standardIcon(QStyle::SP_ComputerIcon);
    tray = new QSystemTrayIcon(icon, this);
    tray->setToolTip("AGY-Proxy");
    auto *menu = new QMenu(this);
    menu->addAction("Show dashboard", this, [this] {
        showNormal();
        raise();
        activateWindow();
    });
    menu->addAction("Quit", qApp, &QApplication::quit);
    tray->setContextMenu(menu);
    connect(tray, &QSystemTrayIcon::activated, this, [this](auto reason) {
        if (reason == QSystemTrayIcon::Trigger) {
            showNormal();
            raise();
            activateWindow();
        }
    });
    connect(nav, &QListWidget::currentRowChanged, this, &Window::openPage);
    nav->setCurrentRow(0);
    setTheme("system");
    auto *timer = new QTimer(this);
    connect(timer, &QTimer::timeout, this, &Window::refresh);
    timer->start(5000);
    refresh();
}
void Window::run(const QStringList &args, Done done) {
    auto *proc = new QProcess(this);
    proc->setProgram(QCoreApplication::applicationDirPath() + "/agy-proxy");
    proc->setArguments(args);
    connect(proc, &QProcess::errorOccurred, this, [proc, done](QProcess::ProcessError e) {
        if (e == QProcess::FailedToStart) {
            done(false, "Cannot start the installed agy-proxy CLI.");
            proc->deleteLater();
        }
    });
    connect(proc, &QProcess::finished, this, [proc, done](int code, QProcess::ExitStatus status) {
        bool ok = code == 0 && status == QProcess::NormalExit;
        done(ok, ok ? proc->readAllStandardOutput() : proc->readAllStandardError());
        proc->deleteLater();
    });
    proc->start();
}
void Window::refresh() {
    if (reading)
        return;
    reading = true;
    run({"snapshot", "--cached"}, [this](bool ok, const QByteArray &bytes) {
        reading = false;
        if (!ok) {
            notice->setText(QString::fromUtf8(bytes).trimmed());
            notice->show();
            return;
        }
        auto doc = QJsonDocument::fromJson(bytes);
        if (doc.isObject())
            applySnapshot(doc.object());
    });
}
void Window::manage(const QStringList &args) {
    run(args, [this](bool ok, const QByteArray &out) {
        if (!ok) {
            QMessageBox::warning(this, "AGY-Proxy", QString::fromUtf8(out).trimmed());
        }
        refresh();
    });
}
void Window::applySnapshot(const QJsonObject &s) {
    const QJsonValue oldIdentity = data.value("state").toObject().value("last_identity");
    data = s;
    const auto state = s["state"].toObject(), rt = s["runtime"].toObject(),
               items = state["accounts"].toObject();
    bool online = s["online"].toBool();
    notice->setText(
        "Daemon offline • Showing private cached metadata. Start agy-proxy.service to update.");
    notice->setVisible(!online);
    catalogLabel->setText(catalog.isEmpty() ? "Awaiting discovery"
                                            : QString::number(catalog.size()));
    healthLabel->setText(!online                    ? "Service stopped"
                         : rt["installed"].toBool() ? "Monitoring"
                                                    : "Install agy");
    daemonLabel->setText(online ? "Running" : "Offline");
    runtimeLabel->setText(!online ? "Unknown"
                          : rt["installed"].toBool()
                              ? QString("CLI %1").arg(rt["version"].toString("detected"))
                              : "CLI not detected");
    identityLabel->setText(state["last_identity"].toString("No observation"));
    registrationsLabel->setText(QString::number(items.size()));
    if (oldIdentity != state["last_identity"]) {
        catalog = QJsonArray();
        showModels();
        modelStatus->setText("Identity changed. Discover the current catalog.");
    }
    auto old = accounts->currentItem() ? accounts->currentItem()->data(Qt::UserRole).toString()
                                       : QString();
    {
        QSignalBlocker block(accounts);
        accounts->clear();
        for (auto it = items.begin(); it != items.end(); ++it) {
            auto *item = new QListWidgetItem(it.value().toObject()["label"].toString() + "   ·   " +
                                                 it.key() + "   " +
                                                 it.value()
                                                     .toObject()["last"]
                                                     .toObject()["report"]
                                                     .toObject()["plan_tier"]
                                                     .toString(),
                                             accounts);
            item->setData(Qt::UserRole, it.key());
            if (it.key() == old)
                accounts->setCurrentItem(item);
        }
        if (accounts->currentRow() < 0 && accounts->count())
            accounts->setCurrentRow(0);
    }
    showAccounts();
    add->setEnabled(online);
    remove->setEnabled(online && accounts->count());
    forget->setEnabled(online);
    const auto active =
        items.value(state["last_identity"].toString()).toObject()["last"].toObject();
    int n = active["report"].toObject()["quota"].toObject().size();
    quotaLabel->setText(
        n ? QString("%1 reported bucket(s) · Observed %2").arg(n).arg(stamp(active["at"]))
          : "No quota observation. Enable the Antigravity status line in Settings.");
    events->clear();
    auto timeline = state["events"].toArray();
    for (auto i = timeline.size(); i > 0; --i) {
        auto e = timeline[i - 1].toObject();
        events->addItem(stamp(e["at"]) + "   " + e["kind"].toString());
    }
    overviewActivity->setText(events->count() ? events->item(0)->text() : "No local events yet.");
    const auto cfg = state["settings"].toObject();
    {
        QSignalBlocker b(theme);
        theme->setCurrentText(cfg["theme"].toString());
    }
    setTheme(theme->currentText());
    for (const auto &pair :
         {qMakePair(traySetting, "tray"), qMakePair(notifications, "notifications"),
          qMakePair(history, "history")}) {
        QSignalBlocker b(pair.first);
        pair.first->setChecked(cfg[pair.second].toBool());
        pair.first->setEnabled(online);
    }
    theme->setEnabled(online);
    tray->setVisible(traySetting->isChecked() && QSystemTrayIcon::isSystemTrayAvailable());
}
void Window::showAccounts() {
    fields->setRowCount(0);
    buckets->setRowCount(0);
    if (!accounts->currentItem()) {
        accountInfo->setText("Add a registration to view account observations.");
        return;
    }
    QString key = accounts->currentItem()->data(Qt::UserRole).toString();
    auto a = data["state"].toObject()["accounts"].toObject()[key].toObject();
    auto last = a["last"].toObject(), report = last["report"].toObject(),
         model = report["model"].toObject();
    accountInfo->setText(
        last.isEmpty()
            ? "Awaiting an observation from the official CLI"
            : QString("Last synchronized %1 · Official CLI status line").arg(stamp(last["at"])));
    row(fields, {"Registered email (local)", key});
    row(fields, {"Google email", value(report["email"])});
    row(fields, {"Subscription tier", value(report["plan_tier"])});
    row(fields,
        {"Authentication at observation", report["email"].isString() ? "Signed in" : missing});
    row(fields, {"Selected model", value(model["display_name"])});
    row(fields, {"Model identifier", value(model["id"])});
    row(fields, {"Reasoning effort", value(model["effort"])});
    row(fields, {"Agent state", value(report["agent_state"])});
    auto quota = report["quota"].toObject();
    for (auto it = quota.begin(); it != quota.end(); ++it) {
        auto b = it.value().toObject();
        const QJsonValue f = b.value("remaining_fraction");
        QString amount = b["remaining_amount"].isDouble()
                             ? QString::number(b["remaining_amount"].toDouble())
                             : missing;
        row(buckets,
            {it.key(), amount,
             f.isDouble() ? QString::number((1 - f.toDouble()) * 100, 'f', 1) + "%" : missing,
             stamp(b["reset_time"]), remaining(b["reset_time"])});
        if (f.isDouble()) {
            auto *progress = new QProgressBar;
            progress->setRange(0, 1000);
            progress->setValue(qRound(f.toDouble() * 1000));
            progress->setFormat(QString::number(f.toDouble() * 100, 'f', 1) + "%");
            buckets->setCellWidget(buckets->rowCount() - 1, 1, progress);
        }
        if (b["disabled"].isBool())
            row(fields, {it.key() + " disabled", b["disabled"].toBool() ? "Yes" : "No"});
        if (b["remaining_amount"].isDouble())
            row(fields, {it.key() + " remaining amount", amount});
    }
    if (quota.isEmpty())
        row(buckets, {"—", missing, "—", "—", "—"});
    for (auto title :
         {"Google profile name", "Profile photo", "Trial or paid status",
          "Current account availability", "Unavailable models", "Model-specific entitlements",
          "Short-term limit", "Weekly limit", "Credit balance", "Credit overage settings",
          "Google request statistics", "Google error statistics", "Request latency"})
        row(fields, {title, missing});
}
void Window::showModels() {
    models->setRowCount(0);
    for (auto item : catalog) {
        auto r = item.toObject();
        QString name = r["name"].toString(), id = r["id"].toString(),
                group = r["provider"].toString("Unspecified");
        if (provider->currentIndex() && group != provider->currentText())
            continue;
        if (!(name + " " + id).contains(search->text(), Qt::CaseInsensitive))
            continue;
        row(models, {name, id, group});
    }
}
void Window::loadModels() {
    discover->setEnabled(false);
    modelStatus->setText("Querying agy models…");
    run({"models", "list", "--json"}, [this](bool ok, const QByteArray &out) {
        discover->setEnabled(true);
        catalog = ok ? QJsonDocument::fromJson(out).array() : QJsonArray();
        catalogLabel->setText(ok ? QString::number(catalog.size()) : "Unavailable");
        showModels();
        modelStatus->setText(ok ? QString("%1 models returned by the official CLI · %2")
                                      .arg(catalog.size())
                                      .arg(QTime::currentTime().toString("HH:mm:ss"))
                                : QString::fromUtf8(out).trimmed());
    });
}
void Window::launchSession(bool resume) {
    QString exe = QCoreApplication::applicationDirPath() + "/agy-proxy";
    for (auto name :
         {"xdg-terminal-exec", "konsole", "kgx", "gnome-terminal", "xfce4-terminal", "xterm"}) {
        auto path = QStandardPaths::findExecutable(name);
        if (path.isEmpty())
            continue;
        QStringList args;
        QString n = name;
        if (n == "kgx" || n == "gnome-terminal")
            args << "--";
        else if (n == "xfce4-terminal")
            args << "-x";
        else if (n != "xdg-terminal-exec")
            args << "-e";
        args << exe << "session";
        if (resume)
            args << "--resume";
        if (QProcess::startDetached(path, args))
            return;
    }
    QMessageBox::information(
        this, "Open Antigravity",
        "In a terminal run agy-proxy session. Use /logout there to change your Google sign-in.");
}
void Window::addAccount() {
    QDialog dialog(this);
    dialog.setWindowTitle("Register account");
    QFormLayout form(&dialog);
    QLineEdit email, label;
    email.setMaxLength(254);
    label.setMaxLength(96);
    form.addRow("Google email", &email);
    form.addRow("Local display name", &label);
    QDialogButtonBox buttons(QDialogButtonBox::Ok | QDialogButtonBox::Cancel);
    form.addRow(&buttons);
    connect(&buttons, &QDialogButtonBox::accepted, &dialog, &QDialog::accept);
    connect(&buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
    if (dialog.exec() != QDialog::Accepted)
        return;
    QStringList args = {"accounts", "add", email.text()};
    if (!label.text().isEmpty())
        args << "--label" << label.text();
    manage(args);
}
void Window::removeAccount() {
    if (!accounts->currentItem())
        return;
    if (QMessageBox::question(
            this, "Remove registration",
            "Delete this registration and its cached observations from AGY-Proxy?") !=
        QMessageBox::Yes)
        return;
    manage({"accounts", "remove", accounts->currentItem()->data(Qt::UserRole).toString()});
}
void Window::openPage(int index) {
    pages->setCurrentIndex(index);
    if (index == 4)
        syncService();
}
void Window::syncService() {
    auto *proc = new QProcess(this);
    login->setEnabled(false);
    connect(proc, &QProcess::finished, this, [this, proc](int, QProcess::ExitStatus) {
        auto result = proc->readAllStandardOutput().trimmed();
        QSignalBlocker block(login);
        login->setChecked(result == "enabled");
        login->setEnabled(result == "enabled" || result == "disabled");
        settingsStatus->setText(login->isEnabled()
                                    ? "Systemd user service available."
                                    : "Systemd user service unavailable in this session.");
        proc->deleteLater();
    });
    connect(proc, &QProcess::errorOccurred, this, [this, proc](auto e) {
        if (e == QProcess::FailedToStart) {
            settingsStatus->setText("systemctl unavailable.");
            proc->deleteLater();
        }
    });
    proc->start("/usr/bin/systemctl", {"--user", "is-enabled", "agy-proxy.service"});
}
void Window::setLogin(bool enable) {
    login->setEnabled(false);
    auto *p = new QProcess(this);
    connect(p, &QProcess::finished, this, [this, p](int code, QProcess::ExitStatus) {
        if (code)
            QMessageBox::warning(this, "Login service", "systemctl could not change this service.");
        p->deleteLater();
        syncService();
    });
    p->start("/usr/bin/systemctl", {"--user", enable ? "enable" : "disable", "agy-proxy.service"});
}
void Window::setTheme(const QString &choice) {
    bool dark = choice == "dark" ||
                (choice == "system" && qApp->palette().color(QPalette::Window).lightness() < 128);
    QString tag = dark ? "dark" : "light";
    if (tag == currentTheme)
        return;
    currentTheme = tag;
    QString background = dark ? "#282f2e" : "#f6f5ed", panel = dark ? "#323b37" : "#fffef7",
            rail = dark ? "#212925" : "#e9ece1", fg = dark ? "#e6e7d8" : "#2f3a31",
            muted = dark ? "#b3beb1" : "#535f54", line = dark ? "#4a554c" : "#c6cdc0",
            accent = dark ? "#adca98" : "#406848", selected = dark ? "#3c4d40" : "#d5e4cf";
    setStyleSheet(QString(R"(
QMainWindow,QStackedWidget,QDialog {background:%1;}
QWidget {color:%2;font-size:14px;}
QFrame#rail {background:%3;border-right:1px solid %4;}
QLabel#brand {font-size:23px;font-weight:700;color:%5;padding-left:6px;}
QLabel#heading {font-size:31px;font-weight:650;}
QLabel#section {font-size:18px;font-weight:600;margin-top:8px;}
QLabel#metric {font-size:21px;font-weight:600;}
QLabel#caption {color:%6;}
QLabel#notice {background:%7;padding:8px 14px;}
QFrame#card {background:%8;border:1px solid %4;border-radius:8px;}
QListWidget,QTableWidget,QLineEdit,QComboBox {background:%8;alternate-background-color:%1;selection-background-color:%7;selection-color:%2;border:1px solid %4;border-radius:5px;}
QListWidget#navigation {background:transparent;border:0;}
QListWidget#navigation::item {padding:10px;border-radius:5px;}
QListWidget#navigation::item:selected {background:%7;color:%2;}
QTableWidget::item,QListWidget::item {padding:4px;}
QHeaderView::section {background:%3;color:%6;border:0;padding:6px;text-align:left;}
QPushButton,QComboBox,QLineEdit {padding:6px 10px;}
QPushButton {background:%8;color:%2;border:1px solid %4;border-radius:5px;}
QPushButton:hover {background:%7;}
QPushButton#primary {background:%5;color:%9;border-color:%5;}
QPushButton:disabled {color:%6;}
QProgressBar {text-align:center;border:1px solid %4;border-radius:3px;}
QProgressBar::chunk {background:%7;}
)")
                      .arg(background, fg, rail, line, accent, muted, selected, panel,
                           dark ? "#1c3020" : "#ffffff"));
}
void Window::modelDetail() {
    int idx = models->currentRow();
    if (idx < 0 || !models->item(idx, 1)) {
        detailLabel->setText("Select a model for details.");
        return;
    }
    auto state = data["state"].toObject();
    auto selected = state["accounts"]
                        .toObject()[state["last_identity"].toString()]
                        .toObject()["last"]
                        .toObject()["report"]
                        .toObject()["model"]
                        .toObject();
    bool match = selected["id"].toString() == models->item(idx, 1)->text() ||
                 selected["display_name"].toString() == models->item(idx, 0)->text();
    detailLabel->setText(
        QString("Available at last catalog query · Observed effort: %1\nSubscription requirements, "
                "capabilities, model quota, reset and service status: %2")
            .arg(match ? value(selected["effort"]) : missing, missing));
}
void Window::nativeUsage() {
    run({"quota", "--native"}, [this](bool ok, const QByteArray &out) {
        if (!ok) {
            QMessageBox::information(this, "Current usage", QString::fromUtf8(out).trimmed());
            return;
        }
        auto *dialog = new QDialog(this);
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        dialog->setWindowTitle("Current usage · Official Antigravity CLI");
        dialog->resize(720, 480);
        auto *layout = new QVBoxLayout(dialog);
        auto *report = new QPlainTextEdit(dialog);
        report->setReadOnly(true);
        report->setPlainText(QString::fromUtf8(out));
        layout->addWidget(report);
        dialog->show();
    });
}
void Window::closeEvent(QCloseEvent *event) {
    if (tray->isVisible() && QSystemTrayIcon::isSystemTrayAvailable()) {
        hide();
        event->ignore();
    } else
        QMainWindow::closeEvent(event);
}

Window::~Window() {
    // QProcess can emit finished during destruction. Disconnect before the
    // widget tree releases the controls captured by completion handlers.
    for (auto *child : findChildren<QObject *>())
        QObject::disconnect(child, nullptr, this, nullptr);
    for (auto *process : findChildren<QProcess *>()) {
        if (process->state() != QProcess::NotRunning) {
            process->kill();
            process->waitForFinished(1000);
        }
    }
}
