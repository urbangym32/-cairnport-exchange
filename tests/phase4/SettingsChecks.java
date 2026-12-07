import haveno.common.config.BaseCurrencyNetwork;
import haveno.common.config.Config;
import haveno.core.trade.cairnport.CairnportSettings;

import java.lang.reflect.Field;
import java.nio.file.Files;

/**
 * 0036 (Code Reviewer R5, AppSec P5): CairnportSettings never loosens a limit before Config is constructed, allows it
 * on VEY_TESTNET, and refuses it on any other network. Run with -Dcs.lower=1 -Dcs.upper=99 -Dcs.flag=false.
 */
public class SettingsChecks {
    static String read() {
        return CairnportSettings.atLeast("cs.lower", 10) + "/" + CairnportSettings.atMost("cs.upper", 5) + "/" + CairnportSettings.onUnlessTestnet("cs.flag");
    }

    public static void main(String[] a) throws Exception {
        String before = read();
        new Config("--appDataDir=" + Files.createTempDirectory("cs"), "--baseCurrencyNetwork=VEY_TESTNET");
        String testnet = read();
        Field f = Config.class.getDeclaredField("BASE_CURRENCY_NETWORK_VALUE");
        f.setAccessible(true);
        f.set(null, BaseCurrencyNetwork.valueOf(a.length > 0 ? a[0] : "XMR_STAGENET"));
        String other = read();
        System.out.println("settings before-config=" + before + " testnet=" + testnet + " other=" + other);
    }
}
