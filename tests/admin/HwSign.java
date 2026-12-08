// Test helper standing in for a hardware wallet's "Sign message" (live stage 3 test only).
// java -cp daemon-all.jar HwSign.java gen            -> prints "privHex pubHex"
// java -cp daemon-all.jar HwSign.java sign PRIV MSG  -> prints the base64 signature
import org.bitcoinj.core.ECKey;
import java.math.BigInteger;

public class HwSign {
    public static void main(String[] a) {
        if (a[0].equals("gen")) {
            ECKey k = new ECKey();
            System.out.println(k.getPrivateKeyAsHex() + " " + k.getPublicKeyAsHex());
        } else {
            ECKey k = ECKey.fromPrivate(new BigInteger(a[1], 16), true);
            System.out.println(k.signMessage(a[2]));
        }
    }
}
