import java.lang.reflect.Field;
import java.util.List;

import haveno.common.config.BaseCurrencyNetwork;
import haveno.common.config.Config;
import haveno.core.trade.cairnport.CairnportTestHooks;
import haveno.core.trade.cairnport.CairnportTradeSafety;
import haveno.core.xmr.wallet.CairnportFeePolicy;
import monero.daemon.model.MoneroNetworkType;

/**
 * Review of f6b3f44: test hooks cannot be activated on mainnet. Runs against the built daemon.jar, every -Dcairnport.test.*
 * hook set on the command line (guard_checks.sh). Each mode starts a fresh JVM, so the daemon state starts unknown.
 *   HookChecks <network> <daemon nettype|none> [<daemon nettype> ...]
 * prints "enabled=<bool> values=<n set> relayOnly=<v> submitFault=<thrown|none>".
 */
public class HookChecks {
    static final List<String> HOOKS = List.of("cairnport.test.relayOnlyDeposit", "cairnport.test.relayOnlyMakerDeposit",
            "cairnport.test.dropDepositFeeRecord", "cairnport.test.delayDepositRequestSec", "cairnport.test.haltAt", "cairnport.test.haltArmFile",
            "cairnport.test.submitFault", "cairnport.test.recoveryHoldSec", "cairnport.test.recoveryHoldStep",
            "cairnport.test.haltAfterRelay", "cairnport.test.recoveryRescanFailures", "cairnport.test.recoverySpendTo",
            "cairnport.test.payoutRebroadcastSkipBlocks", "cairnport.test.forgetPayoutInWallet", "cairnport.test.relayLoseResponse",
            "cairnport.test.recoveryResubmitFailures", "cairnport.test.recoveryPersistFail", "cairnport.test.recoveryPersistFailCount",
            "cairnport.test.recoveryWalletSaveFailures",
            // 0035
            "cairnport.test.allowNoWitness", "cairnport.test.maxWitnessOffers", "cairnport.test.recoveryResubmitResult",
            "cairnport.test.recoveryRelayHashMismatch", "cairnport.test.recoveryDryRunError", "cairnport.test.recoveryBackoffMs");

    public static void main(String[] a) throws Exception {
        Field f = Config.class.getDeclaredField("BASE_CURRENCY_NETWORK_VALUE"); // Haveno itself refuses to start on mainnet (s9)
        f.setAccessible(true);
        f.set(null, BaseCurrencyNetwork.valueOf(a[0]));
        for (int i = 1; i < a.length; i++) if (!a[i].equals("none")) CairnportTestHooks.onDaemonInfo(MoneroNetworkType.valueOf(a[i]));
        int set = 0;
        for (String h : HOOKS) {
            if (System.getProperty(h) == null) throw new IllegalStateException("hook not set on the command line: " + h);
            if (CairnportTestHooks.get(h) != null) set++;
        }
        String fault = "none";
        try { CairnportTradeSafety.testSubmitFault(); } catch (RuntimeException e) { fault = "thrown"; }
        System.out.println("enabled=" + CairnportTestHooks.enabled() + " values=" + set + "/" + HOOKS.size() + " relayOnly=" + CairnportFeePolicy.testRelayOnly()
                + " submitFault=" + fault + " delaySec=" + CairnportTestHooks.getLong("cairnport.test.delayDepositRequestSec", 0L));
    }
}
