package com.studyweave.a1;

import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.MigrationVersion;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.Statement;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.HexFormat;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

/**
 * C5-R6-01 upgrade rehearsal: the V10 rewrite must keep existing proof data.
 *
 * The audit rejected a migration that dropped and recreated the proof tables,
 * because a database holding open proofs and consumption-audit rows lost them and
 * an interrupted MySQL DDL left nothing recoverable. This test proves the
 * opposite with real rows:
 *
 *   1. build a V9-shaped schema in a scratch database (raw proof_ref column);
 *   2. seed one open proof, one consumption-audit row and one replacement intent
 *      plus a historical REPLACEMENT_REQUIRED receipt holding the RAW ref and a
 *      SESSION_CREATED receipt holding a session id (C5-R7-09 / F09);
 *   3. migrate to the current head;
 *   4. assert the same rows are still there, keyed by the digest AuthService
 *      computes, and that no raw credential column survives — including in the
 *      receipt table, whose historical rows V14 converts in place.
 *
 * The scratch database needs a CREATE privilege on the studyweave_migtest*
 * namespace. Where that privilege is absent the test is skipped rather than
 * reported as a pass; the evidence run records which of the two happened.
 */
class A1MigrationRehearsalTest {

    private static final String SCHEMA_PREFIX = "studyweave_migtest_";

    @Test
    void v10ToHeadKeepsProofsLedgerAndIntents() throws Exception {
        String baseUrl = System.getenv("STUDYWEAVE_DB_URL");
        String user = System.getenv("STUDYWEAVE_DB_USER");
        String password = System.getenv("STUDYWEAVE_DB_PASSWORD");
        assumeTrue(baseUrl != null && user != null && password != null,
                "isolated MySQL env vars are required");

        String schema = SCHEMA_PREFIX + UUID.randomUUID().toString().substring(0, 8);
        try (Connection admin = DriverManager.getConnection(baseUrl, user, password);
             Statement statement = admin.createStatement()) {
            try {
                statement.execute("CREATE DATABASE `" + schema + "`");
            } catch (java.sql.SQLException refused) {
                assumeTrue(false, "no CREATE privilege for the migration rehearsal schema: "
                        + refused.getMessage());
            }
        }

        String url = withSchema(baseUrl, schema);
        try {
            Flyway v9 = Flyway.configure()
                    .dataSource(url, user, password)
                    .locations("classpath:db/migration", "classpath:db/migration-a1")
                    .target(MigrationVersion.fromVersion("9"))
                    .load();
            v9.migrate();

            String rawProof = "p1_" + UUID.randomUUID().toString().replace("-", "");
            String rawConsumed = "p1_" + UUID.randomUUID().toString().replace("-", "");
            String rawReplacement = Ulid.next();
            String sessionRef = Ulid.next();
            LocalDateTime now = LocalDateTime.now(ZoneOffset.UTC);

            try (Connection c = DriverManager.getConnection(url, user, password);
                 Statement s = c.createStatement()) {
                s.execute("INSERT INTO a1_users (id, environment, public_id, status, created_at)"
                        + " VALUES (1, 'migtest', '" + Ulid.next() + "', 'ACTIVE', '"
                        + now + "')");
                s.execute("INSERT INTO a1_login_identities (id, environment, provider, key_digest,"
                        + " user_id, email_display, verified_at, created_at)"
                        + " VALUES (1, 'migtest', 'EMAIL', '" + sha256Hex("email:migtest@example.com")
                        + "', 1, 'migtest@example.com', '" + now + "', '" + now + "')");
                s.execute("INSERT INTO a1_auth_proofs (environment, proof_ref, email_digest,"
                        + " email_display, state, expires_at, created_at)"
                        + " VALUES ('migtest', '" + rawProof + "', '"
                        + sha256Hex("email:migtest@example.com")
                        + "', 'migtest@example.com', 'OPEN', '"
                        + now.plusMinutes(10) + "', '" + now + "')");
                s.execute("INSERT INTO a1_auth_proof_consumptions (environment, proof_ref, consumed_at)"
                        + " VALUES ('migtest', '" + rawConsumed + "', '" + now + "')");
                s.execute("INSERT INTO a1_auth_replacement_intents (environment, replacement_ref,"
                        + " user_id, identity_id, keep_signed_in, state, expires_at, created_at)"
                        + " VALUES ('migtest', '" + rawReplacement + "', 1, 1, 0, 'OPEN', '"
                        + now.plusMinutes(10) + "', '" + now + "')");
                // C5-R7-09 (F09): the pre-V12 login flow stored the RAW replacement
                // ref in the receipt. V12 widened the column but left these rows;
                // V14 must convert them in place.
                s.execute("INSERT INTO a1_auth_receipts (environment, request_key, request_id,"
                        + " command, state, result_ref, result_code, original_http_status, created_at)"
                        + " VALUES ('migtest', 'login-replay-key-000001', '" + Ulid.next()
                        + "', 'login', 'REPLACEMENT_REQUIRED', '" + rawReplacement
                        + "', 'REPLACEMENT_REQUIRED', 200, '" + now + "')");
                // A session receipt also holds a 26-char value: V14 must NOT touch
                // its semantics (the session id is not a redeemable credential).
                s.execute("INSERT INTO a1_auth_receipts (environment, request_key, request_id,"
                        + " command, state, result_ref, result_code, original_http_status, created_at)"
                        + " VALUES ('migtest', 'login-session-key-00001', '" + Ulid.next()
                        + "', 'login', 'SESSION_CREATED', '" + sessionRef
                        + "', 'SESSION_CREATED', 200, '" + now + "')");
            }

            // Upgrade from the V9 shape to the current head (V10, V11, V12, ...).
            Flyway head = Flyway.configure()
                    .dataSource(url, user, password)
                    .locations("classpath:db/migration", "classpath:db/migration-a1")
                    .load();
            head.migrate();

            try (Connection c = DriverManager.getConnection(url, user, password);
                 Statement s = c.createStatement()) {
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_proofs"
                        + " WHERE environment='migtest'"))
                        .as("the open proof survives the upgrade").isEqualTo(1);
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_proofs"
                        + " WHERE environment='migtest' AND proof_digest='"
                        + sha256Hex("proof:" + rawProof) + "' AND state='OPEN'"))
                        .as("the digest is the one AuthService computes at lookup time")
                        .isEqualTo(1);

                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_proof_consumptions"
                        + " WHERE environment='migtest' AND proof_digest='"
                        + sha256Hex("proof:" + rawConsumed) + "'"))
                        .as("the consumption audit ledger keeps its row").isEqualTo(1);

                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_replacement_intents"
                        + " WHERE environment='migtest' AND replacement_digest='"
                        + sha256Hex("replacement:" + rawReplacement) + "' AND state='OPEN'"))
                        .as("an in-flight replacement intent survives the upgrade").isEqualTo(1);

                assertThat(count(s, "SELECT COUNT(*) FROM information_schema.columns"
                        + " WHERE table_schema='" + schema + "' AND table_name='a1_auth_proofs'"
                        + " AND column_name='proof_ref'"))
                        .as("no raw proof column survives").isZero();
                assertThat(count(s, "SELECT COUNT(*) FROM information_schema.columns"
                        + " WHERE table_schema='" + schema + "' AND table_name='a1_auth_replacement_intents'"
                        + " AND column_name='replacement_ref'"))
                        .as("no raw replacement credential column survives").isZero();
                assertThat(count(s, "SELECT character_maximum_length FROM information_schema.columns"
                        + " WHERE table_schema='" + schema + "' AND table_name='a1_auth_receipts'"
                        + " AND column_name='result_ref'"))
                        .as("the receipt column is wide enough for a digest").isEqualTo(64);

                // C5-R7-09 (F09): the historical REPLACEMENT_REQUIRED receipt must
                // now hold the digest — the same value the intent table carries —
                // and no 26-char raw credential may survive anywhere in it.
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND command='login'"
                        + " AND state='REPLACEMENT_REQUIRED'"
                        + " AND result_ref='" + sha256Hex("replacement:" + rawReplacement) + "'"))
                        .as("the historical replacement receipt is converted to the digest")
                        .isEqualTo(1);
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND command='login'"
                        + " AND state='REPLACEMENT_REQUIRED' AND CHAR_LENGTH(result_ref) <> 64"))
                        .as("no raw replacement credential survives in the receipts").isZero();
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND command='login'"
                        + " AND state='SESSION_CREATED' AND result_ref='" + sessionRef + "'"))
                        .as("V14 does not change other receipt semantics").isEqualTo(1);
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND result_ref='" + rawReplacement + "'"))
                        .as("the raw ref is gone from every table").isZero();

                assertThat(count(s, "SELECT COUNT(*) FROM flyway_schema_history"
                        + " WHERE success=1 AND version IN ('10','11','12','13','14')"))
                        .as("the upgrade is recorded, not silently skipped").isEqualTo(5);
            }
        } finally {
            try (Connection admin = DriverManager.getConnection(baseUrl, user, password);
                 Statement statement = admin.createStatement()) {
                statement.execute("DROP DATABASE IF EXISTS `" + schema + "`");
            }
        }
    }

    /**
     * Regression guard on the script itself: the fix must not be undone by a
     * later edit that reintroduces a table rebuild for these two tables.
     */
    @Test
    void upgradeScriptsNeverRebuildTheProofOrReplacementTables() throws Exception {
        for (String resource : new String[]{
                "db/migration-a1/V10__a1_proof_digest.sql",
                "db/migration-a1/V12__a1_replacement_digest.sql"}) {
            try (var in = getClass().getClassLoader().getResourceAsStream(resource)) {
                assertThat(in).as(resource + " must exist").isNotNull();
                String sql = new String(in.readAllBytes(), StandardCharsets.UTF_8);
                assertThat(sql).doesNotContain("DROP TABLE");
                assertThat(sql).doesNotContain("TRUNCATE");
                assertThat(sql).doesNotContain("DROP SCHEMA");
            }
        }
    }

    private static int count(Statement statement, String sql) throws Exception {
        try (ResultSet rs = statement.executeQuery(sql)) {
            assertThat(rs.next()).as("query returns a row: " + sql).isTrue();
            return rs.getInt(1);
        }
    }

    private static String withSchema(String baseUrl, String schema) {
        return baseUrl.replaceFirst("^(jdbc:mysql://[^/]+/)[^?]+", "$1" + schema);
    }

    private static String sha256Hex(String input) throws Exception {
        return HexFormat.of().formatHex(
                MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8)));
    }
}
