package haveno.core.trade.cairnport;

/** Review of f6b3f44 (Code Reviewer F2): recovery records written by 0030-0032 still decode; the v2 format round-trips. */
public class RecordChecks {
    static void check(String name, boolean ok, String got) { System.out.println((ok ? "PASS     " : "FAIL     ") + "record: " + name + (ok ? "" : " got: " + got)); if (!ok) failed = true; }
    static boolean failed;

    public static void main(String[] a) {
        String[] old = {
            "SWEEP_SENT;aa11=bb22;1795000000000;spend bb22 of input aa11 recorded; broadcasting",
            "RELEASED;aa11=bb22;1795000000001;released: input(s) [aa11] spent by [bb22] | a note with a bar | and another",
            "PENDING;;1795000000002;payout confirmed without this party's deposit cc33",
        };
        for (String v : old) {
            CairnportDepositRecovery.Record r = CairnportDepositRecovery.Record.decode(v);
            check("0032 record decodes (" + r.state + ")", r.candidates.isEmpty() && r.hexes.isEmpty() && v.endsWith(r.note) && r.updatedMs > 0, r.encode());
        }
        CairnportDepositRecovery.Record r = new CairnportDepositRecovery.Record();
        r.state = CairnportDepositRecovery.State.SWEEP_SENT;
        r.sweeps.put("aa11", "bb22");
        r.addCandidate("aa11", "dd44");
        r.addCandidate("aa11", "bb22");
        r.hexes.put("bb22", "0201ff");
        r.updatedMs = 7;
        r.note = "note; with | separators";
        CairnportDepositRecovery.Record d = CairnportDepositRecovery.Record.decode(r.encode());
        check("v2 round trip keeps state, spend, candidates, signed hex, note", d.state == r.state && d.sweeps.equals(r.sweeps) && d.candidates.equals(r.candidates)
                && d.hexes.equals(r.hexes) && d.updatedMs == 7 && d.note.equals("note, with | separators") && d.candidatesOf("aa11").equals(java.util.List.of("dd44", "bb22")), d.encode());
        // 0035: the operator-review state round-trips
        r.state = CairnportDepositRecovery.State.OPERATOR_REVIEW;
        check("v2 round trip of OPERATOR_REVIEW", CairnportDepositRecovery.Record.decode(r.encode()).state == CairnportDepositRecovery.State.OPERATOR_REVIEW, r.encode());
        try {
            persistence();
        } catch (Exception e) {
            check("recovery state file checks ran", false, e.toString());
        }
        System.exit(failed ? 1 : 0);
    }

    /** 0035 (AppSec F5, N2; CR F6): the state file is owner-only, no .tmp is left, and the rejection counters survive a reload. */
    @SuppressWarnings("unchecked")
    static void persistence() throws Exception {
        java.nio.file.Path dir = java.nio.file.Files.createTempDirectory("rc");
        new haveno.common.config.Config("--appDataDir=" + dir.resolve("node"), "--baseCurrencyNetwork=VEY_TESTNET");
        java.nio.file.Files.createDirectories(dir.resolve("node"));
        Class<?> c = CairnportDepositRecovery.class;
        java.lang.reflect.Field inv = c.getDeclaredField("INVALID_REJECTIONS"), na = c.getDeclaredField("NOT_ACCEPTED"), file = c.getDeclaredField("file");
        inv.setAccessible(true); na.setAccessible(true); file.setAccessible(true);
        java.util.Map<String, Integer> invalid = (java.util.Map<String, Integer>) inv.get(null);
        java.util.Map<String, String> notAccepted = (java.util.Map<String, String>) na.get(null);
        CairnportDepositRecovery.approveFee("tX", 5); // loads (no file yet) and saves
        invalid.put("spendA", 1);
        notAccepted.put("spendB", "3:99");
        CairnportDepositRecovery.approveFee("tX", 6); // saves the counters with the state
        java.nio.file.Path f = dir.resolve("node").resolve("cairnport-deposit-recovery.properties");
        String mode = java.nio.file.attribute.PosixFilePermissions.toString(java.nio.file.Files.getPosixFilePermissions(f));
        check("recovery state file is owner-only (rw-------)", mode.equals("rw-------"), mode);
        check("no .tmp left after a save", !java.nio.file.Files.exists(dir.resolve("node").resolve("cairnport-deposit-recovery.properties.tmp")), "tmp exists");
        invalid.clear(); notAccepted.clear(); file.set(null, null); // a restart: memory empty, reloaded from disk
        CairnportDepositRecovery.getState("tX");
        check("invalid-rejection count survives a restart", Integer.valueOf(1).equals(invalid.get("spendA")), String.valueOf(invalid));
        check("not-accepted count and backoff survive a restart", "3:99".equals(notAccepted.get("spendB")), String.valueOf(notAccepted));
        // a failed save removes its .tmp: make the target a directory so the rename fails
        java.nio.file.Files.delete(f);
        java.nio.file.Files.createDirectories(f.resolve("x"));
        boolean threw = false;
        try { CairnportDepositRecovery.approveFee("tX", 7); } catch (RuntimeException e) { threw = true; }
        check("failed save: reported, and its .tmp removed", threw && !java.nio.file.Files.exists(dir.resolve("node").resolve("cairnport-deposit-recovery.properties.tmp")), "threw=" + threw);
    }
}
