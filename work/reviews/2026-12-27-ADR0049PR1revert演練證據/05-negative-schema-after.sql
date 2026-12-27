CREATE TABLE playbook_batches (
        symbol TEXT NOT NULL,
        batch_no INTEGER NOT NULL,
        status TEXT NOT NULL,
        entry_date TEXT,
        cost TEXT,
        shares INTEGER NOT NULL DEFAULT 0,
        remaining_shares INTEGER NOT NULL DEFAULT 0,
        peak_close TEXT,
        p1_done INTEGER NOT NULL DEFAULT 0,
        p2_done INTEGER NOT NULL DEFAULT 0,
        p3_last_date TEXT,
        trailing_active INTEGER NOT NULL DEFAULT 0,
        defer_count INTEGER NOT NULL DEFAULT 0,
        missed_count INTEGER NOT NULL DEFAULT 0,
        scheduled_date TEXT,
        updated_at TEXT NOT NULL, entry_before_exit_on TEXT,
        PRIMARY KEY (symbol, batch_no)
    );
CREATE TABLE playbook_blacklist (
        symbol TEXT PRIMARY KEY,
        triggered_on TEXT NOT NULL,
        until TEXT NOT NULL,
        rule_id TEXT NOT NULL
    );
CREATE TABLE playbook_directives (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        rules_version INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        batch_no INTEGER,
        action TEXT NOT NULL,
        shares INTEGER NOT NULL,
        rule_id TEXT NOT NULL,
        rule_summary TEXT NOT NULL,
        data_date TEXT NOT NULL,
        execution_date TEXT NOT NULL,
        reference_price TEXT,
        limit_low TEXT,
        limit_high TEXT,
        limit_note TEXT NOT NULL DEFAULT '',
        data_status TEXT NOT NULL,
        source TEXT NOT NULL,
        data_reason TEXT,
        status TEXT NOT NULL,
        settled INTEGER NOT NULL DEFAULT 0,
        settled_at TEXT,
        settled_open_price TEXT
    , exit_stamped_on TEXT);
CREATE TABLE playbook_evaluation_marks (
        kind TEXT NOT NULL,
        subject TEXT NOT NULL,
        execution_date TEXT NOT NULL,
        data_date TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
CREATE TABLE playbook_fill_moves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        directive_id INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        batch_no INTEGER,
        shares_moved INTEGER NOT NULL,
        price TEXT NOT NULL,
        source TEXT NOT NULL
            CHECK (source IN ('settle', 'repair')),
        created_at TEXT NOT NULL,
        CHECK ((batch_no IS NULL AND shares_moved = 0)
            OR (batch_no IS NOT NULL AND shares_moved > 0))
    );
CREATE TABLE playbook_rule_params (
        version INTEGER PRIMARY KEY,
        payload TEXT NOT NULL,
        submitted_at TEXT NOT NULL,
        effective_date TEXT NOT NULL,
        status TEXT NOT NULL
    );
CREATE TABLE playbook_schedule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT NOT NULL,
        batch_no INTEGER,
        scheduled_date TEXT NOT NULL,
        defer_count INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL,
        rule_id TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
CREATE TABLE playbook_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
CREATE TABLE playbook_symbols (
        symbol TEXT PRIMARY KEY,
        paused INTEGER NOT NULL DEFAULT 0,
        paused_since TEXT,
        high_volatility INTEGER NOT NULL DEFAULT 0
    );
CREATE TABLE sqlite_sequence(name,seq);
