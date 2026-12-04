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
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

/**
 * C5-R7-10 (audit F10) fault-injection rehearsal for the in-place credential
 * digest migrations.
 *
 * MySQL DDL is not transactional: a migration that dies between two statements
 * leaves the schema half-migrated, and a naive re-run dies on "Duplicate column
 * name" / "Unknown column" with no way forward. The audit therefore rejected
 * V10/V12 as "no fault-injection recovery evidence".
 *
 * This test simulates the crash at every boundary where the schema actually
 * changes (each guarded EXECUTE statement — SET/PREPARE/DEALLOCATE leave no
 * persistent state, so interrupting between them equals the previous boundary):
 *
 *   1. fresh scratch schema, Flyway migrates to the version BEFORE the script;
 *   2. real credential rows are seeded in the pre-migration shape;
 *   3. the statements up to that boundary are applied manually — exactly the
 *      DDL a crashed run would have committed, with NO flyway history row;
 *   4. a normal `flyway migrate` to head must then complete without error;
 *   5. the final state must equal the uninterrupted outcome: digests correct,
 *      ledger rows preserved, raw columns gone, receipts converted, history
 *      recorded as successful.
 *
 * The "statement errored, Flyway recorded a FAILED row" path is covered too:
 * a failed history row is injected, `flyway repair` removes it, and migrate
 * recovers the same way.
 *
 * V14's UPDATE is a single atomic statement; the closing test re-executes it
 * after a successful upgrade and asserts it is a no-op (idempotent by the
 * 26/64 length filter).
 *
 * Requires the STUDYWEAVE_DB_* env vars and a CREATE privilege on the
 * studyweave_migtest* namespace; otherwise the test is skipped, never faked.
 */
class A1MigrationFaultInjectionTest {

    private static final String SCHEMA_PREFIX = "studyweave_migtest_";

    @Test
    void v10InterruptedAtEverySchemaChangeRecovers() throws Exception {
        List<String> statements = statements(resource("db/migration-a1/V10__a1_proof_digest.sql"));
        List<Integer> boundaries = schemaChangeBoundaries(statements);
        assertThat(boundaries).as("V10 must contain 10 guarded DDL steps").hasSize(10);
        // Crash after 0 statements, after every EXECUTE, and after all of them.
        for (int applied : boundariesWithEdges(boundaries, statements.size())) {
            rehearseInterruption("10", "9", statements.subList(0, applied), false);
        }
    }

    @Test
    void v12InterruptedAtEverySchemaChangeRecovers() throws Exception {
        List<String> statements = statements(resource("db/migration-a1/V12__a1_replacement_digest.sql"));
        List<Integer> boundaries = schemaChangeBoundaries(statements);
        assertThat(boundaries).as("V12 must contain 6 guarded DDL steps").hasSize(6);
        for (int applied : boundariesWithEdges(boundaries, statements.size())) {
            rehearseInterruption("12", "11", statements.subList(0, applied), false);
        }
    }

    @Test
    void v10WithAFailedHistoryRowRecoversAfterRepair() throws Exception {
        List<String> statements = statements(resource("db/migration-a1/V10__a1_proof_digest.sql"));
        List<Integer> boundaries = schemaChangeBoundaries(statements);
        // A statement errored mid-script: Flyway recorded version 10 as FAILED
        // while the DDL before the error stayed committed. `flyway repair`
        // drops the failed row and migrate re-runs the guarded script.
        rehearseInterruption("10", "9", statements.subList(0, boundaries.get(3)), true);
    }

    @Test
    void v14ReRunAfterSuccessfulUpgradeIsANoop() throws Exception {
        Env env = env();
        String schema = scratchSchema(env);
        try {
            migrate(env.url(schema), "9");
            Seed seed = seed(env.url(schema), "9");
            migrate(env.url(schema), null);

            List<String> statements = statements(resource("db/migration-a1/V14__a1_receipt_replacement_digest.sql"));
            assertThat(statements).as("V14 must stay a single atomic UPDATE").hasSize(1);
            try (Connection c = DriverManager.getConnection(env.url(schema), env.user, env.password);
                 Statement s = c.createStatement()) {
                s.execute(statements.get(0));
            }

            try (Connection c = DriverManager.getConnection(env.url(schema), env.user, env.password);
                 Statement s = c.createStatement()) {
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                                + " WHERE environment='migtest' AND command='login'"
                                + " AND state='REPLACEMENT_REQUIRED'"
                                + " AND result_ref='" + sha256Hex("replacement:" + seed.rawReplacement()) + "'"))
                        .as("re-running V14 keeps the digest (no double-hash)").isEqualTo(1);
                assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                                + " WHERE environment='migtest' AND command='login'"
                                + " AND state='REPLACEMENT_REQUIRED' AND CHAR_LENGTH(result_ref) = 26"))
                        .as("no raw ref is resurrected").isZero();
            }
        } finally {
            dropScratchSchema(env, schema);
        }
    }

    // ------------------------------------------------------------- rehearsal

    private void rehearseInterruption(String interruptedVersion, String baselineVersion,
                                      List<String> appliedPrefix, boolean failedHistoryRow) throws Exception {
        Env env = env();
        String schema = scratchSchema(env);
        try {
            // 1. The database as it was before the interrupted migration.
            migrate(env.url(schema), baselineVersion);
            Seed seed = seed(env.url(schema), baselineVersion);

            // 2. The crash: the prefix's DDL committed, no success row for the version.
            try (Connection c = DriverManager.getConnection(env.url(schema), env.user, env.password);
                 Statement s = c.createStatement()) {
                for (String statement : appliedPrefix) {
                    s.execute(statement);
                }
                if (failedHistoryRow) {
                    s.execute("INSERT INTO flyway_schema_history"
                            + " (installed_rank, version, description, type, script, checksum,"
                            + "  installed_by, execution_time, success)"
                            + " VALUES (999, '" + interruptedVersion + "', '<< failed migration >>',"
                            + " 'SQL', 'crash-simulation', NULL, 'fault-injection', 1, 0)");
                }
            }

            // 3. Recovery: a normal migrate (after repair when a FAILED row exists).
            Flyway flyway = Flyway.configure()
                    .dataSource(env.url(schema), env.user, env.password)
                    .locations("classpath:db/migration", "classpath:db/migration-a1")
                    .load();
            if (failedHistoryRow) {
                flyway.repair();
            }
            flyway.migrate();

            // 4. The recovered state equals the uninterrupted outcome.
            try (Connection c = DriverManager.getConnection(env.url(schema), env.user, env.password);
                 Statement s = c.createStatement()) {
                assertFinalState(s, schema, seed);
            }
        } finally {
            dropScratchSchema(env, schema);
        }
    }

    private record Seed(String rawProof, String rawConsumed, String rawReplacement, String sessionRef) {
    }

    /**
     * Seeds credential rows in the shape the given baseline has: proofs and
     * consumptions raw at V9, digest-shaped at V11 (V10 already applied);
     * replacement intents and receipts are raw until V12/V14 run.
     */
    private Seed seed(String url, String baselineVersion) throws Exception {
        Env env = env();
        String rawProof = "p1_" + UUID.randomUUID().toString().replace("-", "");
        String rawConsumed = "p1_" + UUID.randomUUID().toString().replace("-", "");
        String rawReplacement = Ulid.next();
        String sessionRef = Ulid.next();
        LocalDateTime now = LocalDateTime.now(ZoneOffset.UTC);

        try (Connection c = DriverManager.getConnection(url, env.user, env.password);
             Statement s = c.createStatement()) {
            s.execute("INSERT INTO a1_users (id, environment, public_id, status, created_at)"
                    + " VALUES (1, 'migtest', '" + Ulid.next() + "', 'ACTIVE', '" + now + "')");
            s.execute("INSERT INTO a1_login_identities (id, environment, provider, key_digest,"
                    + " user_id, email_display, verified_at, created_at)"
                    + " VALUES (1, 'migtest', 'EMAIL', '" + sha256Hex("email:migtest@example.com")
                    + "', 1, 'migtest@example.com', '" + now + "', '" + now + "')");
            if ("9".equals(baselineVersion)) {
                s.execute("INSERT INTO a1_auth_proofs (environment, proof_ref, email_digest,"
                        + " email_display, state, expires_at, created_at)"
                        + " VALUES ('migtest', '" + rawProof + "', '" + sha256Hex("email:migtest@example.com")
                        + "', 'migtest@example.com', 'OPEN', '" + now.plusMinutes(10) + "', '" + now + "')");
                s.execute("INSERT INTO a1_auth_proof_consumptions (environment, proof_ref, consumed_at)"
                        + " VALUES ('migtest', '" + rawConsumed + "', '" + now + "')");
            } else {
                s.execute("INSERT INTO a1_auth_proofs (environment, proof_digest, email_digest,"
                        + " email_display, state, expires_at, created_at)"
                        + " VALUES ('migtest', '" + sha256Hex("proof:" + rawProof) + "', '"
                        + sha256Hex("email:migtest@example.com")
                        + "', 'migtest@example.com', 'OPEN', '" + now.plusMinutes(10) + "', '" + now + "')");
                s.execute("INSERT INTO a1_auth_proof_consumptions (environment, proof_digest, consumed_at)"
                        + " VALUES ('migtest', '" + sha256Hex("proof:" + rawConsumed) + "', '" + now + "')");
            }
            s.execute("INSERT INTO a1_auth_replacement_intents (environment, replacement_ref,"
                    + " user_id, identity_id, keep_signed_in, state, expires_at, created_at)"
                    + " VALUES ('migtest', '" + rawReplacement + "', 1, 1, 0, 'OPEN', '"
                    + now.plusMinutes(10) + "', '" + now + "')");
            s.execute("INSERT INTO a1_auth_receipts (environment, request_key, request_id,"
                    + " command, state, result_ref, result_code, original_http_status, created_at)"
                    + " VALUES ('migtest', 'login-replay-key-000001', '" + Ulid.next()
                    + "', 'login', 'REPLACEMENT_REQUIRED', '" + rawReplacement
                    + "', 'REPLACEMENT_REQUIRED', 200, '" + now + "')");
            s.execute("INSERT INTO a1_auth_receipts (environment, request_key, request_id,"
                    + " command, state, result_ref, result_code, original_http_status, created_at)"
                    + " VALUES ('migtest', 'login-session-key-00001', '" + Ulid.next()
                    + "', 'login', 'SESSION_CREATED', '" + sessionRef
                    + "', 'SESSION_CREATED', 200, '" + now + "')");
        }
        return new Seed(rawProof, rawConsumed, rawReplacement, sessionRef);
    }

    private void assertFinalState(Statement s, String schema, Seed seed) throws Exception {
        // Proofs: converted, ledger kept, raw column gone, PK on the digest.
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_proofs WHERE environment='migtest'"))
                .as("proof rows survive the interrupted+recovered upgrade").isEqualTo(1);
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_proofs"
                        + " WHERE environment='migtest' AND proof_digest='"
                        + sha256Hex("proof:" + seed.rawProof()) + "' AND state='OPEN'"))
                .as("the proof digest is exactly the one AuthService computes").isEqualTo(1);
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_proof_consumptions"
                        + " WHERE environment='migtest' AND proof_digest='"
                        + sha256Hex("proof:" + seed.rawConsumed()) + "'"))
                .as("the consumption audit ledger keeps its row").isEqualTo(1);
        assertThat(count(s, "SELECT COUNT(*) FROM information_schema.columns"
                        + " WHERE table_schema='" + schema + "' AND table_name='a1_auth_proofs'"
                        + " AND column_name='proof_ref'"))
                .as("no raw proof column survives").isZero();
        assertThat(count(s, "SELECT COUNT(*) FROM information_schema.statistics"
                        + " WHERE table_schema='" + schema + "' AND table_name='a1_auth_proofs'"
                        + " AND index_name='PRIMARY' AND column_name IN ('environment','proof_digest')"))
                .as("the proof primary key sits on the digest").isEqualTo(2);

        // Replacement intents: converted, raw column gone.
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_replacement_intents"
                        + " WHERE environment='migtest' AND replacement_digest='"
                        + sha256Hex("replacement:" + seed.rawReplacement()) + "' AND state='OPEN'"))
                .as("an in-flight replacement intent survives with its digest").isEqualTo(1);
        assertThat(count(s, "SELECT COUNT(*) FROM information_schema.columns"
                        + " WHERE table_schema='" + schema + "' AND table_name='a1_auth_replacement_intents'"
                        + " AND column_name='replacement_ref'"))
                .as("no raw replacement credential column survives").isZero();

        // Receipts: historical raw ref converted to the digest, other semantics untouched.
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND command='login'"
                        + " AND state='REPLACEMENT_REQUIRED'"
                        + " AND result_ref='" + sha256Hex("replacement:" + seed.rawReplacement()) + "'"))
                .as("the historical replacement receipt ends up as the digest").isEqualTo(1);
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND result_ref='" + seed.rawReplacement() + "'"))
                .as("the raw ref exists nowhere after recovery").isZero();
        assertThat(count(s, "SELECT COUNT(*) FROM a1_auth_receipts"
                        + " WHERE environment='migtest' AND command='login'"
                        + " AND state='SESSION_CREATED' AND result_ref='" + seed.sessionRef() + "'"))
                .as("session receipts keep their semantics").isEqualTo(1);

        // Flyway history: every version recorded as successful, nothing left failed.
        assertThat(count(s, "SELECT COUNT(*) FROM flyway_schema_history"
                        + " WHERE success=1 AND version IN ('10','11','12','13','14')"))
                .as("all upgrade versions are recorded as successful").isEqualTo(5);
        assertThat(count(s, "SELECT COUNT(*) FROM flyway_schema_history WHERE success=0"))
                .as("no failed migration row is left behind").isZero();
    }

    // ------------------------------------------------------------- plumbing

    private record Env(String baseUrl, String user, String password) {
        String url(String schema) {
            return baseUrl.replaceFirst("^(jdbc:mysql://[^/]+/)[^?]+", "$1" + schema);
        }
    }

    private static Env env() {
        String baseUrl = System.getenv("STUDYWEAVE_DB_URL");
        String user = System.getenv("STUDYWEAVE_DB_USER");
        String password = System.getenv("STUDYWEAVE_DB_PASSWORD");
        assumeTrue(baseUrl != null && user != null && password != null,
                "isolated MySQL env vars are required");
        return new Env(baseUrl, user, password);
    }

    private static void migrate(String url, String targetVersion) {
        var configure = Flyway.configure()
                .dataSource(url, env().user, env().password)
                .locations("classpath:db/migration", "classpath:db/migration-a1");
        if (targetVersion != null) {
            configure.target(MigrationVersion.fromVersion(targetVersion));
        }
        configure.load().migrate();
    }

    private static String scratchSchema(Env env) throws Exception {
        String schema = SCHEMA_PREFIX + UUID.randomUUID().toString().substring(0, 8);
        try (Connection admin = DriverManager.getConnection(env.baseUrl, env.user, env.password);
             Statement statement = admin.createStatement()) {
            try {
                statement.execute("CREATE DATABASE `" + schema + "`");
            } catch (java.sql.SQLException refused) {
                assumeTrue(false, "no CREATE privilege for the migration rehearsal schema: "
                        + refused.getMessage());
            }
        }
        return schema;
    }

    private static void dropScratchSchema(Env env, String schema) throws Exception {
        try (Connection admin = DriverManager.getConnection(env.baseUrl, env.user, env.password);
             Statement statement = admin.createStatement()) {
            statement.execute("DROP DATABASE IF EXISTS `" + schema + "`");
        }
    }

    private static String resource(String path) throws Exception {
        try (var in = A1MigrationFaultInjectionTest.class.getClassLoader().getResourceAsStream(path)) {
            assertThat(in).as(path + " must exist").isNotNull();
            return new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    /**
     * Statement counts (1-based, as subList end) right after each EXECUTE —
     * the only statements whose interruption changes the persisted schema.
     */
    private static List<Integer> schemaChangeBoundaries(List<String> statements) {
        List<Integer> boundaries = new ArrayList<>();
        for (int i = 0; i < statements.size(); i++) {
            if (statements.get(i).startsWith("EXECUTE")) {
                boundaries.add(i + 1);
            }
        }
        return boundaries;
    }

    private static List<Integer> boundariesWithEdges(List<Integer> boundaries, int total) {
        List<Integer> all = new ArrayList<>();
        all.add(0);
        all.addAll(boundaries);
        if (all.get(all.size() - 1) != total) {
            all.add(total);
        }
        return all;
    }

    /**
     * Splits a migration script into executable statements: comment lines are
     * stripped FIRST (they may contain semicolons), then the remainder is
     * split on ";" — the guarded scripts never use a semicolon inside a
     * non-comment statement. Comment-only chunks are dropped.
     */
    private static List<String> statements(String sql) {
        StringBuilder withoutComments = new StringBuilder();
        for (String line : sql.split("\n", -1)) {
            if (line.trim().startsWith("--")) {
                continue;
            }
            withoutComments.append(line).append('\n');
        }
        List<String> out = new ArrayList<>();
        for (String chunk : withoutComments.toString().split(";")) {
            String trimmed = chunk.trim();
            if (!trimmed.isEmpty()) {
                out.add(trimmed);
            }
        }
        return out;
    }

    private static int count(Statement statement, String sql) throws Exception {
        try (ResultSet rs = statement.executeQuery(sql)) {
            assertThat(rs.next()).as("query returns a row: " + sql).isTrue();
            return rs.getInt(1);
        }
    }

    private static String sha256Hex(String input) throws Exception {
        return HexFormat.of().formatHex(
                MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8)));
    }
}
