// Release gate (1.0.5): the built daemon.jar must start its own monero-wallet-rpc (with its login), create and reopen
// a wallet, and leave no idle sockets on the wallet or the node. 1.0.4 hung forever on its first wallet call.
// Usage: java -cp daemon.jar:<classes> WalletLoginCheck <monero-wallet-rpc> <empty dir> [extra wallet-rpc args, e.g. --testnet]
// Needs a VEY node RPC on 127.0.0.1:58089 (an --offline one is enough). Exits 1 on any failure.
import haveno.core.xmr.setup.MoneroWalletRpcManager;
import monero.common.MoneroRpcConnection;
import monero.wallet.MoneroWalletRpc;
import monero.wallet.model.MoneroWalletConfig;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class WalletLoginCheck {
    static final long T0 = System.currentTimeMillis();

    static void step(String s) {
        System.out.println("ok: " + s + " (" + (System.currentTimeMillis() - T0) + " ms)");
    }

    static void fail(String s) {
        System.out.println("FAIL: " + s);
        System.exit(1);
    }

    static int sockets(String port) throws Exception {
        Process q = new ProcessBuilder("sh", "-c", "ss -tnH state established dst 127.0.0.1:" + port + " | wc -l").start();
        return Integer.parseInt(new String(q.getInputStream().readAllBytes()).trim());
    }

    public static void main(String[] a) throws Exception {
        List<String> cmd = new ArrayList<>(List.of(a[0], "--rpc-bind-ip", "127.0.0.1", "--no-initial-sync", "--wallet-dir", a[1],
                "--log-level", "0", "--daemon-address", "http://127.0.0.1:58089"));
        cmd.addAll(Arrays.asList(a).subList(2, a.length));
        MoneroWalletRpc w = new MoneroWalletRpcManager().startInstance(cmd);
        step("wallet-rpc started with a login");
        w.stopSyncing();
        step("first call answered");
        w.createWallet(new MoneroWalletConfig().setPath("w").setPassword("abcdefgh12"));
        if (w.getPrimaryAddress().length() < 90) fail("no primary address");
        step("wallet created");
        w.close(true);
        w.openWallet("w", "abcdefgh12");
        step("wallet reopened");
        for (int i = 0; i < 100; i++) w.getHeight();
        step("100 calls");
        String port = w.getRpcConnection().getUri().replaceAll(".*:", "");
        for (int i = 0; i < 60; i++) new MoneroRpcConnection(w.getRpcConnection()).sendJsonRequest("get_version");
        step("60 copied connections");
        List<Thread> threads = new ArrayList<>();
        for (int i = 0; i < 8; i++) {
            Thread x = new Thread(() -> { for (int k = 0; k < 20; k++) w.getHeight(); });
            x.start();
            threads.add(x);
        }
        for (Thread x : threads) x.join();
        step("8 threads at once");
        MoneroRpcConnection bad = new MoneroRpcConnection(w.getRpcConnection());
        bad.setCredentials("user", "wrong");
        try {
            bad.sendJsonRequest("get_version", null, 10000L);
            fail("a wrong login was accepted");
        } catch (Exception e) {
            step("wrong login refused");
        }
        for (int i = 0; i < 60; i++) new MoneroRpcConnection("http://127.0.0.1:58089").sendJsonRequest("get_info");
        int sw = sockets(port), sn = sockets("58089");
        System.out.println("open sockets: wallet " + sw + ", node " + sn);
        if (sw > 2 || sn > 2) fail("idle sockets left open");
        w.close();
        System.out.println("PASS: wallet login check");
        System.exit(0);
    }
}
