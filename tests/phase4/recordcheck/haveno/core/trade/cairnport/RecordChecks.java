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
        System.exit(failed ? 1 : 0);
    }
}
