# Cairnport privilege keys

The network trusts a short list of public keys for four privileged actions: registering an arbitrator, publishing a
filter (banned offers, nodes or payment methods), publishing an alert or update notice, and sending a private
notification to a user. Whoever holds a matching private key can do all four.

## What changed in the security pass (2026-12-07)

Haveno ships a "dev" key pair whose **private** key is public (it is in Haveno's own source, `DevEnv.java`). Until
this pass the Cairnport test network (VEY_TESTNET) trusted that key, so anyone could have registered an arbitrator or
pushed filters and alerts. Now:

- VEY_TESTNET trusts only the keys in `CairnportSettings.PRIVILEGE_PUB_KEYS` (Haveno patch 0048).
- `--useDevPrivilegeKeys` is ignored on VEY_TESTNET.
- The private key is never in the repository. On the test machine it is in
  `/home/claude/p5/secrets/cairnport-testnet-privilege.key` (mode 0600, directory 0700). The test harness reads it
  from the file named by `CAIRNPORT_PRIVILEGE_KEY_FILE`.

## Making or rotating the key (operator)

1. On a machine the operator controls, generate a secp256k1 key pair and keep the private key offline (password
   manager or hardware token). For example with Python `cryptography`: `ec.generate_private_key(ec.SECP256K1())`,
   private value as 64 hex characters, public key as the 33-byte compressed point in hex.
2. Put the public key (hex) in `CairnportSettings.PRIVILEGE_PUB_KEYS`, rebuild and release. Every node must run the new
   build: older nodes keep trusting the old key.
3. On the arbitrator node, remove the old registration and register again with the new private key
   (`UnregisterDisputeAgent`, then `RegisterDisputeAgent`). Haveno ignores a second registration while one exists,
   and peers drop a registration signed with a key that is no longer listed.
4. Re-publish any filter or alert with the new key.

Before mainnet, the operator makes a fresh key this way. The testnet key above must not be used there.
