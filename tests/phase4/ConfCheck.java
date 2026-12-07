import haveno.core.trade.cairnport.CairnportTradeSafety;
import java.math.BigInteger;
public class ConfCheck {
    public static void main(String[] a) {
        BigInteger C = BigInteger.TEN.pow(12);
        String[][] cases = {{"1000", "35.156667015252"}, {"1000", "34.5"}, {"1000", "35.09"}, {"6", "35.156667015252"}, {"195", "35.156667015252"}, {"20000", "35"}};
        for (String[] c : cases) {
            BigInteger e = new java.math.BigDecimal(c[0]).multiply(new java.math.BigDecimal(C)).toBigIntegerExact();
            BigInteger r = new java.math.BigDecimal(c[1]).multiply(new java.math.BigDecimal(C)).toBigIntegerExact();
            String cap;
            try { CairnportTradeSafety.checkWithinCap(e, r); cap = "within cap"; } catch (IllegalArgumentException x) { cap = "REFUSED: " + x.getMessage(); }
            System.out.println("escrow=" + c[0] + " reward=" + c[1] + " -> required=" + CairnportTradeSafety.computeRequiredConfirmations(e, r) + " (" + cap + ")");
        }
    }
}
