"""Local store of normalized transfers.

Until now every command re-fetched from the network, so looking at the same
case from a second angle meant paying for the whole traversal again — and the
depth of an investigation was capped by how much could be held in memory during
one run.

This keeps what was already fetched in SQLite, in the same normalized shape the
rest of the tool uses. Three things follow from that:

  * re-analysis is instant and works with the network unplugged;
  * a trace can be resumed or extended instead of restarted;
  * addresses can be queried *across* each other in SQL, which is what a
    multi-address case needs — the merging we previously did by hand.

Rows are deduplicated by content, so fetching the same transaction from both
ends of it stores one copy.
"""
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from chainrecon import config

DB_PATH: Path = config.DATA_DIR / "transfers.sqlite"

# how long stored data is considered current before we go back to the network
DEFAULT_MAX_AGE = 24 * 3600


# Tornado Cash pool events and depositors (spec tornado-linking). Laid out for size
# (shrink-tornado-tables): no commitment or nullifier hash (nothing reads it); the key
# (chain, tx, log_index) also serves lookups by transaction; only withdrawals have a
# recipient, so only they are indexed; senders are keyed by their transaction alone.
# {events} and {senders} are the table names (the version-14 upgrade builds them aside).
_TORNADO_TABLES = """
        CREATE TABLE IF NOT EXISTS {events} (
            chain      TEXT NOT NULL,
            pool       TEXT NOT NULL,
            kind       TEXT NOT NULL,          -- 'deposit' | 'withdrawal'
            block      INTEGER NOT NULL,
            time       INTEGER,
            tx         TEXT NOT NULL,
            log_index  INTEGER NOT NULL,
            recipient  TEXT,                   -- withdrawals: the 'to' of the event
            relayer    TEXT,                   -- withdrawals: '' when none
            fee        TEXT,                   -- withdrawals: wei, as text
            gas_price  TEXT,                   -- wei, as text (the effective price)
            PRIMARY KEY (chain, tx, log_index)
        );
        CREATE TABLE IF NOT EXISTS {senders} (
            chain   TEXT NOT NULL,
            tx      TEXT NOT NULL,
            sender  TEXT NOT NULL,
            block   INTEGER,
            via     TEXT,                      -- the contract the transaction called
            PRIMARY KEY (chain, tx)
        ) WITHOUT ROWID;
"""
_TORNADO_INDEXES = """
        CREATE INDEX IF NOT EXISTS ix_tornado_events ON tornado_events(chain, pool, kind, block);
        CREATE INDEX IF NOT EXISTS ix_tornado_recipient ON tornado_events(chain, recipient)
            WHERE kind='withdrawal';
        CREATE INDEX IF NOT EXISTS ix_tornado_sender ON tornado_senders(chain, sender);
"""


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""
        CREATE TABLE IF NOT EXISTS transfers (
            id        TEXT PRIMARY KEY,
            chain     TEXT NOT NULL,
            tx_hash   TEXT,
            from_addr TEXT,
            to_addr   TEXT,
            value     REAL,
            symbol    TEXT,
            contract  TEXT,
            ts        INTEGER,
            fee_share REAL
        );
        CREATE INDEX IF NOT EXISTS ix_to   ON transfers(chain, to_addr);
        CREATE INDEX IF NOT EXISTS ix_from ON transfers(chain, from_addr);
        CREATE INDEX IF NOT EXISTS ix_ts   ON transfers(ts);

        CREATE TABLE IF NOT EXISTS fetched (
            chain      TEXT NOT NULL,
            address    TEXT NOT NULL,
            asset      TEXT NOT NULL DEFAULT '',
            fetched_at INTEGER,
            rows       INTEGER,
            complete   INTEGER,
            PRIMARY KEY (chain, address, asset)
        );

        -- a dead end (Lightning channel, swap lock) is a fact about one address,
        -- not about a row: the row A->X is shared by A and X, so a mark in the
        -- row would show on A too and be wiped when A is fetched again
        CREATE TABLE IF NOT EXISTS deadends (
            chain      TEXT NOT NULL,
            address    TEXT NOT NULL,
            method     TEXT NOT NULL,
            confidence TEXT,
            PRIMARY KEY (chain, address)
        );

        -- THORChain deposits and payouts recognised from a Bitcoin-like transaction's
        -- OP_RETURN memo when its history was read (spec thorchain-swaps): a fact
        -- about the transaction, so stored rows find it again under --offline
        CREATE TABLE IF NOT EXISTS thorchain_marks (
            chain   TEXT NOT NULL,
            tx_hash TEXT NOT NULL,
            kind    TEXT NOT NULL,             -- deposit | payout | other
            PRIMARY KEY (chain, tx_hash)
        ) WITHOUT ROWID;

        -- THORChain and MAYAChain swaps as their Midgard returned them, one row per
        -- inbound or outbound hash (upper-case, no 0x); success/refund are final,
        -- pending is asked again; `protocol` (added in version 17) says whose record
        CREATE TABLE IF NOT EXISTS thorchain_swaps (
            txid       TEXT PRIMARY KEY,
            status     TEXT,
            fetched_at INTEGER,
            payload    TEXT
        ) WITHOUT ROWID;

        -- Chainflip swaps as its status API returned them, trimmed (add-chainflip-swaps
        -- decision 6), under the deposit hash looked up (0x on EVM, bare hex elsewhere)
        -- or the swap / channel id asked; only final states are kept (version 18)
        CREATE TABLE IF NOT EXISTS chainflip_swaps (
            deposit_hash TEXT PRIMARY KEY,
            swap_id      TEXT,
            state        TEXT,
            answer       TEXT,
            fetched_at   INTEGER
        ) WITHOUT ROWID;

        -- Axelar legs (spec axelar-bridge, version 25): what one transaction to or from
        -- an Axelar address names for one traced address, as decoded (JSON, untrusted
        -- text already cut); kind `none` when the transaction is no Axelar transfer, so
        -- it is not read again
        CREATE TABLE IF NOT EXISTS axelar_links (
            chain      TEXT NOT NULL,
            tx_hash    TEXT NOT NULL,
            address    TEXT NOT NULL,
            kind       TEXT NOT NULL,          -- out | in | payout | message | call | none
            payload    TEXT,
            fetched_at INTEGER,
            PRIMARY KEY (chain, tx_hash, address)
        ) WITHOUT ROWID;

        -- XRPL EVM's Cosmos side (spec xrplevm-cosmos-side, version 26): the rows one
        -- Cosmos transaction gives one account (JSON: rows with their IBC details, pending
        -- count), so a later read asks only newer pages and the trace finds a leg's
        -- channel and chain again; cosmos_reads says how the last read of an account went
        CREATE TABLE IF NOT EXISTS cosmos_txs (
            chain      TEXT NOT NULL,
            address    TEXT NOT NULL,
            tx_hash    TEXT NOT NULL,
            height     INTEGER,
            payload    TEXT,
            fetched_at INTEGER,
            PRIMARY KEY (chain, address, tx_hash)
        ) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS cosmos_reads (
            chain      TEXT NOT NULL,
            address    TEXT NOT NULL,
            state      TEXT NOT NULL,          -- read | cut | failed
            detail     TEXT,
            fetched_at INTEGER,
            PRIMARY KEY (chain, address)
        ) WITHOUT ROWID;
        -- XRPL EVM block events (add-xrpl-evm-block-payouts, version 28): the rows one
        -- block's end events give one account (JSON, an empty list too, so a block is
        -- read once); cosmos_block_reads says how the last block read went
        CREATE TABLE IF NOT EXISTS cosmos_blocks (
            chain      TEXT NOT NULL,
            address    TEXT NOT NULL,
            height     INTEGER NOT NULL,
            payload    TEXT,
            fetched_at INTEGER,
            PRIMARY KEY (chain, address, height)
        ) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS cosmos_block_reads (
            chain      TEXT NOT NULL,
            address    TEXT NOT NULL,
            state      TEXT NOT NULL,          -- read | cut | failed
            detail     TEXT,
            fetched_at INTEGER,
            PRIMARY KEY (chain, address)
        ) WITHOUT ROWID;

        -- Axelarscan's record of an Axelar leg (spec axelar-bridge, version 29): one row
        -- per looked-up transaction (JSON record, untrusted text already cut, or {} when
        -- Axelarscan holds no message); arrived and failed are final, pending and
        -- notfound are asked again after an hour
        CREATE TABLE IF NOT EXISTS axelarscan_messages (
            chain      TEXT NOT NULL,
            tx_hash    TEXT NOT NULL,
            state      TEXT NOT NULL,          -- arrived | failed | pending | notfound
            payload    TEXT,
            fetched_at INTEGER,
            PRIMARY KEY (chain, tx_hash)
        ) WITHOUT ROWID;

        -- heuristic address clusters (spec address-clusters): never labels, kept so a
        -- cluster is grown from where it stopped instead of recomputed
        CREATE TABLE IF NOT EXISTS clusters (
            id                INTEGER PRIMARY KEY,
            chain             TEXT NOT NULL,
            method            TEXT NOT NULL,
            seed              TEXT NOT NULL,
            created_at        INTEGER,
            updated_at        INTEGER,
            params            TEXT,
            complete          INTEGER,
            stop_reason       TEXT,
            confidence        TEXT,
            confidence_reason TEXT,
            coinjoins_skipped INTEGER DEFAULT 0,
            wide_links        INTEGER DEFAULT 0,
            seed_entity       TEXT,
            seeds             TEXT,
            meets             TEXT
        );
        CREATE TABLE IF NOT EXISTS cluster_members (
            chain        TEXT NOT NULL,
            method       TEXT NOT NULL,
            address      TEXT NOT NULL,
            cluster_id   INTEGER NOT NULL,
            distance     INTEGER,
            via_tx       TEXT,
            links        INTEGER DEFAULT 0,
            wide         INTEGER DEFAULT 0,
            read_at      INTEGER,
            cut          INTEGER DEFAULT 0,
            not_expanded TEXT,
            PRIMARY KEY (chain, method, address)
        );
        CREATE INDEX IF NOT EXISTS ix_cluster_members ON cluster_members(cluster_id, distance);

        -- a token's name and the indexer's scam flag, once per contract (keep-token-names):
        -- a name belongs to the contract, so one read fills it for every stored row of it
        CREATE TABLE IF NOT EXISTS token_meta (
            chain    TEXT NOT NULL,
            contract TEXT NOT NULL,            -- lower-case, as matched against transfers.contract
            name     TEXT,                     -- as the source gave it (untrusted), at most NAME_MAX
            flagged  INTEGER,                  -- 1/0 from a source that flags (TON); NULL: never said
            seen_at  INTEGER,
            PRIMARY KEY (chain, contract)
        ) WITHOUT ROWID;
""" + _TORNADO_TABLES.format(events="tornado_events", senders="tornado_senders") + """
        CREATE TABLE IF NOT EXISTS tornado_sync (
            chain      TEXT NOT NULL,
            source     TEXT NOT NULL,          -- a pool (events) or a contract (senders)
            stream     TEXT NOT NULL,          -- 'events' | 'senders'
            last_block INTEGER NOT NULL,
            updated    INTEGER,
            PRIMARY KEY (chain, source, stream)
        );
    """)
    if c.execute("PRAGMA user_version").fetchone()[0] < 1:
        # 0.12.0 stored a TON transfer once per side (two transaction hashes),
        # so a history fetched from both ends counted it twice. Refetch TON.
        c.execute("DELETE FROM transfers WHERE chain='ton'")
        c.execute("DELETE FROM fetched WHERE chain='ton'")
        c.execute("PRAGMA user_version=1")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 2:
        # 0.14: transfer comments — on TON an exchange deposit's memo names the account
        cols = [r[1] for r in c.execute("PRAGMA table_info(transfers)")]
        if "memo" not in cols:
            c.execute("ALTER TABLE transfers ADD COLUMN memo TEXT")
        # TON rows stored before had their memos dropped: read them again
        c.execute("DELETE FROM transfers WHERE chain='ton'")
        c.execute("DELETE FROM fetched WHERE chain='ton'")
        c.execute("PRAGMA user_version=2")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 3:
        # 0.15: TON rows say whether they are contract plumbing or a note
        cols = [r[1] for r in c.execute("PRAGMA table_info(transfers)")]
        if "kind" not in cols:
            c.execute("ALTER TABLE transfers ADD COLUMN kind TEXT")
        c.execute("DELETE FROM transfers WHERE chain='ton'")
        c.execute("DELETE FROM fetched WHERE chain='ton'")
        c.execute("PRAGMA user_version=3")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 4:
        # 0.19: EVM native history now includes internal transactions — read it again
        evm = tuple(config.CHAINS)
        marks = ",".join("?" * len(evm))
        c.execute(f"DELETE FROM transfers WHERE chain IN ({marks}) AND (contract IS NULL OR contract='')", evm)
        c.execute(f"DELETE FROM fetched WHERE chain IN ({marks}) AND asset=''", evm)
        c.execute("PRAGMA user_version=4")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 5:
        # 0.20: remember which EVM transfers were internal (sent by a contract) — gas-funding
        # clustering must not link wallets a contract paid; read EVM native history again
        cols = [r[1] for r in c.execute("PRAGMA table_info(transfers)")]
        if "internal" not in cols:
            c.execute("ALTER TABLE transfers ADD COLUMN internal INTEGER")
        evm = tuple(config.CHAINS)
        marks = ",".join("?" * len(evm))
        c.execute(f"DELETE FROM transfers WHERE chain IN ({marks}) AND (contract IS NULL OR contract='')", evm)
        c.execute(f"DELETE FROM fetched WHERE chain IN ({marks}) AND asset=''", evm)
        c.execute("PRAGMA user_version=5")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 6:
        # 0.21: Solana history skipped every version-1 transaction — read it again
        c.execute("DELETE FROM transfers WHERE chain='sol'")
        c.execute("DELETE FROM fetched WHERE chain='sol'")
        c.execute("PRAGMA user_version=6")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 7:
        # 0.31: equal outputs to one recipient in one Bitcoin transaction were
        # identical rows, and only one was kept; they are one summed row now
        c.execute("DELETE FROM transfers WHERE chain='btc'")
        c.execute("DELETE FROM fetched WHERE chain='btc'")
        c.execute("PRAGMA user_version=7")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 8:
        # CoinJoin rounds on Bitcoin are marked (spec coinjoin-detection): rows stored
        # before carry no mark, so the Bitcoin history is read again
        cols = [r[1] for r in c.execute("PRAGMA table_info(transfers)")]
        for col, typ in (("coinjoin", "TEXT"), ("confidence", "TEXT"), ("denomination", "INTEGER")):
            if col not in cols:
                c.execute(f"ALTER TABLE transfers ADD COLUMN {col} {typ}")
        c.execute("DELETE FROM transfers WHERE chain='btc'")
        c.execute("DELETE FROM fetched WHERE chain='btc'")
        c.execute("PRAGMA user_version=8")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 9:
        # Lightning channels and swap locks end a Bitcoin trail (spec trace-dead-ends):
        # rows stored before were never checked, so the Bitcoin history is read again
        c.execute("DELETE FROM transfers WHERE chain='btc'")
        c.execute("DELETE FROM fetched WHERE chain='btc'")
        c.execute("PRAGMA user_version=9")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 10:
        # EVM native histories page back past dust (spec evm-history-paging): a read
        # records the blocks it covered, its pages and whether it was cut. Old records
        # keep NULLs: no block info, read from scratch when stale, no cut note.
        _add_history_columns(c)
        c.execute("PRAGMA user_version=10")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 11:
        # native Tron histories page back past contract calls (spec tron-native-history):
        # a read records how many transactions moved no TRX. Old records keep NULL.
        _add_history_columns(c)
        c.execute("PRAGMA user_version=11")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 12:
        # stale Tron records are extended by time (add-tron-incremental-reads): a read
        # records its newest item. Old records keep NULL: read from the top when stale.
        _add_history_columns(c)
        c.execute("PRAGMA user_version=12")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 13:
        # a custodial mixer's cluster grown from its published addresses
        # (add-custodial-mixers decision 5): the mixer and its seeds; and where growth met
        # a mixer's cluster it may not take in (decision 6). Old clusters keep NULL.
        cols = [r[1] for r in c.execute("PRAGMA table_info(clusters)")]
        for col in ("seed_entity", "seeds", "meets"):
            if col not in cols:
                c.execute(f"ALTER TABLE clusters ADD COLUMN {col} TEXT")
        c.execute("PRAGMA user_version=13")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 14:
        _tornado_compact(c)
    if c.execute("PRAGMA user_version").fetchone()[0] < 15:
        # token names and scam flags are kept (keep-token-names decision 4): rows stored
        # before have none. Nothing is deleted; every token history is made stale and
        # read from the top on its next online read, which fills token_meta.
        _add_history_columns(c)        # a store some test or tool built by hand may lack them
        c.execute("UPDATE fetched SET fetched_at=0, newest_block=NULL, newest_ts=NULL WHERE asset!=''")
        c.execute("PRAGMA user_version=15")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 16:
        # THORChain memos are marked when a Bitcoin-like history is read (add-thorchain-swaps
        # decision 2); histories stored before carry none. Nothing is deleted: they are made
        # stale, so the next online read marks them; offline, fetched_at=0 says they predate it.
        c.execute("UPDATE fetched SET fetched_at=0 WHERE asset='' AND chain IN ('btc','ltc','doge')")
        c.execute("PRAGMA user_version=16")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 17:
        # MAYAChain swaps share the table (add-mayachain-swaps decision 5); rows stored
        # before are THORChain's, which the column's default says
        _add_swap_protocol(c)
        c.execute("PRAGMA user_version=17")
        c.commit()
    else:
        _add_swap_protocol(c)          # a store some test or tool built by hand may lack it
    if c.execute("PRAGMA user_version").fetchone()[0] < 18:
        # Chainflip (add-chainflip-swaps): the chainflip_swaps table is created above; Bitcoin
        # vault swaps are marked when a history is read, so stored Bitcoin histories are made
        # stale (nothing deleted) and the next online read marks them
        c.execute("UPDATE fetched SET fetched_at=0 WHERE asset='' AND chain='btc'")
        c.execute("PRAGMA user_version=18")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 19:
        # Coinbase transactions on Bitcoin (spec mining-pools): rows stored before
        # never held block rewards, so the Bitcoin history is read again
        cols = [r[1] for r in c.execute("PRAGMA table_info(transfers)")]
        if "pool" not in cols:
            c.execute("ALTER TABLE transfers ADD COLUMN pool TEXT")
        c.execute("DELETE FROM transfers WHERE chain='btc'")
        c.execute("DELETE FROM fetched WHERE chain='btc'")
        c.execute("PRAGMA user_version=19")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 20:
        # XRP Ledger (add-xrp-chain): destination and source tags, partial payments and
        # what a cross-currency payment delivered. Only XRP rows use them; no other
        # chain's rows are touched.
        cols = [r[1] for r in c.execute("PRAGMA table_info(transfers)")]
        for col, typ in (("dest_tag", "INTEGER"), ("source_tag", "INTEGER"),
                         ("partial", "INTEGER"), ("delivered", "TEXT")):
            if col not in cols:
                c.execute(f"ALTER TABLE transfers ADD COLUMN {col} {typ}")
        c.execute("PRAGMA user_version=20")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 21:
        # Inputs and outputs without an address (fix-addressless-scripts): rows stored
        # before left them out, so UTXO histories are read again (spec script-outputs)
        c.execute("DELETE FROM transfers WHERE chain IN ('btc','ltc','bch','doge')")
        c.execute("DELETE FROM fetched WHERE chain IN ('btc','ltc','bch','doge')")
        c.execute("PRAGMA user_version=21")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 22:
        # Coinbase rows on Litecoin, Dogecoin and Bitcoin Cash (add-utxo-block-rewards):
        # rows stored before never held block rewards, so those histories are read
        # again; Bitcoin has had them since version 19 and is kept
        c.execute("DELETE FROM transfers WHERE chain IN ('ltc','bch','doge')")
        c.execute("DELETE FROM fetched WHERE chain IN ('ltc','bch','doge')")
        c.execute("PRAGMA user_version=22")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 23:
        # THORChain memos on Tron and Solana (add-thorchain-tron-solana): native Tron rows
        # and Solana rows stored before carry no memo and no mark, so they are read again;
        # Tron TRC-20 rows are kept (their marks come with the native read)
        c.execute("DELETE FROM transfers WHERE chain='tron' AND (contract IS NULL OR contract='')")
        c.execute("DELETE FROM fetched WHERE chain='tron' AND asset=''")
        c.execute("DELETE FROM transfers WHERE chain='sol'")
        c.execute("DELETE FROM fetched WHERE chain='sol'")
        c.execute("PRAGMA user_version=23")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 24:
        # CashFusion and equal-output rounds on Bitcoin Cash (add-cashfusion-detection):
        # rows stored before carry no CoinJoin mark, so they are read again; common-input
        # clusters may hold members linked through a round, so they are dropped and a
        # later `cluster` run rebuilds them (seeded mixer clusters are kept)
        c.execute("DELETE FROM transfers WHERE chain='bch'")
        c.execute("DELETE FROM fetched WHERE chain='bch'")
        gone = "SELECT id FROM clusters WHERE chain='bch' AND method='common-input' AND seed_entity IS NULL"
        c.execute(f"DELETE FROM cluster_members WHERE cluster_id IN ({gone})")
        c.execute(f"DELETE FROM clusters WHERE id IN ({gone})")
        c.execute("PRAGMA user_version=24")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 25:
        # Axelar legs (add-xrpl-evm-axelar decision 11): a new table only, no history is
        # read again
        c.execute("PRAGMA user_version=25")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 26:
        # XRPL EVM's Cosmos side (add-xrpl-evm-cosmos-side decision 9): new tables only;
        # stored XRPL EVM histories lack the Cosmos-side rows, so their fetch records are
        # dropped and the next read takes them in (the EVM rows stay stored)
        c.execute("DELETE FROM fetched WHERE chain='xrplevm'")
        c.execute("PRAGMA user_version=26")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 27:
        # staking rows (add-xrpl-evm-staking-rows decision 7): stored Cosmos-side reads
        # lack reward rows and may hold older-type EVM transactions as rows, so they are
        # dropped with their rows in `transfers` (hashes without 0x) and the next read
        # takes the Cosmos side in again; EVM rows stay
        c.execute("DELETE FROM cosmos_txs WHERE chain='xrplevm'")
        c.execute("DELETE FROM cosmos_reads WHERE chain='xrplevm'")
        c.execute("DELETE FROM transfers WHERE chain='xrplevm' AND tx_hash NOT LIKE '0x%'")
        c.execute("DELETE FROM fetched WHERE chain='xrplevm'")
        c.execute("PRAGMA user_version=27")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 28:
        # block events (add-xrpl-evm-block-payouts decision 7): new tables; a stored
        # XRPL EVM history is served from the store while fresh and would never get its
        # block read, so its fetch records are dropped (rows stay) and the next read
        # takes the block events in
        c.execute("DELETE FROM fetched WHERE chain='xrplevm'")
        c.execute("PRAGMA user_version=28")
        c.commit()
    if c.execute("PRAGMA user_version").fetchone()[0] < 29:
        # Axelarscan's record (add-axelarscan-legs decision 6): a new table only
        c.execute("PRAGMA user_version=29")
        c.commit()
    c.executescript(_TORNADO_INDEXES)
    return c


def _add_swap_protocol(c: sqlite3.Connection) -> None:
    cols = [r[1] for r in c.execute("PRAGMA table_info(thorchain_swaps)")]
    if "protocol" not in cols:
        c.execute("ALTER TABLE thorchain_swaps ADD COLUMN protocol TEXT NOT NULL DEFAULT 'thorchain'")


# The version-14 upgrade (shrink-tornado-tables decision 5): the Tornado tables as
# laid out before are rebuilt from their own rows, in one transaction, then the file
# is compacted once. No network; the sync cursors (tornado_sync) are not touched.
_TORNADO_V14_COPY = (
    "INSERT INTO tornado_events_v14(chain, pool, kind, block, time, tx, log_index, recipient, relayer, fee, "
    "gas_price) SELECT chain, pool, kind, block, time, tx, log_index, recipient, relayer, fee, gas_price "
    "FROM tornado_events",
    "INSERT OR IGNORE INTO tornado_senders_v14(chain, tx, sender, block, via) "
    "SELECT chain, tx, sender, block, via FROM tornado_senders",
    "DROP TABLE tornado_events",
    "DROP TABLE tornado_senders",
    "ALTER TABLE tornado_events_v14 RENAME TO tornado_events",
    "ALTER TABLE tornado_senders_v14 RENAME TO tornado_senders",
)


def _tornado_compact(c: sqlite3.Connection) -> None:
    cols = [r[1] for r in c.execute("PRAGMA table_info(tornado_events)")]
    if "note" not in cols:                       # created in the new layout: nothing to rebuild
        c.execute("PRAGMA user_version=14")
        c.commit()
        return
    rows = c.execute("SELECT COUNT(*) FROM tornado_events").fetchone()[0] + \
        c.execute("SELECT COUNT(*) FROM tornado_senders").fetchone()[0]
    if rows:
        print(f"compacting the stored Tornado Cash tables ({rows:,} rows, once; this takes a few seconds)…",
              file=sys.stderr, flush=True)
    c.commit()
    try:
        c.execute("BEGIN")
        for stmt in _TORNADO_TABLES.format(events="tornado_events_v14", senders="tornado_senders_v14") \
                .split(";")[:-1] + list(_TORNADO_V14_COPY):
            c.execute(stmt)
        c.execute("PRAGMA user_version=14")
        c.commit()
    except Exception:
        c.rollback()
        raise
    if rows:
        try:
            c.execute("VACUUM")
        except sqlite3.Error as e:              # e.g. no room for the copy: correct, just not smaller
            print(f"could not compact transfers.sqlite ({e}); the data is intact", file=sys.stderr)


# a stored token name is cut to this many characters (keep-token-names decision 2)
NAME_MAX = 1000


def _token_meta(rows: List[dict]) -> Dict[str, tuple]:
    """Per lower-case contract: (name or None, flag 1/0 or None when the source never flags).
    The first non-empty name of the batch wins; Solana's old "spl" placeholder is skipped."""
    out: Dict[str, tuple] = {}
    for r in rows:
        con = (r.get("contract") or "").lower()
        if not con or con == "spl":
            continue
        name = (r.get("name") or "")[:NAME_MAX] or None
        flag = (1 if r["flagged"] else 0) if "flagged" in r else None
        old = out.get(con, (None, None))
        out[con] = (old[0] or name, flag if flag is not None else old[1])
    return {k: v for k, v in out.items() if v != (None, None)}


_TOKEN_META_UPSERT = (
    "INSERT INTO token_meta(chain, contract, name, flagged, seen_at) VALUES (?,?,?,?,?) "
    "ON CONFLICT(chain, contract) DO UPDATE SET "
    "name = COALESCE(excluded.name, token_meta.name), "          # an empty name never erases one
    "flagged = COALESCE(excluded.flagged, token_meta.flagged), "  # only a flagging source says
    "seen_at = excluded.seen_at")


# what a paged read covered (chains.History), kept beside the fetch record
HISTORY_COLUMNS = ("newest_block", "oldest_block", "pages", "cut", "dust", "oldest_ts", "calls",
                   "newest_ts")


def _add_history_columns(c: sqlite3.Connection) -> None:
    cols = [r[1] for r in c.execute("PRAGMA table_info(fetched)")]
    for col in HISTORY_COLUMNS:
        if col not in cols:
            c.execute(f"ALTER TABLE fetched ADD COLUMN {col} INTEGER")


def _row_id(chain: str, r: dict) -> str:
    """Content hash — the same transfer seen from either side stores once."""
    if r.get("msg_hash"):
        # TON: sender and receiver each have their own transaction for one transfer
        key = "|".join([chain, "msg", str(r["msg_hash"]), str(r.get("symbol", ""))])
        return hashlib.sha1(key.encode()).hexdigest()
    key = "|".join([
        chain, str(r.get("hash", "")), str(r.get("from", "")), str(r.get("to", "")),
        str(r.get("symbol", "")), f"{float(r.get('value', 0)):.12f}",
    ])
    return hashlib.sha1(key.encode()).hexdigest()


def _history_values(history: Any) -> Dict[str, Any]:
    """The History record (or its dict) as column values; None when there is none."""
    if history is None:
        return {}
    h = history if isinstance(history, dict) else history.as_dict()
    out = {col: h.get(col) for col in HISTORY_COLUMNS}
    out["cut"] = None if h.get("cut") is None else int(bool(h["cut"]))
    return out


def save(chain: str, address: str, rows: List[dict], asset_key: str = "",
         complete: bool = True, history: Any = None) -> int:
    """Persist transfers and note that this address was fetched.

    `history` is what a paged read covered (`chains.History`, or its dict):
    its blocks, pages and cut are kept with the fetch record, and its `complete`
    decides — a history is complete only when every list ended on a short page."""
    hv = _history_values(history)
    count = len(rows)
    if history is not None:
        h = history if isinstance(history, dict) else history.as_dict()
        complete = bool(h.get("complete"))
        if h.get("rows") is not None:
            count = int(h["rows"])      # what the read covered (an increment's when cut)
    c = _conn()
    try:
        c.executemany(
            "INSERT OR REPLACE INTO transfers"
            "(id,chain,tx_hash,from_addr,to_addr,value,symbol,contract,ts,fee_share,memo,kind,internal,"
            "coinjoin,confidence,denomination,pool,dest_tag,source_tag,partial,delivered)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(_row_id(chain, r), chain, r.get("hash", ""), r.get("from", ""),
              r.get("to", ""), float(r.get("value", 0) or 0), r.get("symbol", ""),
              r.get("contract", ""), int(r.get("timestamp", 0) or 0),
              float(r.get("fee_share", 0) or 0), r.get("memo") or None,
              r.get("kind") or None, 1 if r.get("internal") else None,
              r.get("coinjoin") or None, r.get("confidence") or None,
              r.get("denomination"), r.get("pool") or None, r.get("dest_tag"), r.get("source_tag"),
              1 if r.get("partial") else None, r.get("delivered") or None) for r in rows])
        now = int(time.time())
        c.executemany(_TOKEN_META_UPSERT, [(chain, con, name, flag, now)
                                           for con, (name, flag) in _token_meta(rows).items()])
        marks = [(chain, r["hash"], r["thorchain"]) for r in rows if r.get("thorchain") and r.get("hash")]
        # a Bitcoin vault swap of Chainflip's shares the marks table under its own kind
        marks += [(chain, r["hash"], "chainflip") for r in rows
                  if r.get("chainflip") and not r.get("thorchain") and r.get("hash")]
        if marks:
            c.executemany("INSERT OR REPLACE INTO thorchain_marks(chain,tx_hash,kind) VALUES (?,?,?)", marks)
        if not asset_key:
            # the latest read of the address decides; rows of an address carry one mark
            mark = next((r for r in rows if r.get("deadend")), None)
            if mark:
                c.execute("INSERT OR REPLACE INTO deadends(chain,address,method,confidence)"
                          " VALUES (?,?,?,?)",
                          (chain, address, mark["deadend"], mark.get("deadend_confidence")))
            else:
                c.execute("DELETE FROM deadends WHERE chain=? AND address=?", (chain, address))
        c.execute("INSERT OR REPLACE INTO fetched(chain,address,asset,fetched_at,rows,complete,"
                  + ",".join(HISTORY_COLUMNS) + ") VALUES (?,?,?,?,?,?"
                  + ",?" * len(HISTORY_COLUMNS) + ")",
                  (chain, address, asset_key, int(time.time()), count, int(complete),
                   *(hv.get(col) for col in HISTORY_COLUMNS)))
        c.commit()
        return len(rows)
    finally:
        c.close()


def age(chain: str, address: str, asset_key: str = "") -> Optional[int]:
    """Seconds since this address was last fetched, or None if never."""
    c = _conn()
    try:
        row = c.execute("SELECT fetched_at FROM fetched WHERE chain=? AND address=? AND asset=?",
                        (chain, address, asset_key)).fetchone()
    finally:
        c.close()
    return None if not row else int(time.time()) - row[0]


def is_fresh(chain: str, address: str, asset_key: str = "",
             max_age: int = DEFAULT_MAX_AGE) -> bool:
    a = age(chain, address, asset_key)
    return a is not None and a <= max_age


def history(chain: str, address: str, asset_key: str = "") -> Optional[Dict[str, Any]]:
    """The stored fetch record: when, how many rows, complete, and for an EVM native
    read its blocks, pages, dust count, oldest date and cut (None in older records).
    None if the address was never fetched."""
    c = _conn()
    try:
        row = c.execute("SELECT fetched_at,rows,complete," + ",".join(HISTORY_COLUMNS)
                        + " FROM fetched WHERE chain=? AND address=? AND asset=?",
                        (chain, address, asset_key)).fetchone()
    finally:
        c.close()
    if not row:
        return None
    rec = dict(zip(("fetched_at", "rows", "complete") + HISTORY_COLUMNS, row))
    rec["complete"] = bool(rec["complete"])
    if rec["cut"] is not None:
        rec["cut"] = bool(rec["cut"])
    return rec


def is_complete(chain: str, address: str, asset_key: str = "") -> bool:
    """Whether the last fetch of this address read its whole history."""
    c = _conn()
    try:
        row = c.execute("SELECT complete FROM fetched WHERE chain=? AND address=? AND asset=?",
                        (chain, address, asset_key)).fetchone()
    finally:
        c.close()
    return bool(row and row[0])


def load(chain: str, address: str, contract: str = "", native_symbol: str = "") -> List[dict]:
    """Every stored transfer touching this address, newest first."""
    c = _conn()
    # token names and scam flags live once per contract in token_meta (keep-token-names)
    cols = ("SELECT t.from_addr,t.to_addr,t.value,t.symbol,t.contract,t.ts,t.tx_hash,t.fee_share,t.memo,t.kind,"
            "t.internal,t.coinjoin,t.confidence,t.denomination,m.name,m.flagged,t.pool,"
            "t.dest_tag,t.source_tag,t.partial,t.delivered FROM transfers t"
            " LEFT JOIN token_meta m ON m.chain=t.chain AND m.contract=lower(t.contract)")
    try:
        if contract == "*":
            # every token, whatever its contract (address-poisoning checks need fakes too)
            # (Solana rows filed as "spl" by 0.5-0.10 name token accounts, not wallets)
            q = (f"{cols} WHERE t.chain=? AND (t.from_addr=? OR t.to_addr=?)"
                 " AND t.contract IS NOT NULL AND t.contract!='' AND t.contract!='spl'"
                 " ORDER BY t.ts DESC")
            args = (chain, address, address)
        elif contract:
            q = (f"{cols} WHERE t.chain=? AND (t.from_addr=? OR t.to_addr=?)"
                 " AND lower(t.contract)=lower(?) ORDER BY t.ts DESC")
            args = (chain, address, address, contract)
        else:
            # native asset: rows carry no contract. Older stores filed Solana
            # SPL rows without one too, so the symbol is checked as well.
            q = (f"{cols} WHERE t.chain=? AND (t.from_addr=? OR t.to_addr=?)"
                 " AND (t.contract IS NULL OR t.contract='')"
                 + (" AND t.symbol=?" if native_symbol else "") + " ORDER BY t.ts DESC")
            args = (chain, address, address) + ((native_symbol,) if native_symbol else ())
        # Stores written before 0.5.0 hold Tron Approval events read as transfers of
        # ~1e59 tokens (an unlimited allowance). No real transfer comes near 1e30.
        rows = [r for r in c.execute(q, args).fetchall() if (r[2] or 0) < 1e30]
        dead = None if contract else c.execute(
            "SELECT method, confidence FROM deadends WHERE chain=? AND address=?",
            (chain, address)).fetchone()
    finally:
        c.close()
    out = []
    for (f, t, v, sym, con, ts, h, fee, memo, kind, internal, cj, conf, denom, name, flagged, pool,
         dtag, stag, partial, delivered) in rows:
        r = {"from": f, "to": t, "value": v, "symbol": sym,
             "timestamp": ts, "hash": h}
        if con:
            r["contract"] = con
            if name:
                r["name"] = name
            if flagged:
                r["flagged"] = True
        if fee:
            r["fee_share"] = fee
        if memo:
            r["memo"] = memo
        if kind:
            r["kind"] = kind
        if internal:
            r["internal"] = True
        if cj:
            r.update(coinjoin=cj, confidence=conf, denomination=denom)
        if kind == "coinbase":
            r["pool"] = pool or ""
        if kind == "script":
            # the type is the sentinel's suffix, script:<type> (spec script-outputs)
            party = f if (f or "").startswith("script:") else (t or "")
            r["script_type"] = party.split(":", 1)[-1]
        if dtag is not None:
            r["dest_tag"] = int(dtag)
        if stag is not None:
            r["source_tag"] = int(stag)
        if partial:
            r["partial"] = True
        if delivered:
            r["delivered"] = delivered
        if dead:
            r.update(deadend=dead[0], deadend_confidence=dead[1])
        out.append(r)
    return out


# ---- queries that span addresses (what a multi-address case needs) ----

def sources_of(chain: str, addresses: List[str], min_value: float = 0.0) -> List[dict]:
    """Everyone who funded any of these addresses, aggregated — across a whole case."""
    if not addresses:
        return []
    marks = ",".join("?" * len(addresses))
    c = _conn()
    try:
        rows = c.execute(
            f"SELECT from_addr, SUM(value), COUNT(*), MIN(ts), MAX(ts)"
            f" FROM transfers WHERE chain=? AND to_addr IN ({marks})"
            f" AND value >= ? AND from_addr NOT IN ({marks})"
            f" AND (kind IS NULL OR kind='')"      # plumbing, notes, CoinJoin rounds: not payments
            f" GROUP BY from_addr ORDER BY SUM(value) DESC",
            (chain, *addresses, min_value, *addresses)).fetchall()
    finally:
        c.close()
    return [{"address": a, "value": v, "txs": n, "first_ts": lo, "last_ts": hi}
            for a, v, n, lo, hi in rows]


def path_exists(chain: str, src: str, dst: str, max_hops: int = 4) -> Optional[List[str]]:
    """Shortest stored path of transfers from src to dst — 'are these connected?'"""
    c = _conn()
    try:
        frontier = {src: [src]}
        seen = {src}
        for _ in range(max_hops):
            if not frontier:
                break
            marks = ",".join("?" * len(frontier))
            rows = c.execute(
                f"SELECT from_addr, to_addr FROM transfers"
                f" WHERE chain=? AND from_addr IN ({marks}) AND (kind IS NULL OR kind='')",
                (chain, *frontier.keys())).fetchall()
            nxt = {}
            for f, t in rows:
                if not t or t in seen:
                    continue
                p = frontier[f] + [t]
                if t == dst:
                    return p
                seen.add(t)
                nxt[t] = p
            frontier = nxt
    finally:
        c.close()
    return None


def stats() -> Dict:
    c = _conn()
    try:
        transfers = c.execute("SELECT COUNT(*) FROM transfers").fetchone()[0]
        addresses = c.execute("SELECT COUNT(*) FROM fetched").fetchone()[0]
        chains = c.execute("SELECT chain, COUNT(*) FROM transfers GROUP BY chain").fetchall()
        oldest = c.execute("SELECT MIN(fetched_at) FROM fetched").fetchone()[0]
        n_clusters = c.execute("SELECT COUNT(*) FROM clusters").fetchone()[0]
        n_members = c.execute("SELECT COUNT(*) FROM cluster_members").fetchone()[0]
    finally:
        c.close()
    return {"transfers": transfers, "addresses": addresses,
            "clusters": n_clusters, "cluster_members": n_members,
            "by_chain": dict(chains), "oldest_fetch": oldest,
            "path": str(DB_PATH),
            "size_bytes": DB_PATH.stat().st_size if DB_PATH.exists() else 0}


def clear() -> None:
    c = _conn()
    try:
        c.executescript("DELETE FROM transfers; DELETE FROM fetched; DELETE FROM deadends; "
                        "DELETE FROM cluster_members; DELETE FROM clusters; "
                        "DELETE FROM thorchain_marks; DELETE FROM thorchain_swaps; "
                        "DELETE FROM chainflip_swaps;")
        c.commit()
    finally:
        c.close()


# ---------------------------------------------------------------- THORChain
# Marks and swaps (spec thorchain-swaps). A row of the swap table is the JSON list of
# Midgard actions for one hash, at most SWAP_PAYLOAD_MAX bytes.

SWAP_PAYLOAD_MAX = 64 * 1024


def thorchain_mark(chain: str, tx_hash: str) -> Optional[str]:
    """`deposit`, `payout` or `other` for a marked transaction, else None."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT kind FROM thorchain_marks WHERE chain=? AND tx_hash=?",
                            (chain, tx_hash)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def thorchain_mark_put(chain: str, tx_hash: str, kind: str) -> None:
    """Store one mark that came with no row (a Tron USDT call's memo, a memo read for a
    TRC-20 row from a THORChain vault; add-thorchain-tron-solana)."""
    try:
        c = _conn()
        try:
            c.execute("INSERT OR REPLACE INTO thorchain_marks(chain,tx_hash,kind) VALUES (?,?,?)",
                      (chain, tx_hash, kind))
            c.commit()
        finally:
            c.close()
    except sqlite3.Error:
        pass


def thorchain_unmarked(chain: str, address: str) -> bool:
    """True when the address's stored native history predates THORChain marks (version 16)."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT fetched_at FROM fetched WHERE chain=? AND address=? AND asset=''",
                            (chain, address)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return False
    return bool(row) and not row[0]


def swap_get(txid: str) -> Optional[Dict[str, Any]]:
    """{status, fetched_at, actions, protocol} stored for a Midgard hash, or None."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT status, fetched_at, payload, protocol FROM thorchain_swaps WHERE txid=?",
                            (txid,)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        actions = json.loads(row[2] or "[]")
    except ValueError:
        return None
    return {"status": row[0], "fetched_at": row[1], "actions": actions, "protocol": row[3] or "thorchain"}


def swap_put(txids: List[str], status: str, actions: List[dict], protocol: str = "thorchain") -> bool:
    """Store the actions under every hash given; False when the payload is over the cap."""
    payload = json.dumps(actions, separators=(",", ":"))
    if len(payload.encode("utf-8")) > SWAP_PAYLOAD_MAX:
        return False
    now = int(time.time())
    c = _conn()
    try:
        c.executemany("INSERT OR REPLACE INTO thorchain_swaps(txid,status,fetched_at,payload,protocol) "
                      "VALUES (?,?,?,?,?)",
                      [(t, status, now, payload, protocol) for t in dict.fromkeys(x for x in txids if x)])
        c.commit()
    finally:
        c.close()
    return True


# ---------------------------------------------------------------- clusters
# Heuristic address clusters (spec address-clusters). One address belongs to at most
# one cluster per chain and method; the engine (cluster.py) decides what joins.

CLUSTER_FIELDS = ("seed", "created_at", "updated_at", "params", "complete", "stop_reason",
                  "confidence", "confidence_reason", "coinjoins_skipped", "wide_links",
                  "seed_entity", "seeds", "meets")
MEMBER_FIELDS = ("address", "distance", "via_tx", "links", "wide", "read_at", "cut", "not_expanded")


def cluster_id_of(chain: str, method: str, address: str) -> Optional[int]:
    """The stored cluster an address belongs to, or None."""
    c = _conn()
    try:
        row = c.execute("SELECT cluster_id FROM cluster_members WHERE chain=? AND method=? AND address=?",
                        (chain, method, address)).fetchone()
    finally:
        c.close()
    return row[0] if row else None


def cluster_load(cluster_id: int) -> Optional[Dict[str, Any]]:
    """A stored cluster with every member, closest first."""
    c = _conn()
    try:
        row = c.execute(f"SELECT id, chain, method, {', '.join(CLUSTER_FIELDS)} FROM clusters WHERE id=?",
                        (cluster_id,)).fetchone()
        if not row:
            return None
        out = dict(zip(("id", "chain", "method") + CLUSTER_FIELDS, row))
        out["members"] = [dict(zip(MEMBER_FIELDS, m)) for m in c.execute(
            f"SELECT {', '.join(MEMBER_FIELDS)} FROM cluster_members WHERE cluster_id=? "
            "ORDER BY distance, links DESC, address", (cluster_id,))]
    finally:
        c.close()
    return out


def cluster_brief(cluster_id: int) -> Optional[Dict[str, Any]]:
    """{id, chain, method, seed, size, confidence, complete} of a stored cluster without
    its member list (add-graph-groups decision 1): one row and one count, whatever its size."""
    c = _conn()
    try:
        row = c.execute("SELECT id, chain, method, seed, confidence, complete, seed_entity FROM clusters "
                        "WHERE id=?", (cluster_id,)).fetchone()
        if not row:
            return None
        size = c.execute("SELECT COUNT(*) FROM cluster_members WHERE cluster_id=?", (cluster_id,)).fetchone()[0]
    finally:
        c.close()
    return {"id": row[0], "chain": row[1], "method": row[2], "seed": row[3], "size": size,
            "confidence": row[4], "complete": bool(row[5]), "seed_entity": row[6] or None}


def cluster_create(chain: str, method: str, seed: str, params: str, now: int,
                   seed_entity: Optional[str] = None, seeds: Optional[str] = None) -> int:
    c = _conn()
    try:
        cur = c.execute("INSERT INTO clusters (chain, method, seed, created_at, updated_at, params, complete, "
                        "coinjoins_skipped, wide_links, seed_entity, seeds) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?)",
                        (chain, method, seed, now, now, params, seed_entity, seeds))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def cluster_write(cluster_id: int, chain: str, method: str, fields: Dict[str, Any],
                  members: List[Dict[str, Any]]) -> None:
    """Update a cluster's fields and insert or replace the given members, in one transaction."""
    c = _conn()
    try:
        with c:
            if fields:
                cols = [k for k in fields if k in CLUSTER_FIELDS]
                c.execute(f"UPDATE clusters SET {', '.join(k + '=?' for k in cols)} WHERE id=?",
                          [fields[k] for k in cols] + [cluster_id])
            c.executemany(
                "INSERT OR REPLACE INTO cluster_members (chain, method, cluster_id, "
                f"{', '.join(MEMBER_FIELDS)}) VALUES (?, ?, ?, {', '.join('?' * len(MEMBER_FIELDS))})",
                [(chain, method, cluster_id) + tuple(m.get(k) for k in MEMBER_FIELDS) for m in members])
    finally:
        c.close()


def cluster_absorb(into: int, other: int, join: str, join_distance: int) -> Dict[str, Any]:
    """Merge cluster `other` into `into`, met at address `join` (distance `join_distance`
    from `into`'s seed). A member's new distance is that of the path found through the
    join and `other`'s seed — not always the shortest. Returns `other`'s seed and size."""
    c = _conn()
    try:
        with c:
            o = c.execute("SELECT seed, complete, coinjoins_skipped, wide_links FROM clusters WHERE id=?",
                          (other,)).fetchone()
            if not o:
                return {}
            size = c.execute("SELECT COUNT(*) FROM cluster_members WHERE cluster_id=?", (other,)).fetchone()[0]
            jd = c.execute("SELECT distance FROM cluster_members WHERE cluster_id=? AND address=?",
                           (other, join)).fetchone()
            offset = join_distance + (jd[0] if jd and jd[0] is not None else 0)
            c.execute("UPDATE cluster_members SET cluster_id=?, distance=CASE WHEN address=? THEN ? "
                      "ELSE COALESCE(distance, 0) + ? END WHERE cluster_id=?",
                      (into, join, join_distance, offset, other))
            c.execute("UPDATE clusters SET coinjoins_skipped=coinjoins_skipped+?, wide_links=wide_links+?, "
                      "complete=CASE WHEN ? THEN complete ELSE 0 END WHERE id=?",
                      (o[2] or 0, o[3] or 0, o[1] or 0, into))
            c.execute("DELETE FROM clusters WHERE id=?", (other,))
    finally:
        c.close()
    return {"seed": o[0], "size": size, "complete": bool(o[1])}


def cluster_seeded(chain: str, method: str, seed_entity: str) -> Optional[int]:
    """The stored cluster grown from a custodial mixer's seeds, or None
    (add-custodial-mixers decision 5: one per mixer, chain and method)."""
    c = _conn()
    try:
        row = c.execute("SELECT id FROM clusters WHERE chain=? AND method=? AND seed_entity=? ORDER BY id LIMIT 1",
                        (chain, method, seed_entity)).fetchone()
    finally:
        c.close()
    return row[0] if row else None


def cluster_entity_of(chain: str, method: str, address: str) -> Optional[str]:
    """The mixer whose seeded cluster holds the address, or None (one indexed lookup)."""
    c = _conn()
    try:
        row = c.execute("SELECT k.seed_entity FROM cluster_members m JOIN clusters k ON k.id = m.cluster_id "
                        "WHERE m.chain=? AND m.method=? AND m.address=?", (chain, method, address)).fetchone()
    finally:
        c.close()
    return row[0] if row and row[0] else None


def cluster_member(chain: str, method: str, address: str) -> Optional[Dict[str, Any]]:
    """One member with its cluster's id, mixer, seeds and confidence, or None (one row)."""
    c = _conn()
    try:
        row = c.execute("SELECT m.cluster_id, m.distance, m.via_tx, k.seed_entity, k.seeds, k.confidence, "
                        "k.complete FROM cluster_members m JOIN clusters k ON k.id = m.cluster_id "
                        "WHERE m.chain=? AND m.method=? AND m.address=?", (chain, method, address)).fetchone()
    finally:
        c.close()
    if not row:
        return None
    return dict(zip(("cluster_id", "distance", "via_tx", "seed_entity", "seeds", "confidence", "complete"), row))


def cluster_delete(cluster_id: int) -> None:
    c = _conn()
    try:
        with c:
            c.execute("DELETE FROM cluster_members WHERE cluster_id=?", (cluster_id,))
            c.execute("DELETE FROM clusters WHERE id=?", (cluster_id,))
    finally:
        c.close()


def cluster_list() -> List[Dict[str, Any]]:
    """Stored clusters, newest update first, with their size."""
    c = _conn()
    try:
        rows = c.execute(
            "SELECT k.id, k.chain, k.method, k.seed, k.updated_at, k.complete, k.stop_reason, k.confidence, "
            "(SELECT COUNT(*) FROM cluster_members m WHERE m.cluster_id=k.id), k.seed_entity "
            "FROM clusters k ORDER BY k.updated_at DESC, k.id DESC").fetchall()
    finally:
        c.close()
    return [dict(zip(("id", "chain", "method", "seed", "updated_at", "complete", "stop_reason",
                      "confidence", "size", "seed_entity"), r)) for r in rows]


# ---------------------------------------------------------------- Tornado Cash
# Pool events and transaction senders read by `tornado sync` (spec tornado-linking).
# Rows never change once stored; each page is written with its cursor in one
# transaction, so an interrupted sync resumes after the last whole page.
# `store clear` leaves these tables alone: they are public, immutable and slow to
# download again.

TORNADO_EVENT_FIELDS = ("pool", "kind", "block", "time", "tx", "log_index",
                        "recipient", "relayer", "fee", "gas_price")


def tornado_cursor(chain: str, source: str, stream: str) -> Optional[int]:
    """The last block fully stored for SOURCE's STREAM, or None."""
    c = _conn()
    try:
        row = c.execute("SELECT last_block FROM tornado_sync WHERE chain=? AND source=? AND stream=?",
                        (chain, source, stream)).fetchone()
    finally:
        c.close()
    return row[0] if row else None


def _tornado_set_cursor(c, chain: str, source: str, stream: str, last_block: int) -> None:
    c.execute("INSERT INTO tornado_sync(chain, source, stream, last_block, updated) VALUES (?,?,?,?,?) "
              "ON CONFLICT(chain, source, stream) DO UPDATE SET last_block=excluded.last_block, "
              "updated=excluded.updated", (chain, source, stream, int(last_block), int(time.time())))


def tornado_save_events(chain: str, pool: str, rows: List[dict], last_block: int) -> None:
    """Store one page of a pool's events and move its cursor, atomically."""
    c = _conn()
    try:
        with c:
            c.executemany(
                "INSERT OR IGNORE INTO tornado_events(chain, " + ", ".join(TORNADO_EVENT_FIELDS) + ") "
                "VALUES (?" + ",?" * len(TORNADO_EVENT_FIELDS) + ")",
                [(chain,) + tuple(r.get(f) for f in TORNADO_EVENT_FIELDS) for r in rows])
            _tornado_set_cursor(c, chain, pool, "events", last_block)
    finally:
        c.close()


def tornado_save_senders(chain: str, source: str, rows: List[dict], last_block: int) -> None:
    """Store one page of transaction senders read from SOURCE's txlist and move its cursor."""
    c = _conn()
    try:
        with c:
            c.executemany("INSERT OR IGNORE INTO tornado_senders(chain, tx, sender, block, via) VALUES (?,?,?,?,?)",
                          [(chain, r["tx"], r["sender"], r.get("block"), r.get("via")) for r in rows])
            _tornado_set_cursor(c, chain, source, "senders", last_block)
    finally:
        c.close()


def tornado_deposit_txs(chain: str, lo: int, hi: int) -> set:
    """Hashes of stored pool deposits in blocks lo..hi (to keep only their senders)."""
    c = _conn()
    try:
        return {h for (h,) in c.execute("SELECT tx FROM tornado_events WHERE chain=? AND kind='deposit' "
                                         "AND block BETWEEN ? AND ?", (chain, int(lo), int(hi)))}
    finally:
        c.close()


def tornado_status(chain: str = "eth") -> Dict[str, Any]:
    """Per pool: deposits, withdrawals, deposits whose sender is not stored, first and
    last stored block; per stream: its cursor and when it moved."""
    c = _conn()
    try:
        pools = {}
        for pool, kind, n, lo, hi in c.execute(
                "SELECT pool, kind, COUNT(*), MIN(block), MAX(block) FROM tornado_events WHERE chain=? "
                "GROUP BY pool, kind", (chain,)):
            p = pools.setdefault(pool, {"deposits": 0, "withdrawals": 0, "first_block": lo, "last_block": hi})
            p["deposits" if kind == "deposit" else "withdrawals"] = n
            p["first_block"], p["last_block"] = min(p["first_block"], lo), max(p["last_block"], hi)
        for pool, n in c.execute(
                "SELECT e.pool, COUNT(*) FROM tornado_events e LEFT JOIN tornado_senders s "
                "ON s.chain=e.chain AND s.tx=e.tx WHERE e.chain=? AND e.kind='deposit' AND s.tx IS NULL "
                "GROUP BY e.pool", (chain,)):
            pools.setdefault(pool, {})["no_sender"] = n
        cursors = {(src, stream): {"last_block": lb, "updated": up} for src, stream, lb, up in c.execute(
            "SELECT source, stream, last_block, updated FROM tornado_sync WHERE chain=?", (chain,))}
        senders = c.execute("SELECT COUNT(*) FROM tornado_senders WHERE chain=?", (chain,)).fetchone()[0]
    finally:
        c.close()
    return {"pools": pools, "cursors": cursors, "senders": senders}


_TORNADO_SELECT = ("SELECT e.pool, e.kind, e.block, e.time, e.tx, e.log_index, e.recipient, e.relayer, "
                   "e.fee, e.gas_price, s.sender FROM tornado_events e LEFT JOIN tornado_senders s "
                   "ON s.chain=e.chain AND s.tx=e.tx ")


def _tornado_rows(c, sql: str, args) -> List[Dict[str, Any]]:
    keys = TORNADO_EVENT_FIELDS + ("sender",)
    return [dict(zip(keys, r)) for r in c.execute(sql, args).fetchall()]


def tornado_events_by(chain: str, *, tx: str = "", sender: str = "", recipient: str = "") -> List[Dict[str, Any]]:
    """Stored events of one transaction, or deposits SENDER made, or withdrawals paid to RECIPIENT."""
    c = _conn()
    try:
        if tx:
            return _tornado_rows(c, _TORNADO_SELECT + "WHERE e.chain=? AND e.tx=? ORDER BY e.log_index", (chain, tx))
        if sender:
            # from the sender's index to the events by tx (not a scan of every event)
            return _tornado_rows(c, "SELECT e.pool, e.kind, e.block, e.time, e.tx, e.log_index, e.recipient, "
                                 "e.relayer, e.fee, e.gas_price, s.sender FROM tornado_senders s CROSS JOIN tornado_events e "
                                 "ON e.chain=s.chain AND e.tx=s.tx WHERE s.chain=? AND s.sender=? AND e.kind='deposit' "
                                 "ORDER BY e.block, e.log_index", (chain, sender))
        return _tornado_rows(c, _TORNADO_SELECT + "WHERE e.chain=? AND e.recipient=? AND e.kind='withdrawal' "
                             "ORDER BY e.block, e.log_index", (chain, recipient))
    finally:
        c.close()


def tornado_window(chain: str, pool: Optional[str], kind: Optional[str], t_from: int, t_to: int,
                   limit: Optional[int] = None, newest_first: bool = False) -> Dict[str, Any]:
    """Events with t_from ≤ time ≤ t_to (of POOL and KIND when given) in time order,
    at most LIMIT of them nearest to t_from (or to t_to with newest_first), and how many there are."""
    where = "WHERE e.chain=? AND e.time BETWEEN ? AND ?"
    args: List[Any] = [chain, int(t_from), int(t_to)]
    if pool:
        where += " AND e.pool=?"; args.append(pool)
    if kind:
        where += " AND e.kind=?"; args.append(kind)
    order = " ORDER BY e.time DESC, e.block DESC, e.log_index DESC" if newest_first else \
        " ORDER BY e.time, e.block, e.log_index"
    c = _conn()
    try:
        total = c.execute("SELECT COUNT(*) FROM tornado_events e " + where, args).fetchone()[0]
        rows = _tornado_rows(c, _TORNADO_SELECT + where + order + (f" LIMIT {int(limit)}" if limit else ""), args)
    finally:
        c.close()
    if newest_first:
        rows.reverse()
    return {"rows": rows, "total": total}


def tornado_gas_users(chain: str, pool: str, gas_price: str, t_from: int, t_to: int) -> int:
    """How many of POOL's events between t_from and t_to paid exactly GAS_PRICE."""
    c = _conn()
    try:
        return c.execute("SELECT COUNT(*) FROM tornado_events WHERE chain=? AND pool=? AND gas_price=? "
                         "AND time BETWEEN ? AND ?", (chain, pool, gas_price, int(t_from), int(t_to))).fetchone()[0]
    finally:
        c.close()


def transfers_between(chain: str, a: str, b: str, exclude: tuple = ()) -> List[Dict[str, Any]]:
    """Stored transfers from A to B or B to A (any asset), oldest first, skipping
    transactions that touch an address in EXCLUDE (as sender or receiver of another row)."""
    c = _conn()
    try:
        rows = c.execute("SELECT DISTINCT tx_hash, from_addr, to_addr, value, symbol, ts FROM transfers "
                         "WHERE chain=? AND ((from_addr=? AND to_addr=?) OR (from_addr=? AND to_addr=?)) ORDER BY ts",
                         (chain, a, b, b, a)).fetchall()
        if exclude and rows:
            marks = ",".join("?" * len(exclude))
            bad = {h for (h,) in c.execute(
                f"SELECT DISTINCT tx_hash FROM transfers WHERE chain=? AND tx_hash IN ({','.join('?' * len(rows))}) "
                f"AND (from_addr IN ({marks}) OR to_addr IN ({marks}))",
                (chain, *[r[0] for r in rows], *exclude, *exclude)).fetchall()}
            rows = [r for r in rows if r[0] not in bad]
    finally:
        c.close()
    return [{"hash": h, "from": f, "to": t, "value": v, "symbol": s, "timestamp": ts} for h, f, t, v, s, ts in rows]


def transfers_with(chain: str, a: str, others: List[str], exclude: tuple = ()) -> Dict[str, List[Dict[str, Any]]]:
    """transfers_between(a, o) for many o in one query: {o: rows}, only o with rows."""
    others = sorted({o for o in others if o and o != a})
    out: Dict[str, List[Dict[str, Any]]] = {}
    if not others:
        return out
    c = _conn()
    try:
        for i in range(0, len(others), 400):            # SQLite's parameter limit
            part = others[i:i + 400]
            marks = ",".join("?" * len(part))
            rows = c.execute(
                "SELECT DISTINCT tx_hash, from_addr, to_addr, value, symbol, ts FROM transfers WHERE chain=? AND "
                f"((from_addr=? AND to_addr IN ({marks})) OR (to_addr=? AND from_addr IN ({marks}))) ORDER BY ts",
                (chain, a, *part, a, *part)).fetchall()
            if exclude and rows:
                em = ",".join("?" * len(exclude))
                hs = sorted({r[0] for r in rows})
                bad = set()
                for j in range(0, len(hs), 400):
                    hp = hs[j:j + 400]
                    bad |= {h for (h,) in c.execute(
                        f"SELECT DISTINCT tx_hash FROM transfers WHERE chain=? AND tx_hash IN ({','.join('?' * len(hp))}) "
                        f"AND (from_addr IN ({em}) OR to_addr IN ({em}))", (chain, *hp, *exclude, *exclude))}
                rows = [r for r in rows if r[0] not in bad]
            for h, f, t, v, s, ts in rows:
                o = t if f == a else f
                out.setdefault(o, []).append({"hash": h, "from": f, "to": t, "value": v, "symbol": s, "timestamp": ts})
    finally:
        c.close()
    return out


def tornado_withdrawals_to(chain: str, recipients: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """Stored withdrawals paid to each of RECIPIENTS, in one query: {recipient: events}."""
    rs = sorted({r for r in recipients if r})
    out: Dict[str, List[Dict[str, Any]]] = {r: [] for r in rs}
    c = _conn()
    try:
        for i in range(0, len(rs), 400):
            part = rs[i:i + 400]
            for e in _tornado_rows(c, _TORNADO_SELECT + f"WHERE e.chain=? AND e.kind='withdrawal' AND e.recipient IN "
                                   f"({','.join('?' * len(part))}) ORDER BY e.block, e.log_index", (chain, *part)):
                out[e["recipient"]].append(e)
    finally:
        c.close()
    return out


# ---------------------------------------------------------------- Chainflip
# Swaps (spec chainflip-swaps): one row per deposit hash or id, the trimmed answer as JSON,
# at most SWAP_PAYLOAD_MAX bytes.

def chainflip_get(key: str) -> Optional[Dict[str, Any]]:
    """{state, swap_id, fetched_at, answer} stored for a deposit hash or id, or None."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT state, swap_id, fetched_at, answer FROM chainflip_swaps WHERE deposit_hash=?",
                            (key,)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        answer = json.loads(row[3] or "{}")
    except ValueError:
        return None
    return {"state": row[0], "swap_id": row[1], "fetched_at": row[2], "answer": answer}


def chainflip_put(keys: List[str], swap_id: str, state: str, answer: dict) -> bool:
    """Store a finished swap under every key given; False when the answer is over the cap."""
    payload = json.dumps(answer, separators=(",", ":"))
    if len(payload.encode("utf-8")) > SWAP_PAYLOAD_MAX:
        return False
    now = int(time.time())
    c = _conn()
    try:
        c.executemany("INSERT OR REPLACE INTO chainflip_swaps(deposit_hash,swap_id,state,answer,fetched_at) "
                      "VALUES (?,?,?,?,?)", [(k, swap_id, state, payload, now) for k in dict.fromkeys(keys) if k])
        c.commit()
    finally:
        c.close()
    return True


# ---------------------------------------------------------------- Axelar
# Legs (spec axelar-bridge): one row per (chain, transaction, traced address).

AXELAR_PAYLOAD_MAX = 4_000


def axelar_get(chain: str, tx_hash: str, address: str) -> Optional[Dict[str, Any]]:
    """The stored leg ({"kind": "none"} for a transaction that is no Axelar transfer), or
    None when it was never read."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT kind, payload FROM axelar_links WHERE chain=? AND tx_hash=? AND address=?",
                            (chain, tx_hash, address)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        leg = json.loads(row[1] or "{}")
    except ValueError:
        return None
    leg["kind"] = row[0]
    return leg


def axelar_put(chain: str, tx_hash: str, address: str, leg: Optional[Dict[str, Any]]) -> bool:
    """Store a decoded leg, or that the transaction is none (leg None)."""
    kind = (leg or {}).get("kind") or "none"
    payload = json.dumps(leg or {}, separators=(",", ":"))
    if len(payload.encode("utf-8")) > AXELAR_PAYLOAD_MAX:
        return False
    c = _conn()
    try:
        c.execute("INSERT OR REPLACE INTO axelar_links(chain,tx_hash,address,kind,payload,fetched_at) "
                  "VALUES (?,?,?,?,?,?)", (chain, tx_hash, address, kind, payload, int(time.time())))
        c.commit()
    finally:
        c.close()
    return True


def axelarscan_get(chain: str, tx_hash: str) -> Optional[Dict[str, Any]]:
    """The stored Axelarscan record of a leg's transaction ({"state", "fetched_at", …};
    state `notfound` with no other fields when Axelarscan held no message), or None."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT state, payload, fetched_at FROM axelarscan_messages WHERE chain=? AND tx_hash=?",
                            (chain, tx_hash)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        rec = json.loads(row[1] or "{}")
    except ValueError:
        return None
    if not isinstance(rec, dict):
        return None
    rec.update(state=row[0], fetched_at=row[2] or 0)
    return rec


def axelarscan_put(chain: str, tx_hash: str, record: Optional[Dict[str, Any]]) -> bool:
    """Store Axelarscan's record of a leg (None: Axelarscan held no message)."""
    state = (record or {}).get("state") or "notfound"
    payload = json.dumps({k: v for k, v in (record or {}).items() if k not in ("state", "fetched_at")},
                         separators=(",", ":"))
    if len(payload.encode("utf-8")) > AXELAR_PAYLOAD_MAX:
        return False
    c = _conn()
    try:
        c.execute("INSERT OR REPLACE INTO axelarscan_messages(chain,tx_hash,state,payload,fetched_at) "
                  "VALUES (?,?,?,?,?)", (chain, tx_hash, state, payload, int(time.time())))
        c.commit()
    finally:
        c.close()
    return True


# ---------------------------------------------------------------- Cosmos side
# XRPL EVM's bank sends, IBC transfers and fees (spec xrplevm-cosmos-side).

COSMOS_PAYLOAD_MAX = 20_000


def cosmos_put(chain: str, address: str, infos: List[Dict[str, Any]]) -> int:
    """Store parsed Cosmos transactions of one account ({hash, height, rows, pending, pending_value})."""
    now = int(time.time())
    vals = []
    for i in infos:
        payload = json.dumps({"rows": i.get("rows") or [], "pending": int(i.get("pending") or 0),
                              "pending_value": float(i.get("pending_value") or 0)}, separators=(",", ":"))
        if len(payload.encode("utf-8")) <= COSMOS_PAYLOAD_MAX and i.get("hash"):
            vals.append((chain, address, i["hash"], int(i.get("height") or 0), payload, now))
    c = _conn()
    try:
        c.executemany("INSERT OR REPLACE INTO cosmos_txs(chain,address,tx_hash,height,payload,fetched_at) "
                      "VALUES (?,?,?,?,?,?)", vals)
        c.commit()
    finally:
        c.close()
    return len(vals)


def cosmos_load(chain: str, address: str) -> List[Dict[str, Any]]:
    """Stored Cosmos transactions of one account, newest first ({hash, height, rows, pending, pending_value})."""
    try:
        c = _conn()
        try:
            got = c.execute("SELECT tx_hash, height, payload FROM cosmos_txs WHERE chain=? AND address=? "
                            "ORDER BY height DESC", (chain, address)).fetchall()
        finally:
            c.close()
    except sqlite3.Error:
        return []
    out = []
    for h, height, payload in got:
        try:
            p = json.loads(payload or "{}")
        except ValueError:
            continue
        out.append({"hash": h, "height": height, "rows": p.get("rows") or [], "pending": p.get("pending") or 0,
                "pending_value": p.get("pending_value") or 0.0})
    return out


def cosmos_tx(chain: str, tx_hash: str, address: str) -> Optional[Dict[str, Any]]:
    """One stored Cosmos transaction of one account, or None."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT height, payload FROM cosmos_txs WHERE chain=? AND address=? AND tx_hash=?",
                            (chain, address, tx_hash)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        p = json.loads(row[1] or "{}")
    except ValueError:
        return None
    return {"hash": tx_hash, "height": row[0], "rows": p.get("rows") or [], "pending": p.get("pending") or 0,
                "pending_value": p.get("pending_value") or 0.0}


def cosmos_read_put(chain: str, address: str, state: str, detail: Optional[Dict[str, Any]] = None) -> None:
    c = _conn()
    try:
        c.execute("INSERT OR REPLACE INTO cosmos_reads(chain,address,state,detail,fetched_at) VALUES (?,?,?,?,?)",
                  (chain, address, state, json.dumps(detail or {}, separators=(",", ":")), int(time.time())))
        c.commit()
    finally:
        c.close()


def cosmos_blocks_put(chain: str, address: str, infos: List[Dict[str, Any]]) -> int:
    """Store parsed blocks of one account ({height, rows}); a block without rows too."""
    now = int(time.time())
    vals = []
    for i in infos:
        payload = json.dumps({"rows": i.get("rows") or []}, separators=(",", ":"))
        if len(payload.encode("utf-8")) <= COSMOS_PAYLOAD_MAX and i.get("height"):
            vals.append((chain, address, int(i["height"]), payload, now))
    c = _conn()
    try:
        c.executemany("INSERT OR REPLACE INTO cosmos_blocks(chain,address,height,payload,fetched_at) "
                      "VALUES (?,?,?,?,?)", vals)
        c.commit()
    finally:
        c.close()
    return len(vals)


def cosmos_blocks_load(chain: str, address: str) -> List[Dict[str, Any]]:
    """Stored blocks of one account, newest first ({hash, height, rows})."""
    try:
        c = _conn()
        try:
            got = c.execute("SELECT height, payload FROM cosmos_blocks WHERE chain=? AND address=? "
                            "ORDER BY height DESC", (chain, address)).fetchall()
        finally:
            c.close()
    except sqlite3.Error:
        return []
    out = []
    for height, payload in got:
        try:
            p = json.loads(payload or "{}")
        except ValueError:
            continue
        out.append({"hash": f"block:{height}", "height": height, "rows": p.get("rows") or []})
    return out


def cosmos_block_read_put(chain: str, address: str, state: str, detail: Optional[Dict[str, Any]] = None) -> None:
    c = _conn()
    try:
        c.execute("INSERT OR REPLACE INTO cosmos_block_reads(chain,address,state,detail,fetched_at) "
                  "VALUES (?,?,?,?,?)",
                  (chain, address, state, json.dumps(detail or {}, separators=(",", ":")), int(time.time())))
        c.commit()
    finally:
        c.close()


def cosmos_block_read_get(chain: str, address: str) -> Optional[Dict[str, Any]]:
    """How the last block-event read of an account went: {state, fetched_at, …detail}."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT state, detail, fetched_at FROM cosmos_block_reads WHERE chain=? AND address=?",
                            (chain, address)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        d = json.loads(row[1] or "{}")
    except ValueError:
        d = {}
    return dict(d, state=row[0], fetched_at=row[2])


def cosmos_read_get(chain: str, address: str) -> Optional[Dict[str, Any]]:
    """How the last Cosmos-side read of an account went: {state, fetched_at, …detail}."""
    try:
        c = _conn()
        try:
            row = c.execute("SELECT state, detail, fetched_at FROM cosmos_reads WHERE chain=? AND address=?",
                            (chain, address)).fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        d = json.loads(row[1] or "{}")
    except ValueError:
        d = {}
    return dict(d, state=row[0], fetched_at=row[2])
