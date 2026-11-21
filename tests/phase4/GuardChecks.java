import haveno.common.config.Config;
import haveno.core.trade.cairnport.CairnportTradeSafety;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/** Regression checks for the Haveno guard (CairnportTradeSafety), run against the built daemon jar:
 *  review fix 4 (a JVM halted like kill -9 at each save stage via -Dcairnport.test.haltAt, then reloaded),
 *  fix 3 (corrupted/missing guard files), fix 2 (reopen between checks and signature), and the submit-failure
 *  classification (permanent vs temporary vs uncertain).
 *  Modes: init|touch|show|reopen|classify|recover|reorg|wbase|wsign|wrecover <dir> [allocation].  Driven by tests/phase4/guard_checks.sh. */
public class GuardChecks {
    static String tryFresh(CairnportTradeSafety s) {
        try {
            s.requireFreshNow("sign a payout");
            return "allowed";
        } catch (IllegalStateException e) {
            return "refused(" + e.getMessage().replaceAll("\\s+", "_").substring(0, Math.min(60, e.getMessage().length())) + ")";
        }
    }

    /** Sign allocation through the same checks as the Haveno signing paths. */
    static String sign(CairnportTradeSafety s, String allocation, CairnportTradeSafety.EscrowChainState unspent) throws Exception {
        try {
            s.onMultisigExportedAndSaved();
            s.checkCanCreateOrSign(allocation, CairnportTradeSafety.PayoutKind.NORMAL, null, unspent, true);
            s.requireFreshNow("sign a payout");
            // review m1: -DarmBeforeRecord=<file> arms the halt hook just before the payout record is saved and sent
            if (System.getProperty("armBeforeRecord") != null) Files.writeString(Path.of(System.getProperty("armBeforeRecord")), "armed");
            s.recordPayout(allocation, CairnportTradeSafety.PayoutKind.NORMAL, CairnportTradeSafety.PayoutRole.SIGNED, null, null, List.of());
            // 0035 (T3): -DarmAfterRecord=<file> arms the hook after the record, and the next save (the wallet's fresh export,
            // as in Haveno after a signature) persists the record's acknowledgement
            if (System.getProperty("armAfterRecord") != null) {
                Files.writeString(Path.of(System.getProperty("armAfterRecord")), "armed");
                s.onMultisigExportedAndSaved();
            }
            return "signed";
        } catch (IllegalStateException e) {
            return "refused(" + e.getMessage().replaceAll("\\s+", "_").substring(0, Math.min(140, e.getMessage().length())) + ")";
        }
    }

    public static void main(String[] a) throws Exception {
        String mode = a[0];
        Path dir = Path.of(a[1]);
        new Config("--appDataDir=" + dir.resolve("node"), "--baseCurrencyNetwork=VEY_TESTNET");
        // review of f6b3f44: test hooks (haltAt, submitFault) need a non-mainnet daemon; this harness has none, so it reports one
        haveno.core.trade.cairnport.CairnportTestHooks.onDaemonInfo(monero.daemon.model.MoneroNetworkType.TESTNET);
        switch (mode) {
            case "init": {
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", false);
                s.onMultisigExportedAndSaved();
                s.recordPayout("buyer=A:1;seller=B:2", CairnportTradeSafety.PayoutKind.NORMAL, CairnportTradeSafety.PayoutRole.SIGNED, null, null, List.of());
                System.out.println("init done");
                break;
            }
            case "touch": { // existing trade with a wallet: load (saves) then export (saves)
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                s.onMultisigExportedAndSaved();
                System.out.println("touch done (no halt)");
                break;
            }
            case "show": {
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                String anchor = Files.readString(CairnportTradeSafety.getAnchorDir().toPath().resolve("t1.json"));
                System.out.println("recoveryRequired=" + s.isRecoveryRequired() + " nonceFresh=" + s.isNonceFresh()
                        + " payouts=" + (anchor.split("\"allocation\"").length - 1)
                        + " restoreDetected=" + anchor.contains("restored backup detected"));
                break;
            }
            case "reopen": { // review fix 2: fresh export, then the wallet is reopened before the signature
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                s.onMultisigExportedAndSaved();
                String before = tryFresh(s);
                s.onWalletOpened();
                System.out.println("freshBeforeReopen=" + before + " afterReopen=" + tryFresh(s));
                break;
            }
            case "classify": {
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                CairnportTradeSafety.EscrowChainState unspent = new CairnportTradeSafety.EscrowChainState();
                unspent.known = true;
                CairnportTradeSafety.EscrowChainState inPool = new CairnportTradeSafety.EscrowChainState();
                inPool.known = true; inPool.anyInPool = true;
                CairnportTradeSafety.EscrowChainState spent = new CairnportTradeSafety.EscrowChainState();
                spent.known = true; spent.anySpentOnChain = true;
                Object[][] cases = {
                    {"Request timed out", unspent, "UNCERTAIN"},
                    {"Connection refused", unspent, "UNCERTAIN"},
                    {"java.net.SocketTimeoutException: Read timed out", unspent, "UNCERTAIN"},
                    {"Something unexpected", unspent, "UNCERTAIN"},
                    {"tx was not relayed, fee too low", unspent, "TEMPORARILY_REJECTED"},
                    {"double spend", inPool, "TEMPORARILY_REJECTED"},
                    {"Transaction rejected: too big", unspent, "TEMPORARILY_REJECTED"},
                    {"rejected, timed out waiting", unspent, "UNCERTAIN"},
                    {"invalid input", unspent, "PERMANENTLY_REJECTED"},
                    {"Failed to parse tx", unspent, "PERMANENTLY_REJECTED"},
                    {"double spend", spent, "PERMANENTLY_REJECTED"},
                    {"Request timed out", spent, "PERMANENTLY_REJECTED"},
                };
                for (Object[] c : cases) {
                    String got = s.onSubmitFailure(new RuntimeException((String) c[0]), (CairnportTradeSafety.EscrowChainState) c[1], null).name();
                    String chain = c[1] == spent ? "escrow spent on-chain" : c[1] == inPool ? "escrow spend in pool" : "escrow unspent";
                    System.out.println((got.equals(c[2]) ? "PASS" : "FAIL") + " classify '" + c[0] + "' (" + chain + ") -> " + got + " (expected " + c[2] + ")");
                }
                break;
            }
            case "recover": { // operator recovery after a deleted anchor: applied only with the escrow proven unspent
                Files.delete(CairnportTradeSafety.getAnchorDir().toPath().resolve("t1.json"));
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                Path req = dir.resolve("node").resolve("cairnport").resolve("recover");
                Files.createDirectories(req);
                Files.writeString(req.resolve("t1"), "guard_checks: anchor deleted, operator checked");
                CairnportTradeSafety.EscrowChainState unknown = new CairnportTradeSafety.EscrowChainState();
                CairnportTradeSafety.EscrowChainState inPool = new CairnportTradeSafety.EscrowChainState();
                inPool.known = true; inPool.anyInPool = true;
                CairnportTradeSafety.EscrowChainState spent = new CairnportTradeSafety.EscrowChainState();
                spent.known = true; spent.anySpentOnChain = true;
                CairnportTradeSafety.EscrowChainState unspent = new CairnportTradeSafety.EscrowChainState();
                unspent.known = true;
                Object[][] cases = {{"chain state unknown", unknown, false}, {"escrow spend in pool", inPool, false},
                                    {"escrow spent on-chain", spent, false}, {"escrow proven unspent", unspent, true}};
                System.out.println((s.isRecoveryRequired() ? "PASS" : "FAIL") + " recover: anchor deleted -> recoveryRequired=" + s.isRecoveryRequired());
                for (Object[] c : cases) {
                    boolean applied = s.applyRecoveryIfEscrowUnspent((CairnportTradeSafety.EscrowChainState) c[1]);
                    System.out.println((applied == (Boolean) c[2] ? "PASS" : "FAIL") + " recover: " + c[0] + " -> applied=" + applied
                            + " (expected " + c[2] + ") nonceFresh=" + s.isNonceFresh());
                }
                break;
            }
            case "reorg": { // patch 0011: the recorded deposit block is what the daemon-only check compares against
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                int required = s.getOrSetRequiredConfirmations(java.math.BigInteger.valueOf(10_000_000_000_000L), java.math.BigInteger.valueOf(1_000_000_000_000L));
                s.watchDeposit("dep1", 100L, "hashA", 20);
                Object[] w = s.getDepositWatches().get("dep1");
                boolean recorded = w != null && Long.valueOf(100L).equals(w[0]) && "hashA".equals(w[1]);
                System.out.println((recorded && !s.isSettlementSuspended() ? "PASS" : "FAIL") + " reorg: confirmed deposit recorded for the daemon check, not suspended");
                s.watchDeposit("dep1", null, null, 0); // daemon reports the deposit back in the pool
                System.out.println((s.isSettlementSuspended() && s.getDepositWatches().get("dep1")[1] == null ? "PASS" : "FAIL")
                        + " reorg: deposit back in the pool -> settlement suspended, no recorded block");
                s.watchDeposit("dep1", 105L, "hashB", 3);
                s.maybeResume(3);
                System.out.println((required > 3 && s.isSettlementSuspended() ? "PASS" : "FAIL") + " reorg: re-mined with 3 of " + required + " confirmations -> still suspended");
                CairnportTradeSafety reloaded = CairnportTradeSafety.get("t1", true);
                System.out.println((reloaded.isSettlementSuspended() ? "PASS" : "FAIL") + " reorg: suspension survives a reload");
                reloaded.maybeResume(required);
                System.out.println((!reloaded.isSettlementSuspended() ? "PASS" : "FAIL") + " reorg: " + required + " confirmations in the new chain -> settlement resumes");
                break;
            }
            case "wbase": { // external witness: a trade with a fresh export and no payout yet
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", false);
                s.onMultisigExportedAndSaved();
                System.out.println("wbase done recoveryRequired=" + s.isRecoveryRequired());
                break;
            }
            case "wsign": { // try to sign allocation a[2] through the same checks as the Haveno signing paths
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                CairnportTradeSafety.EscrowChainState unspent = new CairnportTradeSafety.EscrowChainState();
                unspent.known = true;
                System.out.println("wsign " + a[2] + " -> " + sign(s, a[2], unspent) + " recoveryRequired=" + s.isRecoveryRequired());
                break;
            }
            case "wdcheck": { // 0036 review (CR-F1, AS-F1): the conflicting-payout check for an arbitrator ruling (DISPUTE) with an old ruling date; checks only, records nothing
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                CairnportTradeSafety.EscrowChainState unspent = new CairnportTradeSafety.EscrowChainState();
                unspent.known = true;
                String r;
                try {
                    s.onMultisigExportedAndSaved();
                    s.checkCanCreateOrSign(a[2], CairnportTradeSafety.PayoutKind.DISPUTE, 1L, unspent, true);
                    r = "allowed";
                } catch (IllegalStateException e) {
                    r = "refused(" + e.getMessage().replaceAll("\\s+", "_").substring(0, Math.min(60, e.getMessage().length())) + ")";
                }
                System.out.println("wdcheck " + a[2] + " -> " + r);
                break;
            }
            case "wsignlater": { // 0034: load while the witness is down, wait for a3 to exist (witness back), then sign
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                s.onMultisigExportedAndSaved();
                while (!Files.exists(Path.of(a[3]))) Thread.sleep(200);
                CairnportTradeSafety.EscrowChainState unspent = new CairnportTradeSafety.EscrowChainState();
                unspent.known = true;
                System.out.println("wsign " + a[2] + " -> " + sign(s, a[2], unspent) + " recoveryRequired=" + s.isRecoveryRequired());
                break;
            }
            case "wrecover": { // operator recovery with the witness: merges its records, so the old allocation still blocks
                Path req = dir.resolve("node").resolve("cairnport").resolve("recover");
                Files.createDirectories(req);
                Files.writeString(req.resolve("t1"), "guard_checks: restored from old backup, operator checked");
                CairnportTradeSafety s = CairnportTradeSafety.get("t1", true);
                CairnportTradeSafety.EscrowChainState unspent = new CairnportTradeSafety.EscrowChainState();
                unspent.known = true;
                boolean applied = s.applyRecoveryIfEscrowUnspent(unspent);
                String anchor = Files.readString(CairnportTradeSafety.getAnchorDir().toPath().resolve("t1.json"));
                System.out.println("wrecover applied=" + applied + " payouts=" + (anchor.split("\"allocation\"").length - 1)
                        + " merged=" + anchor.contains("merged from the external witness"));
                break;
            }
            case "policy": { // 0035 (M2): the node policy checked before an offer or a take
                String r;
                try {
                    // by reflection, so this file still compiles against older jars (upgrade check)
                    CairnportTradeSafety.class.getMethod("checkWitnessPolicy", String.class).invoke(null, "offer or take a trade");
                    r = "allowed";
                } catch (java.lang.reflect.InvocationTargetException e) {
                    r = "refused(" + e.getCause().getMessage().replaceAll("\\s+", "_") + ")";
                }
                System.out.println("policy offer -> " + r);
                break;
            }
            default: throw new IllegalArgumentException(mode);
        }
    }
}
